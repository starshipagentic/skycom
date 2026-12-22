"""Public projection of terminal experiments; never export raw task/command data."""
import json
import re
from pathlib import Path


def login_trial_metrics(directory, trial):
    from skycom.login_metrics import score
    events=[]
    try:
        ids=trial['journal_ids']
        if not ids or any(not re.fullmatch('[a-f0-9]{32}',ident) for ident in ids):return None
        for ident in ids:
            events.extend(json.loads(line) for line in (directory/'state/tasks'/ident/'events.jsonl').read_text().splitlines())
        return score(events,trial.get('variant','preserve'),trial['complete'],trial['controller_result'])
    except (OSError,ValueError,KeyError,TypeError):return None


def login_results(root):
    """Fixed-field fixture projection. Never export raw prompts or credentials."""
    groups=[]
    for name in ('structured-transport-fixed','structured-repeats','structured-candidate-1','heldout-replace','heldout-reordered','rejected-password','recover-password','qwen-recovery-candidate','qwen-noop-guard','qwen-noop-repeat','redirect-chain-fixed','redirect-candidate-2','redirect-candidate-2-transfer-replace','redirect-candidate-2-transfer-reordered'):
        try:
            report=json.loads((root/name/'report.json').read_text())
            rows={}
            for trial in report['trials']:
                model=trial['model']
                row=rows.setdefault(model,{'model':model,'trials':0,'completed':0,'seconds':[],'decisions':[],'refusals':0,
                                           'scored_trials':0,'choose':0,'execute':0,'complete':0,'clean':0,'recovered':0})
                row['trials']+=1;row['completed']+=trial.get('complete') is True
                row['seconds'].append(trial['seconds']);row['decisions'].append(trial['decision_calls'])
                row['refusals']+=trial['refusals']
                metrics=login_trial_metrics(root/name,trial)
                if metrics:
                    row['scored_trials']+=1
                    for field in ('choose','execute','complete','clean','recovered'):row[field]+=metrics[field] is True
            groups.append({'id':name,'candidate':'candidate' in name,'variant':report['trials'][0].get('variant','preserve') if report['trials'] else 'pending','repair':'already-satisfied fill guard' if name.startswith('qwen-noop') else None,'models':list(rows.values())})
        except (OSError,ValueError,KeyError,TypeError):continue
    return groups


def everyday_results(root):
    """Fixed public outcome fields, excluding raw desktop observations and commands."""
    rows=[]
    for path in sorted(root.glob('*/result.json')):
        try:
            raw=json.loads(path.read_text())
            if raw.get('case') not in ('appearance-api','appearance-ui','chrome-travis-warm','chrome-starship-warm'):continue
            rows.append({'id':path.parent.name,'model':raw['model'],'case':raw['case'],
                         'candidate':bool(raw.get('candidate')),
                         'controller_completed':raw.get('exit_code')==0,
                         'outcome_matches':raw.get('outcome_matches') is True,
                         'status':raw.get('status'),'seconds':raw.get('action_seconds'),
                         'decisions':sum(e.get('kind')=='inference' for e in raw.get('events',[])),
                         'actions':sum(e.get('kind')=='command' for e in raw.get('events',[])),
                         'restored':raw.get('restored') is True,
                         'preservation_verified':raw.get('existing_tabs_windows_preserved'),
                         'foreground_verified':raw.get('chrome_foreground_verified'),
                         'screenshot_available':bool(raw.get('screenshot')),
                         'promoted':False})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def install_results(root):
    from skycom.procedure_history import root_path
    from skycom.procedure_trace import STAGES
    rows=[]
    for path in sorted(root.glob('*-install-owned-*/report.json')):
        try:
            raw=json.loads(path.read_text());stages=[]
            for reference in raw.get('receipts',[]):
                receipt_path=Path(reference)
                if receipt_path.parent!=root_path() or not re.fullmatch('[a-f0-9]{32}.json',receipt_path.name):continue
                receipt=json.loads(receipt_path.read_text())
                if receipt.get('procedure')!='ente-auth-install-check-v1':continue
                for event in receipt.get('stages',[]):
                    if event.get('stage') in STAGES and event.get('state') in ('completed','failed'):
                        stages.append({key:event.get(key) for key in ('stage','state','seconds')})
            rows.append({'id':path.parent.name,'model':raw['model'],
                         'seconds':raw['seconds'],'decisions':raw['model_steps'],
                         'actions':len(raw['commands']),'stages':stages,
                         **{key:raw.get(key) is True for key in ('choose','execute','complete')},
                         'cleanup_verified':bool(raw.get('owned_copy_cleanup')) and all(item is True for item in raw['owned_copy_cleanup'])})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def cli_login_results(root):
    rows=[]
    for path in sorted(root.glob('cli-private-*/report.json')):
        try:
            raw=json.loads(path.read_text());models=set()
            for journal in (path.parent/'state/tasks').glob('*/events.jsonl'):
                first=json.loads(journal.read_text().splitlines()[0]);model=first.get('cfg',{}).get('compute_model')
                if model:models.add(model)
            rows.append({'id':path.parent.name,'model':next(iter(models)) if len(models)==1 else 'unverified model identity',
                         'seconds':raw['seconds'],'decisions':raw['model_decisions'],'variant':raw.get('variant','redirect-chain'),
                         **{key:raw['metrics'].get(key) is True for key in ('choose','execute','complete','clean')},
                         'secret_scan_passed':raw.get('secret_found_in_artifacts') is False,
                         'rejection_checks':raw.get('private_rejection_checks',{})})
        except (OSError,ValueError,KeyError,TypeError,IndexError):continue
    return rows


