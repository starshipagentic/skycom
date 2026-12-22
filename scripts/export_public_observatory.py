"""Build the public statistics from live local receipts, never /tmp API captures."""
import json, datetime, sys, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
def pick(d,keys): return {k:d[k] for k in keys.split() if k in d}
def build():
 from skycom.foundation import snapshot
 from skycom.observatory import RUNS, evidence
 from skycom.labs_report import snapshot as labs_snapshot
 from skycom.terminal_report import snapshot as terminal_snapshot
 f=snapshot(runs_root=RUNS)
 out={'updated':datetime.datetime.now(datetime.timezone.utc).isoformat(),'support':f['default_support'],'campaigns':[],'models':[],'areas':[],'calculator':[]}
 for p in sorted(Path('/Users/t/dev/skycom-labs/lab4-runs').glob('*/report.json')):
  try:d=json.loads(p.read_text())
  except (OSError,ValueError):raise RuntimeError('A report is still being written; retry publication')
  c=pick(d,'id stage status planned_attempts recorded_attempts pending_attempts production_enabled qualified promoted accumulation_proven total_seconds')
  c['learning']=[dict(pick(r,'round status author development_reliable'), target=r.get('task'), comparison=pick(r.get('development',{}),'pairs wins losses blocked_pairs retained')) for r in d.get('learning',[])]
  c['retention']={k:pick(v,'status changed complete previous_complete') for k,v in d.get('recipe_ledger',{}).items()}
  c['trials']=[]
  for i,t in enumerate(d.get('trials',[])):
   v=pick(t,'case phase arm actor choose execute complete clean outcome_verified route_correct seconds steps status session repeat strategy_hash')
   if 'actor' not in t:v['actor']=t.get('model')
   v['id']=str(i);v['operations']=[]
   ep=t.get('evidence','');tp=p.parent/ep/'trace.json'
   if ep and tp.is_file():
    try:
     tr=json.loads(tp.read_text());tr=tr if isinstance(tr,list) else tr.get('steps',tr.get('trace',[]))
     for s in tr:
      if isinstance(s,dict):
       op=pick(s,'step aligned executed seconds');action=s.get('action')
       if isinstance(action,str) and action in ['read','click','fill','type','select','finish','back','press','wait']:op['operation']=action
       if op:v['operations'].append(op)
    except (ValueError,TypeError):pass
   c['trials'].append(v)
  out['campaigns'].append(c)
 for m in f['configurations']:
  out['models'].append({'id':m['id'],'model':m['model'],'historical':m.get('historical',True),'areas':[{'id':a['id'],'name':a['name'],'cells':{k:pick(v,'passed tested blocked untested') for k,v in a['cells'].items()}} for a in m['areas']]})
 for a in f['current_progress']['areas']:
  out['areas'].append({'id':a['id'],'name':a['name'],'required':a['required_tasks'],'with_evidence':a['with_evidence'],'tasks':[{'name':t['name'],'status':t['status'],'evidence':[pick(e,'model seconds choose execute complete scope') for e in t.get('evidence',[])]} for t in a['tasks']]})
 for r in f['live_improvement']:
  out['calculator'].append({'id':r['id'],'trials':[dict(pick(t,'profile cell choose execute complete task_seconds'),metrics=pick(t.get('metrics',{}),'decision_steps clean_completion recovered_completion task_seconds total_seconds')) for t in r['trials']]})
 # Existing LABS/1-3 campaigns are already projected, then reduced again here.
 labs=labs_snapshot()
 out['earlier_labs']=[dict(pick(c,'id status scope approach'),summary={k:pick(v,'attempts complete clean choose execute seconds median_seconds recovered') for k,v in c.get('summary',{}).items()}) for c in labs.get('campaigns',[])]
 # Preserve the remaining established dashboard measurements without their private text.
 def metrics_only(value):
  if isinstance(value, list): return [metrics_only(v) for v in value if not isinstance(v,str)]
  if isinstance(value, dict):
   return {k:metrics_only(v) for k,v in value.items() if isinstance(v,(dict,list,bool,int,float)) or v is None or k in {'id','run','model','case','stage','status','suite','mode','variant','app'}}
  return value
 out['additional']={'terminal':metrics_only(terminal_snapshot()),'evidence':metrics_only(evidence())}
 # Preserve explicitly historical configurations when local discovery no longer retains them.
 seed=ROOT/'sites/skycom-observatory/dist/data/stats.json'
 if seed.exists():
  previous=json.loads(seed.read_text())
  known={m['id'] for m in out['models']}
  out['models'] += [m for m in previous.get('models',[]) if m['id'] not in known and m.get('historical')]
 canonical=dict(out);canonical.pop('updated',None)
 out['revision']=hashlib.sha256(json.dumps(canonical,sort_keys=True).encode()).hexdigest()
 return out
if __name__=='__main__':
 path=ROOT/'sites/skycom-observatory/dist/data/stats.json'
 out=build();temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(out,separators=(',',':'))+'\n');temporary.replace(path)
 print(f"Exported {len(out['campaigns'])} lab campaigns; revision {out['revision'][:12]}")
