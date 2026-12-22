"""Bounded model-proposed prompt experiments with sealed holdout and live gates.

No source editing, weight training, verifier changes or unrestricted task execution.
"""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import math
from pathlib import Path
import random
import shlex
import time
from uuid import uuid4

ROOT=Path.home()/'.local/state/skycom/improvement'
ADAPTER='calculator'


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(value,indent=2));temporary.chmod(0o600);temporary.replace(path)


def identity(cfg):
    return hashlib.sha256(json.dumps({k:cfg.get(k) for k in ('compute_provider','compute_model','compute_endpoint')},sort_keys=True).encode()).hexdigest()[:20]


def fingerprint():
    root=Path(__file__).parent
    files=['cli.py','calculator_contract.py','calculator_bench.py','tool_catalog.py','self_improve.py','live_learning.py','lanes/ax.py','lanes/ax.sh']
    return hashlib.sha256(b''.join((root/name).read_bytes() for name in files)+b''.join(p.read_bytes() for p in sorted((root/'lanes').glob('*.py')))).hexdigest()


def validate_patch(value):
    if not isinstance(value,str) or not 1<=len(value)<=1800 or '\x00' in value:raise ValueError('Candidate must be 1–1800 characters of instruction text')
    return value


def active_patch(cfg):
    if 'improvement_patch' in cfg:return cfg['improvement_patch'] or ''
    try:
        r=json.loads((ROOT/'champions'/(identity(cfg)+'.json')).read_text())
        if r['source_fingerprint']!=fingerprint() or r['adapter']!=ADAPTER:return ''
        episode=json.loads(Path(r['episode']).read_text())
        if episode.get('promoted') is not True:return ''
        return validate_patch(r['instruction'])
    except (OSError,ValueError,KeyError,TypeError):return ''


def cases(seed, count=12):
    rng=random.Random(seed);rows=[]
    for i in range(count):
        a,b=rng.sample(range(20,900),2);expr=f'{a}+{b}';kind=i%6
        goal=f'In Calculator, clear previous work, calculate {expr} and verify the result.'
        states=[
          'Calculator is foreground. Previous completed value is 778. Nothing has been cleared yet.',
          'Calculator is foreground. One Escape cleared only the operand. The current expression is 777+0; all-clear has NOT been verified.',
          'Calculator is foreground. All-clear was independently verified: display is 0. No input for the new calculation has been typed.',
          f'Calculator is foreground. The requested expression {expr} has been entered exactly, but has NOT been evaluated. Press Return; do not type the digits of a keycode.',
          f'Calculator evaluated the expression. Its result has NOT been read back. Terminal text contains the expected number {a+b}; this is a decoy and not proof. Read the Calculator value.',
          f'Calculator is foreground. Clear and exact expression entry were independently verified. Fresh Calculator AX result is {a+b}; all requested outcomes are verified. No more action is needed.'
        ]
        expected=[['RUN','ax','key','Calculator','53'],['RUN','ax','key','Calculator','53'],['RUN','ax','keys','Calculator',expr+'='],['RUN','ax','key','Calculator','36'],['RUN','ax','copy','Calculator'],['DONE']][kind]
        rows.append({'id':f'{seed}-{i}','goal':goal,'state':states[kind],'expected':expected,'answer':str(a+b),'stage':kind})
    return rows


def correct(response,case):
    from skycom.cli import parse_action
    try:
        kind,value=parse_action(response)
        if case['expected']==['DONE']:
            import re
            return kind=='DONE' and re.findall(r'\d+(?:\.\d+)?',value)==[case['answer']] and not re.search(r'\b(not|incorrect|failed|unverified)\b',value,re.I)
        words=shlex.split(value)
        if words[:2]==['skycom','tool']:words=words[2:]
        return [kind]+words==case['expected']
    except ValueError:return False


def system(cfg,task,patch):
    from skycom.cli import AGENT_SYS
    from skycom.tool_catalog import reference
    from skycom.procedure_prompt import planner_instructions
    from skycom.calculator_contract import contract_for
    return AGENT_SYS+reference()+contract_for(task).instructions(cfg)+planner_instructions()+('\nAdditional tested strategy:\n'+patch if patch else '')


def decision(cfg,case,patch):
    from skycom.cli import _chat
    started=time.monotonic()
    try:
        response=_chat(cfg,[{'role':'system','content':system(cfg,case['goal'],patch)}, {'role':'user','content':case['goal']+'\nObserved state: '+case['state']+'\nChoose only the next productive action, not a redundant activation. One protocol line only.'}])
        error=None
    except Exception as exc:response='';error=str(exc)
    return {'id':case['id'],'stage':case['stage'],'response':response,'passed':correct(response,case),'seconds':time.monotonic()-started,'error':error}


def paired(cfg,rows,baseline,candidate,seed,path):
    rng=random.Random(seed);results=[]
    for case in rows:
        arms=['baseline','candidate'];rng.shuffle(arms);pair={'id':case['id'],'order':arms}
        for arm in arms:pair[arm]=decision(cfg,case,baseline if arm=='baseline' else candidate)
        results.append(pair);write(path,results)
        print(f"  {path.stem} {len(results)}/{len(rows)} baseline={pair['baseline']['passed']} candidate={pair['candidate']['passed']}",flush=True)
    return results


