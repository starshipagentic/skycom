"""Bounded model-authored instruction learning with real browser feedback.

Development selection and frozen evaluation are separate. No production writes.
"""
import hashlib
import json
import random
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from skycom.labs import ROOT, environment, manifests, summary, verify, write

DEVELOPMENT = ('preserve', 'replace-username', 'recover-password')
EVALUATION = ('reordered', 'redirect-chain', 'rejected-password')


def combine_strategy(incumbent, candidate, surface):
    """Changing one learned surface must not erase the other."""
    if surface=='runtime':
        instruction=incumbent.get('instruction','') if isinstance(incumbent,dict) else incumbent or ''
        return {'instruction':instruction,'runtime':candidate['runtime']}
    if isinstance(incumbent,dict):return {**incumbent,'instruction':candidate['instruction']}
    return candidate['instruction']


def measured_proposal(call, path):
    from skycom import cli
    from skycom.labs_transport import measured
    original=cli.http_json
    cli.http_json=measured(original,path)
    try:return call()
    finally:cli.http_json=original


def runtime_proposal(cfg, training, results, incumbent, feedback):
    """Model chooses a supported runtime intervention; no arbitrary code/config."""
    from skycom import cli
    schema={'type':'object','properties':{
        'hypothesis':{'type':'string'},'abstain':{'type':'boolean'},
        'runtime':{'type':'object','properties':{
            'enable_thinking':{'type':'string','enum':['runtime','off']},
            'response_tokens':{'type':'integer','enum':[512,1024,2048]}},
            'required':['enable_thinking','response_tokens'],'additionalProperties':False}},
        'required':['hypothesis','runtime','abstain'],'additionalProperties':False}
    attempted=[r.get('strategy',{}).get('runtime') for r in feedback if isinstance(r.get('strategy'),dict)]
    available=[{'type':'object','properties':{'enable_thinking':{'const':thinking},'response_tokens':{'const':budget}},
                'required':['enable_thinking','response_tokens'],'additionalProperties':False}
               for thinking in ('runtime','off') for budget in (512,1024,2048)
               if {'enable_thinking':thinking,'response_tokens':budget} not in attempted
               and (thinking,budget)!=('runtime',512)]
    if not available:return {'hypothesis':'All qualified settings already tested','abstain':True,'runtime':{'enable_thinking':'runtime','response_tokens':512},'instruction':'','model':cfg['compute_model']}
    schema['properties']['runtime']={'anyOf':available}
    system=('Diagnose this controller from actual development failures. Propose one bounded runtime configuration experiment, or abstain. '
            'The controller uses llama.cpp OpenAI chat completions with JSON schema. Its current default output limit is 512 tokens; some later calls set their own limit. '
            'enable_thinking=runtime leaves the server chat template default unchanged; off sends enable_thinking=false. '
            'response_tokens sets the default output limit; it cannot override later explicit per-call limits. '
            'An action instruction cannot fix a failure before action selection. Use observed evidence, distinguish hypotheses from facts, '
            'and learn from prior rejected proposals. Positive reasoning_characters is measured evidence that reasoning was already active, not disabled. '
            'Previously tested settings are excluded from the proposal schema; propose an untested experiment. Do not change tools, permissions, verification, model or task. '
            'Return JSON hypothesis, runtime, abstain. The harness will execute real browser tests; do not claim success.')
    payload={'current_strategy':incumbent,'development':[dict(t,outcome=r) for t,r in zip(training,results)],'previous_experiments':feedback[-2:]}
    messages=[{'role':'system','content':system},{'role':'user','content':json.dumps(payload)}]
    started=time.monotonic()
    raw=cli._chat(dict(cfg,response_tokens=900,response_schema=schema),messages)
    value=json.loads(raw)
    runtime=value['runtime']
    if set(runtime)!={'enable_thinking','response_tokens'} or runtime['enable_thinking'] not in ('runtime','off') or runtime['response_tokens'] not in (512,1024,2048):
        raise ValueError('Unqualified runtime intervention')
    if runtime in attempted and not value['abstain']:raise ValueError('Repeated previously tested runtime intervention')
    return {**value,'instruction':'','model':cfg['compute_model'],'seconds':time.monotonic()-started,'raw':raw,'request_messages':messages}


