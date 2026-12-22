"""Public numeric projection; never exposes trial prose, file paths or credentials."""
import json
from pathlib import Path
from skycom.labs import ROOT, summary
from skycom.labs_compare import compare


def operations(campaign, row):
    evidence=Path(row.get('evidence','')).resolve()
    if not evidence.is_relative_to(campaign.resolve()):return []
    out=[]
    for journal in (evidence/'state/tasks').glob('*/events.jsonl'):
        try:
            events=[json.loads(line) for line in journal.read_text().splitlines()]
            for event in events:
                if event.get('kind')!='proposal':continue
                proposal=event.get('proposal',{})
                op=proposal.get('op')
                if op in ('read','find','fill','private_fill','click','native_click','navigate','finish'):
                    out.append({'step':len(out)+1,'operation':op})
        except (OSError,ValueError,TypeError):continue
    return out


def snapshot(root=None):
    root=Path(root) if root else ROOT.parent/'skycom-labs/runs'
    campaigns=[]
    for path in sorted(root.glob('*/report.json'),reverse=True):
        try:
            data=json.loads(path.read_text())
            frozen_path=path.parent/'frozen.json'
            frozen=json.loads(frozen_path.read_text()) if frozen_path.exists() else {}
            strategy=frozen.get('lab1-learning')
            settings={k:v for k,v in strategy.get('runtime',{}).items() if k in ('enable_thinking','response_tokens') and v in ('off','runtime',512,1024,2048)} if isinstance(strategy,dict) else {}
            learning=[]
            for row in data.get('development',[]):
                if 'instruction_changed' in row:
                    learning.append({k:row.get(k) for k in ('model','arm','instruction_changed','status')})
            campaigns.append({'id':path.parent.name,'status':data['status'],'scope':data['scope'],
                'approach':data.get('approach','LABS/3 feedback-learning' if 'learning_rounds' in data else 'Architecture pilot'),
                'learning':learning,
                'retained_runtime':settings,
                'learning_rounds':[{k:r.get(k) for k in ('round','status','retained','instruction_changed','outcomes','surface','proposer_model')} for r in data.get('learning_rounds',[])],
                'command_seconds':data.get('command_seconds_including_runtime_setup_and_cleanup'),
                'qualification':{k:data.get('qualification',{}).get(k) for k in ('confirmed_on_known_templates','production_enabled','by_variant')},
                'development_summary':summary({'trials':[r for r in data.get('development',[]) if 'result' in r or 'variant' in r]}),
                'development_executions':sum(r.get('status')=='finished' for r in data.get('development',[]) if 'variant' in r),
                'excluded_trials':sum(bool(r.get('comparison_excluded')) for r in data.get('trials',[])), 'summary':summary(data),'paired':compare(data),'promotion_eligible':False,
                'remaining_gates':data.get('remaining_gates',[]),
                'blocked_arms':[{'model':x['model'],'arm':x['arm']} for x in data.get('blockers',[])],
                'trials':[{'model':r['model'],'arm':r['arm'],'variant':r['variant'],'repeat':r['repeat'],'status':'excluded-wrong-hardware' if r.get('comparison_excluded') else r['status'],
                    **{k:r.get('result',{}).get('metrics',{}).get(k) for k in ('choose','execute','complete','clean','recovered')},
                    'operations':operations(path.parent,r),'seconds':r.get('result',{}).get('seconds'),'decisions':r.get('result',{}).get('decision_calls')}
                    for r in data.get('trials',[])]})
        except (ValueError,KeyError,TypeError,OSError):continue
    return {'campaigns':campaigns}