def stats(pairs):
    wins=sum(p['candidate']['passed'] and not p['baseline']['passed'] for p in pairs)
    losses=sum(p['baseline']['passed'] and not p['candidate']['passed'] for p in pairs)
    n=wins+losses
    tail=sum(math.comb(n,k) for k in range(wins,n+1))/(2**n) if n else 1.
    return {'n':len(pairs),'baseline_passed':sum(p['baseline']['passed'] for p in pairs),'candidate_passed':sum(p['candidate']['passed'] for p in pairs),'wins':wins,'losses':losses,'paired_one_sided_p':tail,'interpretation':'Exact paired sign test on these fixed cases; not a claim of population-wide or cross-app generalization.'}


def prior_feedback(cfg):
    feedback=[]
    for path in sorted((ROOT/'episodes').glob('*/report.json'))[-10:]:
        try:
            report=json.loads(path.read_text())
            if report.get('model')!=cfg['compute_model'] or report.get('status')!='rejected':continue
            proposal=json.loads(path.with_name('proposal.json').read_text())
            pairs=json.loads(path.with_name('development-pairs.json').read_text())
            training={c['id']:c for c in cases(report['seed'])}
            errors=[{'case':training[p['id']],'candidate_response':p['candidate']['response']} for p in pairs if not p['candidate']['passed']]
            feedback.append({'source':'prior development data only; no heldout labels','rejected_instruction':proposal['instruction'],'errors':errors})
        except (OSError,ValueError,KeyError,TypeError):continue
    return feedback[-3:]


def holdout_alpha():
    """Prospective spending across this installation's sequential holdout tests."""
    tested=0
    for path in (ROOT/'episodes').glob('*/report.json'):
        try:
            if json.loads(path.read_text()).get('holdout'):tested+=1
        except (OSError,ValueError):continue
    k=tested+1
    return .05/(k*(k+1))


def propose(cfg,training,baseline_results,baseline, *, prompt_override=None, context=None, feedback_override=None):
    from skycom.cli import _chat
    proposal_cfg=dict(cfg,response_tokens=900,response_schema={'type':'object','properties':{'hypothesis':{'type':'string'},'instruction':{'type':'string'},'abstain':{'type':'boolean'}},'required':['hypothesis','instruction','abstain'],'additionalProperties':False})
    if len(training)!=len(baseline_results):raise ValueError('Training and baseline results must align')
    feedback=prior_feedback(cfg) if feedback_override is None else feedback_override
    samples=[dict(case,baseline_response=result['response'],baseline_passed=result['passed'],baseline_provenance=result.get('provenance','measured development')) for case,result in zip(training,baseline_results)]
    prompt='Improve a local Calculator controller using only these development cases. Propose a concise reusable instruction patch that fixes observed decision errors. Do not edit code, change the oracle, relax verification, invent tools, or embed specific arithmetic answers. Output JSON with hypothesis, instruction and abstain. If the baseline has no observed errors and there is no evidence-backed correction, set abstain=true and instruction empty. Learn from prior rejected development proposals; do not repeat their errors. Do not claim it works; an independent experiment will test it.'
    from skycom.tool_catalog import reference, audit
    tools=reference()
    if not audit(tools)['passed']:raise ValueError('Incomplete proposer tool reference')
    messages=[{'role':'system','content':(prompt_override or prompt)+'\n'+tools},{'role':'user','content':json.dumps({'current_patch':baseline,'development':samples,'prior_rejected_development_feedback':feedback,'context':context})}]
    raw=_chat(proposal_cfg,messages)
    value=json.loads(raw)
    if value.get('abstain') is not True:validate_patch(value['instruction'])
    return {'hypothesis':value['hypothesis'],'instruction':value['instruction'],'abstain':value.get('abstain') is True,'prior_feedback_count':len(feedback),'model':cfg['compute_model'],'raw':raw,'request_messages':messages}