def retain(baseline, candidate):
    """Compare per-case repeat totals, not one noisy paired outcome."""
    if len(baseline) != len(candidate) or not baseline:
        return False
    if any(r.get('status') != 'finished' for r in baseline + candidate):
        return False
    def counts(rows, variant, metric):
        return sum(r.get('result', {}).get('metrics', {}).get(metric) is True
                   for r in rows if r['variant'] == variant)
    variants = {r['variant'] for r in baseline}
    if variants != {r['variant'] for r in candidate}:
        return False
    for variant in variants:
        if sum(r['variant']==variant for r in baseline) != sum(r['variant']==variant for r in candidate):
            return False
        for metric in ('complete', 'clean'):
            if counts(candidate, variant, metric) < counts(baseline, variant, metric):
                return False
    return any(counts(candidate, v, m) > counts(baseline, v, m)
               for v in variants for m in ('complete', 'clean'))


def qualify_confirmation(root, report, plan):
    """Retain proven lab settings with their exact scope; never change production."""
    baseline=[r for r in report['trials'] if r['arm']=='lab1-fixed']
    candidate=[r for r in report['trials'] if r['arm']=='lab1-learning']
    expected={(v,r) for v in DEVELOPMENT+EVALUATION for r in range(3)}
    complete_matrix=all({(r['variant'],r['repeat']) for r in rows}==expected and len(rows)==18 for rows in (baseline,candidate))
    confirmed=bool(report.get('confirmation_source')) and complete_matrix and retain(baseline,candidate)
    result={'confirmed_on_known_templates':confirmed,'production_enabled':False,
            'scope':'Six isolated browser templates, three fresh repetitions; not personal Chrome or general desktop qualification',
            'controller_model':plan['route']['compute_model'],'source_checkpoint':plan['checkpoint'],
            'candidate_source':report.get('confirmation_source'),'summary':summary(report)}
    result['by_variant']={variant:{name:{'attempts':sum(r['variant']==variant for r in rows),
        'complete':sum(r['variant']==variant and r.get('result',{}).get('metrics',{}).get('complete') is True for r in rows)}
        for name,rows in (('baseline',baseline),('candidate',candidate))} for variant in DEVELOPMENT+EVALUATION}
    write(root/'qualification.json',result)
    if confirmed:
        frozen=json.loads((root/'frozen.json').read_text())
        key=hashlib.sha256((result['controller_model']+plan['checkpoint']+'isolated-login-six-templates').encode()).hexdigest()[:20]
        library=ROOT.parent/'skycom-labs/learning-library';library.mkdir(exist_ok=True,mode=0o700)
        write(library/(key+'.json'),{**result,'strategy':frozen['lab1-learning'],'evidence':str(root),
                                   'frozen_sha256':hashlib.sha256((root/'frozen.json').read_bytes()).hexdigest()})
    return result


def run(args):
    from skycom.labs_runtime import gemma_route, qwen_route
    started=time.monotonic()
    try:
        with gemma_route() as route:
            with qwen_route() as proposer_route:
                return experiment(args, json.loads(route.read_text())['gemma4'], proposer_route)
    finally:
        root=getattr(args,'_campaign_root',None)
        if root and (root/'report.json').exists():
            report=json.loads((root/'report.json').read_text())
            report['command_seconds_including_runtime_setup_and_cleanup']=time.monotonic()-started
            write(root/'report.json',report)