def login_discovery_results(root):
    rows=[]
    for path in sorted(root.glob('discovery-*/report.json')):
        try:
            raw=json.loads(path.read_text())
            rows.append({'id':path.parent.name,'model':raw['model'],'seconds':raw['seconds'],
                         'page_read':raw['page_read'],'no_submission':raw['no_submission'],
                         'handoff_review':raw.get('handoff_review','Not reviewed'),
                         'login_completed':False})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def default_support(root):
    from statistics import median
    groups=[]
    for name,rows in [('Production CLI supplied-password login (redirect chain)',[r for r in cli_login_results(root/'login-capability') if r['variant']=='redirect-chain']),
                      ('Pinned download, installation and launch',install_results(root/'foundation-current'))]:
        models={}
        for row in rows:
            if row['model']=='unverified model identity':continue
            item=models.setdefault(row['model'],{'model':row['model'],'trials':0,'completed':0,'times':[]})
            item['trials']+=1;item['completed']+=row['complete'] is True;item['times'].append(row['seconds'])
        groups.append({'task':name,'models':[{'model':r['model'],'trials':r['trials'],'completed':r['completed'],'median_seconds':median(r['times'])} for r in models.values()]})
    return {'groups':groups,'scope':'Two specific repeated workflows; not a Foundation-wide ranking. Completion is more important than speed. Different model runtimes/hardware; observed end-to-end timing only.'}


def login_campaigns(root):
    rows=[]
    for path in sorted([*root.glob('automatic-loop-*/report.json'),*root.glob('cli-recovery-evaluation-*/report.json')]):
        try:
            raw=json.loads(path.read_text())
            rounds=[]
            entries=raw.get('rounds')
            if entries is None:
                entries=[dict(raw,round=1)]
            for entry in entries:
                trials=entry.get('trials',[])
                rounds.append({'round':entry['round'],'status':entry.get('status','recording'),
                               'retained':entry.get('retain_for_development') is True,
                               'trials':len(trials),'complete':sum(t['metrics']['complete'] is True for t in trials),
                               'comparison':entry.get('by_variant',{})})
            rows.append({'id':path.parent.name,'model':raw['model'],'status':raw['status'],
                         'seconds':raw.get('seconds'),'promoted':False,'rounds':rounds})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def login_learning_result(root):
    try:
        raw=json.loads((root/'proposal-redirect-2-evaluation.json').read_text())
        return {key:raw[key] for key in ('author_model','target_model','baseline_passes','baseline_trials','candidate_passes','candidate_trials','reordered_passes','reordered_trials','replace_passes','replace_trials','promoted','status')}
    except (OSError,ValueError,KeyError,TypeError):return None