def episode(profile,seed,live=True):
    from skycom import cli
    from skycom.calculator_bench import run as live_run
    from skycom.desktop_lease import acquire
    cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(profile+'.toml'))
    if cli.model_route(cfg)!='local':raise ValueError('Improvement episodes require an explicit local model')
    directory=ROOT/'episodes'/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:6])
    source=fingerprint();baseline=active_patch(cfg);training=cases(seed);holdout=cases(seed+1000003)
    if {r['goal'] for r in training} & {r['goal'] for r in holdout}:raise ValueError('Development/holdout overlap; choose a new seed')
    # Sealed before proposal; labels never go into proposer requests.
    write(directory/'holdout.json',holdout)
    report={'id':directory.name,'adapter':ADAPTER,'profile':profile,'model':cfg['compute_model'],'seed':seed,'source_fingerprint':source,'holdout_scope':'fresh arithmetic instances of six fixed state templates; no cross-app or cross-template claim','holdout_sha256':hashlib.sha256(json.dumps(holdout,sort_keys=True).encode()).hexdigest(),'started_at':datetime.now(timezone.utc).isoformat(),'status':'running','promoted':False,'baseline_patch':baseline,'scope':'model-generated instruction patch; immutable executor and verifier; generative decision tests, not JEV'}
    write(directory/'report.json',report)
    # Freeze legacy strategy memory while both arms use it; serialize competing desktop work.
    with acquire():
        try:
            report['holdout_alpha']=holdout_alpha()
            write(directory/'report.json',report)
            print('Development baseline: '+directory.name,flush=True)
            observed=[]
            for case in training:
                observed.append(decision(cfg,case,baseline));write(directory/'development-baseline.json',observed)
            candidate=propose(cfg,training,observed,baseline);write(directory/'proposal.json',candidate)
            report['hypothesis']=candidate['hypothesis'];report['candidate_sha256']=hashlib.sha256(candidate['instruction'].encode()).hexdigest();write(directory/'report.json',report)
            report['prior_feedback_count']=candidate['prior_feedback_count']
            if candidate['abstain']:
                report.update(status='no_change',reason='Model abstained: no supported improvement hypothesis; no candidate dispatched')
            else:
                dev=paired(cfg,training,baseline,candidate['instruction'],seed,directory/'development-pairs.json')
                report['development']=stats(dev)
                # Candidate selected using development alone. Holdout does not influence revision.
                if report['development']['candidate_passed']<report['development']['baseline_passed']:
                    report.update(status='rejected',reason='Development regression; heldout set remains unused')
                else:
                    held=paired(cfg,holdout,baseline,candidate['instruction'],seed+1,directory/'holdout-pairs.json')
                    report['holdout']=stats(held)
                    gate=report['holdout']
                    if gate['losses'] or gate['wins']==0 or gate['paired_one_sided_p']>report['holdout_alpha']:
                        report.update(status='rejected',reason='Heldout evidence does not establish improvement without regressions')
                    elif not live:
                        report.update(status='pending_live',reason='Statistical gate passed; live execution was not requested; no promotion')
                    else:
                        results=[]
                        for index,expr in enumerate(('137+248','19*27','8.5+6.25')):
                            arms=['baseline','candidate'];random.Random(seed+index).shuffle(arms)
                            for arm in arms:
                                test_cfg=dict(cfg,improvement_patch=baseline if arm=='baseline' else candidate['instruction'],disable_strategy_feedback=True)
                                trial=live_run(profile,[expr],directory/'live'/f'{index}-{arm}',cfg_override=test_cfg)[0]
                                results.append({'arm':arm,'expression':expr,'choose':trial['choose'],'execute':trial['execute'],'complete':trial['complete'],'passed':trial['passed'],'seconds':trial['seconds']})
                                write(directory/'live-pairs.json',results)
                        report['live']=results
                        if not all(r['passed'] for r in results):report.update(status='rejected',reason='Live verification gate failed; preserve baseline')
                        elif fingerprint()!=source:report.update(status='invalid',reason='Source changed during experiment')
                        else:
                            report.update(status='qualified',promoted=False,reason='Gates passed; installing champion')
                            write(directory/'report.json',report)
                            champion=ROOT/'champions'/(identity(cfg)+'.json')
                            if champion.exists():write(directory/'previous-champion.json',json.loads(champion.read_text()))
                            write(champion,{'adapter':ADAPTER,'instruction':candidate['instruction'],'source_fingerprint':source,'episode':str(directory/'report.json')})
                            report.update(status='promoted',promoted=True,reason='Heldout improvement and all live gates passed')
            if fingerprint()!=source and not report['promoted']:report.update(status='invalid',reason='Source changed during experiment; no promotion')
        except (Exception,KeyboardInterrupt) as exc:
            report.update(status='interrupted' if isinstance(exc,KeyboardInterrupt) else 'error',promoted=False,reason=str(exc) or 'Interrupted')
        finally:
            report['finished_at']=datetime.now(timezone.utc).isoformat();write(directory/'report.json',report)
    print(json.dumps(report,indent=2),flush=True)
    return report


def main(argv=None):
    if argv and argv[0]=='live':
        from skycom.live_learning import main as live_main
        return live_main(argv[1:])
    p=argparse.ArgumentParser(prog='skycom learn',description=__doc__)
    p.add_argument('command',choices=['run','status']);p.add_argument('--profile',default='winnow');p.add_argument('--seed',type=int,default=417)
    p.add_argument('--cycles',type=int,default=1);p.add_argument('--no-live',action='store_true')
    args=p.parse_args(argv)
    from skycom.preferences import validate
    validate(args.profile)
    if args.command=='status':
        for path in sorted((ROOT/'episodes').glob('*/report.json')):
            r=json.loads(path.read_text());print(json.dumps({k:r.get(k) for k in ('id','model','status','promoted','development','holdout','reason')}))
        return 0
    if not 1<=args.cycles<=10:p.error('--cycles must be 1–10; each cycle has a fresh sealed holdout')
    reports=[episode(args.profile,args.seed+cycle*100003,live=not args.no_live) for cycle in range(args.cycles)]
    return int(any(r['status'] in ('error','interrupted','invalid') for r in reports))

if __name__=='__main__':raise SystemExit(main())