def experiment(args, route, proposer_route):
    sys.path.insert(0, str(ROOT))
    from skycom import cli, structured
    from skycom.labs_isolation import prepare
    from skycom.self_improve import propose
    from bench.login_proposal import semantic_history, instruction_errors
    manifest = next(m for m in manifests() if m['lab']==1)
    if verify(manifest): raise ValueError('Baseline source changed')
    root=ROOT.parent/'skycom-labs/runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-learning-loop')
    root.mkdir(parents=True, mode=0o700)
    args._campaign_root=root
    sources=root/'harness-source';sources.mkdir()
    source_hashes={}
    for name in ('labs_learning.py','labs_isolation.py','labs_runtime.py','labs_transport.py','self_improve.py','structured.py','cli.py'):
        source=Path(__file__).with_name(name)
        content=source.read_bytes();(sources/name).write_bytes(content)
        source_hashes[name]=hashlib.sha256(content).hexdigest()
    runtime=root/'runtime'; overlay=prepare(Path(manifest['checkout']),runtime)
    if getattr(args,'surface','instruction')=='runtime' or getattr(args,'confirm',None) or getattr(args,'seed',None):
        # Same transport plumbing in both arms; otherwise the journal silently
        # drops the output-limit setting before the controller can use it.
        source=runtime/'src/skycom/structured.py'
        before=source.read_text();needle="keys = ('candidate_instruction', 'compute_provider'"
        if before.count(needle)!=1:raise ValueError('Runtime settings transport contract changed')
        after=before.replace(needle,"keys = ('response_tokens', 'candidate_instruction', 'compute_provider'")
        source.write_text(after)
        overlay['runtime_settings_transport']={'before':hashlib.sha256(before.encode()).hexdigest(),'after':hashlib.sha256(after.encode()).hexdigest(),'applied_to':'all arms'}
    config=root/'config/profiles'; config.mkdir(parents=True,mode=0o700)
    for model in ('gemma4','qwen36'):
        cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/f'{model}.toml')
        if model=='gemma4':
            cfg.update({k:v for k,v in route.items() if k.startswith('compute_')})
            cfg['context_tokens']='8192'
        else:
            cfg.update({k:v for k,v in proposer_route.items() if k.startswith('compute_')})
            cfg['context_tokens']='32768'
        # Preserve only profile configuration, not loader-derived objects.
        original=__import__('tomllib').loads((Path.home()/'.config/skycom/profiles'/f'{model}.toml').read_text())
        original.update({k:v for k,v in cfg.items() if k.startswith('compute_') or k=='context_tokens'})
        path=config/f'{model}.toml';path.write_text('\n'.join(k+' = '+json.dumps(v) for k,v in original.items())+'\n');path.chmod(0o600)
    proposer=cli.load_cfg(config/'qwen36.toml')
    confirmation=getattr(args,'confirm',None)
    evaluation=DEVELOPMENT+EVALUATION if confirmation else EVALUATION
    rounds=0 if confirmation else args.rounds
    surface=getattr(args,'surface','instruction')
    if confirmation:
        confirmed=json.loads(confirmation.read_text()).get('lab1-learning')
        surface='runtime' if isinstance(confirmed,dict) and confirmed.get('runtime') else 'instruction'
    plan={'surface':surface,'development':[] if confirmation else list(DEVELOPMENT),'evaluation':list(evaluation),'rounds':rounds,'development_repeats':2,'evaluation_repeats':3,
          'controller':'gemma4','proposer':'qwen36','proposer_context_tokens':32768,'checkpoint':manifest['checkpoint'],'overlay':overlay,
          'route':route,'proposer_route':proposer_route,'automatic_promotion':False,'scope':'Model-authored '+surface+' changes; real isolated browser actions. Existing templates, not novel tasks.',
          'source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'harness_sources':source_hashes}
    write(root/'plan.json',plan)
    report={'status':'running','approach':'LABS/3 feedback-learning','scope':plan['scope'],'trials':[],'development':[],'blockers':[],'learning_rounds':[],'promotion_eligible':False}
    write(root/'report.json',report)
    print('Learning campaign: '+str(root),flush=True)
    serial=0
    def save():
        report['summary']=summary(report);write(root/'report.json',report)
    def execute(variant,arm,repeat,instruction,phase):
        nonlocal serial
        serial+=1; out=root/'episodes'/f'{serial:03d}-{arm}-{variant}'
        cmd=[sys.executable,str(sources/'labs_transport.py'),'--profiles','gemma4','--variant',variant,'--output',str(out)]
        strategy=instruction if isinstance(instruction,dict) else {'instruction':instruction}
        if strategy.get('instruction'):
            patch=out.with_suffix('.candidate.json');write(patch,{'instruction':strategy['instruction'],'abstain':False});cmd+=['--candidate',str(patch)]
        out.parent.mkdir(exist_ok=True)
        env=environment(out);env['SKYCOM_CONFIG_DIR']=str(config.parent);env['PYTHONPATH']=str(runtime/'src')+':'+str(runtime)
        usage=out.with_suffix('.usage.jsonl');env['SKYCOM_LAB_USAGE']=str(usage)
        if strategy.get('runtime'):
            local_config=out.with_suffix('.config');(local_config/'profiles').mkdir(parents=True,mode=0o700)
            values=__import__('tomllib').loads((config/'gemma4.toml').read_text())
            update=strategy['runtime']
            if set(update)!={'enable_thinking','response_tokens'} or update['enable_thinking'] not in ('runtime','off') or update['response_tokens'] not in (512,1024,2048):raise ValueError('Invalid runtime settings')
            values.update({k:str(v) for k,v in update.items()})
            path=local_config/'profiles/gemma4.toml';path.write_text('\n'.join(k+' = '+json.dumps(v) for k,v in values.items())+'\n');path.chmod(0o600)
            env['SKYCOM_CONFIG_DIR']=str(local_config)
        row={'model':'gemma4','arm':arm,'variant':variant,'repeat':repeat,'phase':phase,'evidence':str(out)}
        print(f'{phase}: {arm} {variant} repeat {repeat+1}',flush=True)
        try:
            with out.with_suffix('.log').open('w') as log:
                done=subprocess.run(cmd,cwd=runtime,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=180)
            if done.returncode:raise RuntimeError('Worker exit '+str(done.returncode))
            row.update(status='finished',result=json.loads((out/'report.json').read_text())['trials'][0])
            calls=[json.loads(line) for line in usage.read_text().splitlines()] if usage.exists() else []
            row['result']['transport']={'calls':len(calls),'prompt_tokens':sum(c.get('prompt_tokens') or 0 for c in calls),
                'completion_tokens':sum(c.get('completion_tokens') or 0 for c in calls),
                'usage_complete':bool(calls) and all(c.get('prompt_tokens') is not None and c.get('completion_tokens') is not None for c in calls),
                'reasoning_characters':sum(c['reasoning_characters'] for c in calls),
                'empty_answers':sum(c['content_characters']==0 for c in calls),'length_stops':sum(c.get('finish_reason')=='length' for c in calls)}
        except KeyboardInterrupt:
            row.update(status='interrupted',reason='Experiment interrupted during this worker attempt')
            (report['trials'] if phase=='evaluation' else report['development']).append(row);save();raise
        except Exception as exc:row.update(status='blocked',reason=str(exc))
        (report['trials'] if phase=='evaluation' else report['development']).append(row);save()
        return row
    def batch(arms,variants,repeats,phase,seed):
        order=[(v,a,r) for v in variants for a in arms for r in range(repeats)]
        random.Random(seed).shuffle(order)
        rows={a:[] for a in arms}
        for v,a,r in order:rows[a].append(execute(v,a,r,arms[a],phase))
        return rows
    incumbent='';feedback=[];last_candidate=None
    seed=getattr(args,'seed',None)
    if seed:
        if confirmation:raise ValueError('Cannot learn from a seed during a frozen confirmation')
        seed=seed.resolve()
        if not seed.is_relative_to((ROOT.parent/'skycom-labs/runs').resolve()):raise ValueError('Seed must be an existing lab artifact')
        incumbent=json.loads(seed.read_text()).get('lab1-learning')
        if not incumbent or not isinstance(incumbent,(str,dict)):raise ValueError('Seed contains no learned strategy')
        report['seed_strategy']={'path':str(seed),'sha256':hashlib.sha256(seed.read_bytes()).hexdigest()};save()
    prior=getattr(args,'prior',None)
    if prior:
        prior=prior.resolve()
        if not prior.is_relative_to((ROOT.parent/'skycom-labs/runs').resolve()):raise ValueError('Prior evidence must be a local lab campaign')
        previous=json.loads((prior/'report.json').read_text())
        previous_plan=json.loads((prior/'plan.json').read_text())
        if previous_plan.get('surface')!=surface or previous_plan.get('route',{}).get('compute_model')!=route['compute_model']:raise ValueError('Prior surface/model mismatch')
        for row in previous.get('learning_rounds',[]):
            if not row.get('outcomes'):continue
            old=json.loads((prior/f"round-{row['round']}-proposal.json").read_text())
            strategy={'instruction':old['instruction'],'runtime':old['runtime']} if surface=='runtime' else old['instruction']
            feedback.append({'strategy':strategy,'hypothesis':old['hypothesis'],'outcomes':row['outcomes'],'retained':row['retained']})
        report['prior_development']={'campaign':prior.name,'experiments':len(feedback),'report_sha256':hashlib.sha256((prior/'report.json').read_bytes()).hexdigest()};save()
    if confirmation:
        frozen=json.loads(confirmation.read_text())
        incumbent=frozen.get('lab1-learning')
        if not incumbent or not isinstance(incumbent,(str,dict)):raise ValueError('Confirmation requires a real frozen strategy change')
        report['confirmation_source']={'path':str(confirmation.resolve()),'sha256':hashlib.sha256(confirmation.read_bytes()).hexdigest()}
    try:
        evidence=[] if confirmation else batch({'incumbent':incumbent},DEVELOPMENT,2,'development',417)['incumbent']
        for round_no in range(1,rounds+1):
            # Feed failures/recoveries from actual executions, never evaluation outcomes.
            failed=[r for r in evidence if r.get('result',{}).get('metrics',{}).get('clean') is not True and r['status']=='finished']
            if not failed:
                report['stop_reason']='No observed development failure or recovery';break
            selected=[]
            for row in failed:
                if surface=='instruction' and not row['result'].get('decision_calls'):
                    report['blockers'].append({'model':'gemma4','arm':'instruction-learning','reason':'Failure before the editable action-instruction surface','variant':row['variant'],'evidence':row['evidence']})
                    continue
                if row['variant'] not in {r['variant'] for r in selected}:selected.append(row)
            if not selected:
                report['stop_reason']='Remaining failures precede the editable instruction surface';save();break
            training=[];results=[];observations=[]
            for row in selected[:2]:
                events=[]
                for journal in (Path(row['evidence'])/'state/tasks').glob('*/events.jsonl'):
                    events.extend(json.loads(s) for s in journal.read_text().splitlines())
                first,history=semantic_history(events);observations.append(first)
                training.append({'task':events[0]['task'],'observation':first})
                results.append({'response':{'history':history,'metrics':row['result']['metrics'],'transport':row['result'].get('transport'),'server_events':row['result'].get('server_events',[])},'passed':row['result']['metrics']['complete'],'provenance':'Real HTTPS browser execution with independent server verification'})
            prompt=('Improve this structured browser controller from actual development failures. Return a complete reusable instruction patch, hypothesis and abstain. '
                    'Use the actual controller protocol and observed actions. Diagnose the causal error. Preserve successful behavior and explicitly requested replacements. '
                    'Do not invent tools, embed account names, passwords, field references, URLs, or change verification. No shell commands. '
                    'The patch is injected into the action chooser system prompt only, AFTER checklist creation. It cannot repair initial checklist creation, transport, or verification code. Previous rejected patches and outcomes are evidence; propose a different repair if they failed. '
                    'A bounded real-browser experiment will test your patch. Abstain if no justified repair exists.')
            candidate=measured_proposal(lambda:runtime_proposal(proposer,training,results,incumbent,feedback) if surface=='runtime' else propose(proposer,training,results,incumbent.get('instruction','') if isinstance(incumbent,dict) else incumbent,prompt_override=prompt,
                              context={'controller_instructions':structured.SYSTEM,'controller_model':route['compute_model'],'retained_runtime':incumbent.get('runtime') if isinstance(incumbent,dict) else None,'tools':'Use observed browser action references at runtime; private_fill obtains supplied secret without exposing it.'},feedback_override=feedback[-2:]),root/f'round-{round_no}-proposal.usage.jsonl')
            path=root/f'round-{round_no}-proposal.json';write(path,candidate)
            errors=instruction_errors(candidate['instruction'],observations)
            strategy=combine_strategy(incumbent,candidate,surface)
            record={'round':round_no,'proposer_model':candidate['model'],'hypothesis':candidate['hypothesis'],'instruction_changed':strategy!=incumbent,'surface':surface,'status':'proposed','retained':False}
            report['learning_rounds'].append(record);save()
            if candidate['abstain'] or not strategy or strategy==incumbent or errors:
                record.update(status='abstained-or-invalid',validation_errors=errors);save();continue
            compared=batch({'incumbent':incumbent,'candidate':strategy},DEVELOPMENT,2,'development',417+round_no)
            accepted=retain(compared['incumbent'],compared['candidate'])
            record.update(status='retained-for-validation' if accepted else 'rejected',retained=accepted,
                          outcomes={k:summary({'trials':v}) for k,v in compared.items()});save()
            feedback.append({'strategy':strategy,'hypothesis':candidate['hypothesis'],'retained':accepted,'outcomes':record['outcomes']})
            if accepted:incumbent=strategy
            evidence=compared['candidate']
            last_candidate=candidate
        write(root/'frozen.json',{'lab1-fixed':None,'lab1-learning':incumbent or None})
        report['instruction_changed']=bool(incumbent);save()
        if incumbent:
            batch({'lab1-fixed':None,'lab1-learning':incumbent},evaluation,3,'evaluation',20417 if confirmation else 10417)
        else:report['stop_reason']='No candidate earned development retention; no duplicate baseline labelled as learning'
        report['status']='finished-with-blockers' if any(r.get('status')!='finished' for r in report['trials']+report['development']) else 'finished';save()
        report['qualification']=qualify_confirmation(root,report,plan);save()
    except BaseException as exc:
        report.update(status='interrupted' if isinstance(exc,KeyboardInterrupt) else 'failed',error=str(exc));save();raise
    print(json.dumps({'campaign':str(root),'summary':report['summary'],'rounds':report['learning_rounds']},indent=2),flush=True)
    return 0