def console_results(root):
    rows=[]
    for path in sorted(root.glob('*-console-owned*/report.json')):
        try:
            raw=json.loads(path.read_text())
            rows.append({'id':path.parent.name,'model':raw['model'],'seconds':raw['seconds'],
                         'model_steps':raw['model_steps'],'choose':raw.get('choose'),
                         'execute':raw.get('execute'),'complete':raw.get('complete') is True,
                         'desktop_required':bool(raw.get('blocker')),'restored':raw.get('restored') is True})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def gmail_results(root):
    """Public checks only; mailbox query/results and draft contents stay private."""
    rows=[]
    for path in sorted(root.glob('*-gmail-*/report.json')):
        try:
            raw=json.loads(path.read_text())
            receipts=raw.get('receipts',[])
            rows.append({'id':path.parent.name,'model':raw.get('model'),'seconds':raw.get('seconds'),
                         'draft_included':raw.get('draft_included') is True,
                         'draft_verified':any(r.get('procedure')=='gmail-unsent-draft-v1' and r.get('verified') is True and all(r.get('checks',{}).get(k) is True for k in ('saved_content_verified','recipient_empty','composer_closed','draft_left_unsent')) for r in receipts),
                         'choose':raw.get('single_sequence_selected') is True,
                         'execute':bool(receipts) and all(r.get('verified') is True for r in receipts),
                         'complete':raw.get('passed') is True,
                         'profile_restored':raw.get('harness_profile_restored') is True,
                         'focus_restored':raw.get('harness_focus_restored') is True,
                         'repeat_dispatch_prevented':bool(raw.get('dispatches_per_child')) and all(n==1 for n in raw['dispatches_per_child']),
                         'result_count':next((r.get('result_count') for r in receipts if r.get('procedure')=='gmail-search-v1'),None)})
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def snapshot(root=None):
    from skycom.terminal_intent import ROOT
    root=Path(root) if root is not None else ROOT
    runs=[]
    for path in sorted((root/'episodes').glob('*/report.json'),reverse=True):
        try:
            raw=json.loads(path.read_text())
            stages={}
            for row in raw.get('trials',[]):
                stage=row.get('stage','unknown');app=row.get('expected',{}).get('app','unknown')
                if app not in ('cmux','ghostty','terminal'):app='unknown'
                key=(stage,app)
                tally=stages.setdefault(key,dict(stage=stage,app=app,trials=0,choose=0,execute=0,complete=0))
                tally['trials']+=1
                for field in ('choose','execute','complete'):tally[field]+=row.get(field) is True
            runs.append({'id':path.parent.name,'model':raw.get('model','unknown'),'proposer_model':raw.get('proposer_model'),
                         'suite':raw.get('suite','basic'),'status':raw.get('status','unknown'),'seconds':raw.get('elapsed'),
                         'promoted':raw.get('promoted') is True,'proposal_tested':bool(raw.get('proposal')),
                         'stages':list(stages.values())})
        except (OSError,ValueError,TypeError,AttributeError):continue
    acceptance=None
    try:
        row=json.loads((root/'navcom-acceptance-latest.json').read_text())
        acceptance={key:row.get(key) for key in ('independent_choose','execute','complete','total_seconds')}
        acceptance['model']=row.get('selection',{}).get('model','unknown')
        acceptance['view_contract']=row.get('postconditions',{}).get('view_contract') if isinstance(row.get('postconditions'),dict) else None
    except (OSError,ValueError,TypeError,AttributeError):pass
    current=None
    try:
        row=json.loads((root/'current-acceptance-latest.json').read_text())
        current={key:row.get(key) for key in ('verified','seconds','model','app')}
    except (OSError,ValueError,TypeError,AttributeError):pass
    outlook=None
    try:
        row=json.loads((root.parent/'outlook-learning/summary.json').read_text())
        outlook={k:row.get(k) for k in ('model','recipe_seconds','recipe_passes','recipe_trials','instruction_promoted','attribution')}
        outlook['trials']=[{k:t.get(k) for k in ('trial','seconds','decisions','actions','memory_retrieved','exit_code')} for t in row.get('trials',[])]
    except (OSError,ValueError,TypeError,AttributeError):pass
    return {'login_discovery_runs':login_discovery_results(root.parent/'login-capability'),'default_support':default_support(root.parent),'cli_login_runs':cli_login_results(root.parent/'login-capability'),'login_campaigns':login_campaigns(root.parent/'login-capability'),'login_learning':login_learning_result(root.parent/'login-capability'),'console_runs':console_results(root.parent/'foundation-current'),'install_runs':install_results(root.parent/'foundation-current'),'gmail_runs':gmail_results(root.parent/'foundation-current'),'everyday_runs':everyday_results(root.parent/'foundation-current'),'login_runs':login_results(root.parent/'login-capability'),'runs':runs,'navcom_acceptance':acceptance,'current_acceptance':current,'outlook_learning':outlook,'scope':'Task-specific learning evidence; separate from nine-area Foundation scores. Running-process checks do not establish interactive UI readiness.'}
