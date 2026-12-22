"""Bounded, isolated browser pilot. Native terminals are a separate pending gate."""
import hashlib
import json
from pathlib import Path
import random
import re
import subprocess
import sys
import time
from datetime import datetime,timezone
from skycom.labs import ROOT, environment, manifests, summary, verify, write

VARIANTS=('reordered','replace-username','redirect-chain','rejected-password','recover-password')


def _run(args):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',args.campaign):raise ValueError('Campaign name must be a simple identifier')
    models=args.models.split(',');labs=args.labs.split(',')
    routes=json.loads(args.routes.read_text()) if getattr(args,'routes',None) else {}
    if any(m!='qwen36' and m not in routes for m in models):
        raise ValueError('A verified Bertha --routes manifest is required for profiles other than qwen36; no local-Mac fallback')
    if not set(labs)<= {'1','2'}:raise ValueError('Supported labs: 1,2')
    if any(not re.fullmatch(r'[a-zA-Z0-9_-]+',m) for m in models):raise ValueError('Invalid model profile')
    baseline=next(m for m in manifests() if m['lab']==1)
    changed=verify(baseline)
    if changed:raise ValueError('Frozen baseline changed: '+', '.join(changed[:4]))
    checkout=Path(baseline['checkout'])
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    root=ROOT.parent/'skycom-labs/runs'/f'{stamp}-{args.campaign}'
    root.mkdir(parents=True,exist_ok=False,mode=0o700)
    args._campaign_root=root
    from skycom.labs_isolation import prepare
    overlay=prepare(checkout,root/'runtime')
    checkout=root/'runtime'
    # Installed CLI and launches from other directories do not put bench on sys.path.
    sys.path.insert(0,str(checkout))
    import shutil
    config=root/'config';(config/'profiles').mkdir(parents=True,mode=0o700)
    for model in models:
        target=config/'profiles'/f'{model}.toml'
        shutil.copyfile(Path.home()/'.config/skycom/profiles'/f'{model}.toml',target);target.chmod(0o600)
        if model in routes:
            route=routes[model]
            if route.get('host')!='bertha' or not route.get('gpu_verified') or not route.get('compute_model'):
                raise ValueError('Remote route must identify Bertha, model and verified GPU offload')
            import tomllib
            cfg=tomllib.loads(target.read_text());cfg.update({k:v for k,v in route.items() if k.startswith('compute_')});cfg['context_tokens']='8192'
            target.write_text('\n'.join(k+' = '+json.dumps(v) for k,v in cfg.items())+'\n')
    plan={'scope':'Disposable browser pilot; not nine-area or helper/terminal qualification',
          'labs':labs,'development':['preserve'],'heldout':list(VARIANTS),'repeats':args.repeats,'models':models,
          'checkpoint':baseline['checkpoint'],'adapter_sha256':hashlib.sha256((Path(__file__).parent/'labs_harness2.py').read_bytes()).hexdigest(),'seed':417,'learning_budget':{'max_rollouts':4,'max_proposer_calls':6,'max_output_tokens_per_call':900},
          'tokens':'input usage not yet metered; not eligible for equal-token budget claims',
          'automatic_promotion':False,'neutral_overlay':overlay,'remote_runtime':routes}
    plan['runtime']={'python':sys.version,'executable':sys.executable}
    import importlib.metadata
    plan['runtime']['playwright']=importlib.metadata.version('playwright')
    from skycom import cli
    plan['model_routes']={}
    for model in models:
        cfg=cli.load_cfg(config/'profiles'/f'{model}.toml')
        if model=='qwen36':cfg['compute_endpoint']='http://127.0.0.1:18099'
        plan['model_routes'][model]={k:cfg.get(k) for k in ('compute_model','compute_endpoint','compute_provider')}
    write(root/'plan.json',plan)
    report={'status':'running','scope':plan['scope'],'plan_sha256':hashlib.sha256((root/'plan.json').read_bytes()).hexdigest(),'trials':[],'development':[],'blockers':[]}
    write(root/'report.json',report)
    print('Campaign: '+str(root),flush=True)
    def execute(model,group,variant,ident,instruction=None):
        out=root/model/group/ident
        out.parent.mkdir(parents=True,exist_ok=True)
        cmd=[sys.executable,'-m','bench.login_model_run','--profiles',model,'--variant',variant,'--output',str(out)]
        if instruction:
            candidate=out.parent/(ident+'-candidate.json');write(candidate,{'instruction':instruction,'abstain':False})
            cmd+=['--candidate',str(candidate)]
        env=environment(out);env['SKYCOM_CONFIG_DIR']=str(config);env['PYTHONPATH']=str(checkout/'src')+':'+str(checkout)
        with (out.parent/(ident+'.log')).open('w') as log:
            result=subprocess.run(cmd,cwd=checkout,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
        if result.returncode or not (out/'report.json').exists():raise RuntimeError(f'Fixture worker failed ({result.returncode}); see {ident}.log')
        return out
    try:
        for model in models:
            arms={}
            if '1' in labs:arms['lab1-fixed']=None
            if '1' in labs:
                print(model+': existing learner development',flush=True)
                try:
                    base=execute(model,'lab1-development','preserve','base')
                    rows=json.loads((base/'report.json').read_text())['trials']
                    from bench.login_proposal import needs_learning
                    if any(needs_learning(t,True) for t in rows):
                        candidate=root/model/'lab1-development/candidate.json'
                        cmd=[sys.executable,'-m','bench.login_proposal',str(base),'--output',str(candidate),'--proposer',model,'--include-recovery','--semantic-context']
                        env=environment(candidate.parent);env['SKYCOM_CONFIG_DIR']=str(config);env['PYTHONPATH']=str(checkout/'src')+':'+str(checkout)
                        with (candidate.parent/'proposal.log').open('w') as log:
                            done=subprocess.run(cmd,cwd=checkout,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
                        if done.returncode:raise RuntimeError('Existing learner proposal failed; see proposal.log')
                        value=json.loads(candidate.read_text())
                        if value.get('validation_errors'):raise ValueError('Existing learner candidate failed validation')
                        arms['lab1-learning']=None if value['abstain'] else value['instruction']
                    else:arms['lab1-learning']=None
                    report['development'].append({'model':model,'arm':'lab1-learning','status':'frozen','instruction_changed':bool(arms['lab1-learning'])})
                except Exception as e:report['blockers'].append({'model':model,'arm':'lab1-learning','reason':str(e)})
            if '2' in labs:
                print(model+': actual Harness² development',flush=True)
                try:
                    from skycom.labs_harness2 import develop
                    arms['lab2-harness2']=develop(model,root/model/'lab2-development',lambda variant,ident,instruction:execute(model,'lab2-rollouts',variant,ident,instruction),config_root=config)
                    report['development'].append({'model':model,'arm':'lab2-harness2','status':'frozen','instruction_changed':True})
                except Exception as e:report['blockers'].append({'model':model,'arm':'lab2-harness2','reason':str(e)})
            for blocked in [b for b in report['blockers'] if b['model']==model]:
                for repeat in range(args.repeats):
                    for variant in VARIANTS:
                        report['trials'].append({'model':model,'arm':blocked['arm'],'variant':variant,'repeat':repeat,'status':'blocked','reason':blocked['reason'],'executed':False})
            write(root/'report.json',report)
            write(root/model/'frozen.json',arms)
            order=[(repeat,variant,arm) for repeat in range(args.repeats) for variant in VARIANTS for arm in arms]
            random.Random(417).shuffle(order)
            for index,(repeat,variant,arm) in enumerate(order):
                print(f'{model}: {index+1}/{len(order)} {arm} {variant}',flush=True)
                row={'model':model,'arm':arm,'variant':variant,'repeat':repeat}
                try:
                    out=execute(model,'evaluation',variant,f'{index:03d}-{arm}',arms[arm])
                    row.update(status='finished',result=json.loads((out/'report.json').read_text())['trials'][0],evidence=str(out))
                except Exception as e:row.update(status='blocked',reason=str(e))
                report['trials'].append(row);write(root/'report.json',report)
        report['status']='finished-with-blockers' if report['blockers'] or any(t['status']!='finished' for t in report['trials']) else 'finished'
    except BaseException as exc:
        report['status']='interrupted'
        report['interruption']=type(exc).__name__
        raise
    finally:
        report['summary']=summary(report);report['promotion_eligible']=False
        report['remaining_gates']=['Executable helpers','Terminal family','Equal token accounting','Reviewed main promotion','Full arm state-path audit']
        write(root/'report.json',report)
        print(json.dumps({'campaign':str(root),'status':report['status'],'summary':report['summary'],'blockers':report['blockers']},indent=2),flush=True)
    return int(report['status']!='finished')


def run(args):
    try:
        if 'gemma4' in args.models.split(',') and not getattr(args,'routes',None):
            from skycom.labs_runtime import gemma_route
            with gemma_route() as route:
                args.routes=route
                return _run(args)
        return _run(args)
    except BaseException as exc:
        root=getattr(args,'_campaign_root',None)
        if root:
            path=root/'report.json'
            report=json.loads(path.read_text()) if path.exists() else {'scope':'Disposable browser pilot','trials':[],'blockers':[]}
            report['status']='interrupted' if isinstance(exc,KeyboardInterrupt) else 'failed-before-completion'
            report['failure_type']=type(exc).__name__
            report['failure_reason']=str(exc)
            write(path,report)
        raise
