"""Read-only foundation evidence, conservative legacy adapters and one shared grader."""
import hashlib,json,math,re,statistics
from datetime import datetime,timezone
from pathlib import Path
from skycom.foundation_catalog import EDITION,ASPECTS,REPEATS,TASK_AREA,catalog,LEGACY
ROOT=Path(__file__).resolve().parents[2]/'evidence'
STATES={'passed','failed','blocked','untested','interrupted','invalid'}

def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True).encode()).hexdigest()[:20]
def number(x):return type(x) in (int,float) and math.isfinite(x) and x>=0
def safe_id(x):return isinstance(x,str) and bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,150}',x)) and not x.startswith('hf_')
def read(path):
 if path.stat().st_size>64*1024*1024:raise ValueError('Evidence too large')
 return json.loads(path.read_text())
def now():return datetime.now(timezone.utc).isoformat()

def normalized(row):
 """Strict public record projection; arbitrary text/private fields never pass through."""
 required=('task','aspect','variant','trial','status','configuration','cohort','evidence')
 if any(k not in row for k in required):raise ValueError('Incomplete attempt')
 if row['task'] not in TASK_AREA or row['aspect'] not in ASPECTS or row['variant'] not in ('standard','challenge'):raise ValueError('Unknown contract')
 if type(row['trial']) is not int or not 1<=row['trial']<=REPEATS:raise ValueError('Invalid repetition')
 if row['status'] not in STATES:raise ValueError('Invalid outcome')
 if any(not safe_id(row[k]) for k in ('configuration','cohort','evidence')):raise ValueError('Invalid identity')
 if row['status']=='passed' and row.get('independently_verified') is not True:raise ValueError('Pass lacks verification')
 result={k:row[k] for k in required}
 result.update(independently_verified=row.get('independently_verified') is True,
  seconds=row.get('seconds') if number(row.get('seconds')) else None,
  startup_seconds=row.get('startup_seconds') if number(row.get('startup_seconds')) else None,
  interventions=row.get('interventions') if type(row.get('interventions')) is int and row['interventions']>=0 else None,
  historical=row.get('historical') is True)
 return result

def discover(root=ROOT, runs_root=None):
 """Discover closed legacy benchmarks and explicit foundation envelopes, not arbitrary receipts."""
 root=Path(root);configs={};attempts=[];sources={};warnings=[]
 paths=sorted(set(root.glob('*/report.json')) | set(root.glob('*/foundation.json')) | (set(Path(runs_root).glob('*/report.json')) if runs_root else set()))
 inventory={}
 for path in paths:
  try:
   raw=read(path)
   if path.name=='foundation.json':
    if raw.get('edition')!=EDITION or raw.get('closed') is not True:continue
    conf=raw['configuration'];model=conf['model'];cid=conf['id']
    if not safe_id(model) or not safe_id(cid):raise ValueError('Invalid configuration')
    cohort=raw['cohort'];rows=[normalized(dict(r,configuration=cid,cohort=cohort)) for r in raw['attempts']]
    cfg={'id':cid,'model':model,'role':conf.get('role') if conf.get('role') in ('router','executor','whole-request','mixed','direct') else 'unknown','source':conf.get('source') if safe_id(conf.get('source')) else 'unknown','recorded_at':raw.get('recorded_at') if isinstance(raw.get('recorded_at'),str) and re.fullmatch(r'[0-9T:.+Z-]+',raw['recorded_at']) else None,'cohort':cohort,'historical':False,'startup_seconds':None}
   else:
    manifest_path=path.with_name('manifest.json')
    if not manifest_path.exists() or not isinstance(raw.get('attempts'),list):continue
    manifest=read(manifest_path)
    schedule=manifest.get('schedule',[])
    for r in raw['attempts']:
     model=r.get('model')
     if safe_id(model):inventory[model]={'id':digest({'unscored':model}),'model':model,'role':'direct' if model=='direct' else 'executor','source':'unestablished','recorded_at':None,'cohort':'no-compatible-closed-cohort','historical':True,'startup_seconds':None}
    # A partial run cannot replace a closed cohort.
    allrows=raw['attempts']
    if not schedule or len(allrows)!=len(schedule) or any(r.get('status') in ('running','pending','not_run','queued') for r in allrows):continue
    for model in sorted({r.get('model','') for r in allrows}):
     if not safe_id(model):continue
     selected=[r for r in allrows if r.get('model')==model]
     identity={'model':model,'source':manifest.get('source',{}),'runtime':next((r.get('runtime',{}).get('runtime_sha256') for r in selected if r.get('runtime')),None)}
     cid=digest(identity);cohort=digest({'run':raw.get('run'), 'manifest':raw.get('manifest_hash')})
     cfg={'id':cid,'model':model,'role':'direct' if model=='direct' else 'executor','source':digest(manifest.get('source',{})),'recorded_at':manifest.get('created') if isinstance(manifest.get('created'),str) and re.fullmatch(r'[0-9T:.+Z-]+',manifest['created']) else None,'cohort':cohort,'historical':True,'startup_seconds':next((r.get('runtime',{}).get('load_seconds') for r in selected if number(r.get('runtime',{}).get('load_seconds'))),None)}
     rows=[]
     for r in selected:
      if r.get('case') not in LEGACY:continue
      task,checks=LEGACY[r['case']];status=r.get('status');proved=status=='passed' and all(r.get(k) is True for k in checks)
      state='passed' if proved else 'invalid' if status=='passed' else 'blocked' if status in ('blocked','already_unlocked','memory_blocked','unsupported','unlock_input_required','external_device_required') else 'failed' if status in ('failed','error','wrong_selection','account_mismatch','harness_error') else 'interrupted' if status=='interrupted' else 'invalid'
      try:rows.append(normalized({'task':task,'aspect':'execute','variant':'standard','trial':r['trial'],'status':state,'configuration':cid,'cohort':cohort,'evidence':digest({'run':raw.get('run'),'key':r.get('key')}),'independently_verified':proved,'seconds':r.get('total_seconds'),'historical':True}))
      except (ValueError,KeyError):continue
     if rows:
      configs[(cid,cohort)]=cfg;attempts.extend(rows)
      sources[cohort]={'id':cohort,'label':path.parent.name if safe_id(path.parent.name) else 'benchmark','kind':'historical authored execution','proof':'Original private receipts retained locally; mapped execution only','recorded_at':cfg['recorded_at'],'model':model,'configuration':cid}
    continue
   configs[(cid,cohort)]=cfg;attempts.extend(rows);sources[cohort]={'id':cohort,'label':'Foundation cohort','kind':'foundation','proof':'Explicit versioned contracts and independent checks'}
  except (OSError,ValueError,KeyError,TypeError,AttributeError):warnings.append(digest(str(path)))
 # Same configuration can have multiple cohorts: newest closed one wins, never best score.
 chosen={}
 for cfg in configs.values():
  previous=chosen.get(cfg['id'])
  if previous is None or (cfg['recorded_at'] or '',cfg['cohort'])>(previous['recorded_at'] or '',previous['cohort']):chosen[cfg['id']]=cfg
 known={c['model'] for c in chosen.values()}
 return list(chosen.values())+[c for m,c in inventory.items() if m not in known],attempts,sources,warnings

def grade(config,attempts,areas,weights):
 rows=[r for r in attempts if r['configuration']==config['id'] and r['cohort']==config['cohort']]
 slots={};duplicates=set()
 for r in rows:
  key=(r['task'],r['aspect'],r['variant'],r['trial'])
  if key in slots and slots[key]!=r:duplicates.add(key)
  else:slots[key]=r
 result=[];alltasks=[]
 for area in catalog():
  cells={};tasks=[]
  for task in area['tasks']:
   scores={}
   for aspect in ASPECTS:
    outcomes=[]
    for variant in ('standard','challenge'):
     for trial in range(1,REPEATS+1):
      key=(task['id'],aspect,variant,trial);r=slots.get(key)
      outcomes.append(dict(r) if r and key not in duplicates else {'status':'invalid' if key in duplicates else 'untested','seconds':None,'variant':variant,'trial':trial})
    passed=sum(r['status']=='passed' for r in outcomes);tested=sum(r['status'] in ('passed','failed') for r in outcomes)
    scores[aspect]={'score':100*passed/len(outcomes),'passed':passed,'expected':len(outcomes),'tested':tested,'blocked':sum(r['status']=='blocked' for r in outcomes),'invalid':sum(r['status']=='invalid' for r in outcomes),'interrupted':sum(r['status']=='interrupted' for r in outcomes),'untested':sum(r['status']=='untested' for r in outcomes),'median_seconds':statistics.median([r['seconds'] for r in outcomes if r['status']=='passed' and number(r.get('seconds'))]) if any(r['status']=='passed' and number(r.get('seconds')) for r in outcomes) else None,'attempts':outcomes}
   tasks.append(dict(task,aspects=scores))
  for aspect in ASPECTS:
   vals=[t['aspects'][aspect] for t in tasks]
   cells[aspect]={'score':statistics.mean(x['score'] for x in vals),'passed':sum(x['passed'] for x in vals),'expected':sum(x['expected'] for x in vals),'tested':sum(x['tested'] for x in vals),'blocked':sum(x['blocked'] for x in vals),'untested':sum(x['untested'] for x in vals),'invalid':sum(x['invalid'] for x in vals),'interrupted':sum(x['interrupted'] for x in vals)}
  score=sum(cells[a]['score']*weights[a] for a in ASPECTS)/sum(weights.values())
  expected=sum(cells[a]['expected'] for a in ASPECTS if weights[a]);tested=sum(cells[a]['tested'] for a in ASPECTS if weights[a])
  result.append({'id':area['id'],'name':area['name'],'score':score,'coverage':100*tested/expected,'cells':cells,'tasks':tasks})
 selected=[r for r in result if r['id'] in areas]
 return dict(config,score=statistics.mean(r['score'] for r in selected),coverage=statistics.mean(r['coverage'] for r in selected),areas=result)

def filters(areas=None,aspect='all',weights=None):
 allowed=list(dict.fromkeys([a['id'] for a in catalog()] if areas is None else areas))
 if not allowed or not set(allowed).issubset({a['id'] for a in catalog()}):raise ValueError('Unknown area')
 if aspect not in ('all',*ASPECTS):raise ValueError('Unknown aspect')
 weights=[1,1,1] if weights is None else weights
 if len(weights)!=3:raise ValueError('Exactly three weights required')
 w=dict(zip(ASPECTS,weights))
 if len(w)!=3 or any(not number(v) for v in w.values()) or not sum(w.values()):raise ValueError('Invalid weights')
 if aspect!='all':w={a:int(a==aspect) for a in ASPECTS}
 return allowed,w

def learning(root=ROOT):
 """Known repair lineage; a coding-agent repair never becomes autonomous learning."""
 events=[]
 for version in (1,2,3):
  for model in ('winnow','gemma'):
   p=Path(root)/f'login-policy-comparison-v{version}'/model/'report.json'
   try:
    r=read(p);cases=read(p.with_name('cases.json'));trials=r['trials']
    if len(trials)!=42 or r.get('source_unchanged') is not True or not safe_id(r.get('model')):continue
    events.append({'id':f'login-policy-{version}-{model}','model':r['model'],'area':'login','aspect':'choose','sequence':version,'origin':'coding-agent-assisted','change':'baseline' if version==1 else 'procedure and prompt repair','comparison':digest(cases),'passed':sum(t.get('passed') is True for t in trials),'total':len(trials),'median_seconds':statistics.median(t['seconds'] for t in trials if number(t.get('seconds'))),'automatic_learning':False,'label':f'Login policy challenge v{version}'})
   except (OSError,ValueError,KeyError,TypeError):continue
 return events

def snapshot(root=ROOT,areas=None,aspect='all',weights=None,history=False,runs_root=None,maintenance_root=None):
 areas,w=filters(areas,aspect,weights);configs,attempts,sources,warnings=discover(root,runs_root)
 allconfigs=list(configs)
 if not history:
  latest={}
  for c in configs:
   if c['model'] not in latest or (c['recorded_at'] or '',c['id'])>(latest[c['model']]['recorded_at'] or '',latest[c['model']]['id']):latest[c['model']]=c
  configs=list(latest.values())
 scored=[grade(c,attempts,areas,w) for c in configs];scored.sort(key=lambda r:(-r['score'],-r['coverage'],r['model']))
 baselines=[c for c in scored if c['role']=='direct'];scored=[c for c in scored if c['role']!='direct']
 for r in scored:
  r['ranking_status']='unmeasured' if r['coverage']==0 else 'historical' if r['historical'] else 'partial' if r['coverage']<100 else 'qualified'
  r['rank']=None
 qualified=[r for r in scored if r['ranking_status']=='qualified']
 for r in qualified:r['rank']=1+sum(x['score']>r['score'] for x in qualified)
 empty=grade({'id':'unmeasured','cohort':'none','model':'No compatible evidence','historical':True,'role':'unknown','source':'none','recorded_at':None,'startup_seconds':None},[],areas,w)
 from skycom.preferences import default_profile, default_model_status
 from skycom.foundation_progress import snapshot as current_progress
 from skycom.terminal_report import default_support
 return {'default_support':default_support(Path.home()/'.local/state/skycom'),'current_progress':current_progress(),'default_model':default_model_status(),'default_profile':default_profile(),'live_improvement':live_improvement_results(),'improvement_episodes':improvement_results(),'calculator_trials':calculator_results(),'benchmark_durations':benchmark_durations(runs_root),'recent_trials':recent_trials(runs_root),'edition':EDITION,'updated_at':now(),'catalog':catalog(),'aspects':list(ASPECTS),'filters':{'areas':areas,'aspect':aspect,'weights':w,'history':history},'configurations':scored,'baselines':baselines,'empty':empty,'maintenance':maintenance(maintenance_root),'proofs':proofs(root),'trajectories':trajectories(attempts,sources,allconfigs),'sources':list(sources.values()),'learning':learning(root),'unreadable_sources':len(warnings),'scoring':'Equal tasks, equal standard/challenge tiers, equal selected areas; displayed aspect weights. Missing work earns no proven points. Historical execution never becomes selection or whole-request evidence.','limits':['Historical mapped receipts are not current-source release admission.','Direct execution is not model intelligence.','Learning changes below were made by a coding agent; autonomous repair is not established.']}

PROCEDURE_AREAS={
 'keychain-disposable-roundtrip-v1':'mac-auth',
 'macos-appearance-light-v1':'settings','macos-appearance-dark-v1':'settings',
 'chrome-profile-select-v1':'profiles','chrome-console-capture-v1':'devtools',
 'ente-auth-install-check-v1':'install','huggingface-login-handoff-v1':'login',
}
def maintenance(root=None):
 """Project every maintenance cycle, not merely the latest green status.

 These receipts have no model attribution. They are automation observations,
 never inferred model learning or password-prompt benchmark credit.
 """
 folder=Path(root) if root is not None else Path.home()/'.local/state/skycom/procedures/maintenance'
 events=[]
 for path in sorted(folder.glob('*.json')):
  try:
   row=read(path);stamp=row.get('started_at_ns')
   if type(stamp) is not int or stamp<0:continue
   for attempt in row.get('procedures',[]):
    area=PROCEDURE_AREAS.get(attempt.get('procedure'))
    if not area:continue
    status=attempt.get('status')
    if status not in ('retained','admitted','repair_required','checking'):status='unknown'
    events.append({'id':digest({'cycle':row.get('id'),'procedure':attempt.get('procedure')}),'area':area,'model':None,'recorded_at':datetime.fromtimestamp(stamp/1e9,timezone.utc).isoformat(),'status':status,'origin':'automatic-maintenance','kind':'revalidation','seconds':row.get('seconds') if number(row.get('seconds')) else None,'qualification_linked':safe_id(attempt.get('qualification_id')),'repair_linked':isinstance(attempt.get('repair'),dict),'automatic_learning':False})
  except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):continue
 return sorted(events,key=lambda e:(e['recorded_at'],e['id']))

def proofs(root=ROOT):
 """Scoped singleton proofs remain visible without pretending to be model cohorts."""
 contracts=[('gmail-draft-procedure-v1.json','gmail','Persist and reopen an unsent draft',('account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored')),
 ('native-auth-procedure-v1.json','mac-auth','Fresh native authentication context',('fresh_context','machine_password_entered','os_authentication_verified','restored','unlock_prompt_verified')),
 ('integrated-mfa-procedure-v2.json','mfa','Owned authenticator enrollment and fresh MFA login',('disposable_entry_trashed','enrollment_code_replay_rejected','enrollment_verified','fresh_mfa_login_verified','fresh_session_requires_mfa','real_app_entry_created','restored','website_generated_key'))]
 result=[]
 for filename,area,label,checks in contracts:
  try:
   raw=read(Path(root)/filename)
   result.append({'id':digest(filename),'area':area,'label':label,'verified':raw.get('verified') is True and all(raw.get('checks',{}).get(k) is True for k in checks),'seconds':raw.get('seconds') if number(raw.get('seconds')) else None,'scope':'Historical direct procedure; no model attribution or Foundation score credit'})
  except (OSError,ValueError,AttributeError,TypeError):continue
 return result


def trajectories(attempts,sources,configs):
 """Observed outcome history. Changed source/cohort does not establish causality."""
 models={c['id']:c['model'] for c in configs}
 groups={}
 for r in attempts:
  key=(r['configuration'],r['cohort'],TASK_AREA[r['task']],r['aspect'])
  groups.setdefault(key,{})[(r['task'],r['variant'],r['trial'])]=r
 events=[]
 for (configuration,cohort,area,aspect),slots in groups.items():
  if configuration not in models:continue
  rows=list(slots.values());source=sources.get(cohort,{})
  events.append({'configuration':configuration,'model':models[configuration],'cohort':cohort,'area':area,'aspect':aspect,'recorded_at':source.get('recorded_at'),'passed':sum(r['status']=='passed' for r in rows),'observed':len(rows),'failed':sum(r['status']=='failed' for r in rows),'blocked':sum(r['status']=='blocked' for r in rows),'invalid':sum(r['status']=='invalid' for r in rows),'kind':'observation-only','origin':'historical-benchmark','automatic_learning':False})
 return sorted(events,key=lambda e:(e['recorded_at'] or '',e['cohort'],e['model'],e['area']))

RECENT_CASE_AREAS={**{key:TASK_AREA[value[0]] for key,value in LEGACY.items()},'saved-autofill':'login','chrome-profiles-cold':'profiles'}
def recent_trials(runs_root):
 """Live trial observations, including interrupted cohorts; never admission credit."""
 if runs_root is None:return []
 groups={}
 for folder in sorted(Path(runs_root).glob('foundation-*-20261012-*')):
  for path in folder.glob('attempts/*/result.json'):
   try:
    row=read(path);model=row.get('model');case=row.get('case');status=row.get('status')
    if not safe_id(model) or case not in RECENT_CASE_AREAS:continue
    if status=='passed':state='passed' if row.get('verified') is True else 'invalid'
    elif status in ('wrong_selection','harness_error','failed','error','account_mismatch'):state='failed'
    elif status in ('blocked','unlock_input_required','external_device_required','memory_blocked'):state='blocked'
    elif status=='interrupted':state='interrupted'
    else:state='unfinished'
    groups.setdefault(model,[]).append({'case':case,'area':RECENT_CASE_AREAS[case],'status':state,'seconds':row.get('total_seconds') if number(row.get('total_seconds')) else None})
   except (OSError,ValueError,TypeError,KeyError):continue
 result=[]
 for model,rows in sorted(groups.items()):
  def summary(items):
   passed=sum(r['status']=='passed' for r in items);failed=sum(r['status'] in ('failed','invalid') for r in items)
   return {'passed':passed,'failed':failed,'tested':passed+failed,'blocked':sum(r['status']=='blocked' for r in items),'interrupted':sum(r['status']=='interrupted' for r in items),'unfinished':sum(r['status']=='unfinished' for r in items),'score':100*passed/(passed+failed) if passed+failed else 0,'coverage':100 if passed+failed else 0}
  areas=[dict(id=a['id'],name=a['name'],**summary([r for r in rows if r['area']==a['id']])) for a in catalog()]
  cases=[]
  for case in sorted({r['case'] for r in rows}):
   items=[r for r in rows if r['case']==case];times=[r['seconds'] for r in items if r['status']=='passed' and r['seconds'] is not None]
   cases.append(dict(case=case,median_seconds=statistics.median(times) if times else None,**summary(items)))
  result.append(dict(model=model,areas=areas,cases=cases,**summary(rows)))
 return result


def benchmark_durations(runs_root):
 if runs_root is None:return []
 from skycom.bench_selection import duration_summary
 result=[]
 for folder in sorted(Path(runs_root).glob('foundation-*')):
  try:
   manifest=read(folder/'manifest.json');rows=[]
   for item in manifest['schedule']:
    path=folder/'attempts'/item['key']/'result.json'
    rows.append(read(path) if path.exists() else dict(item,status='not_run'))
   for row in duration_summary(folder,manifest,rows):
    if safe_id(row['model']) and safe_id(folder.name):result.append(dict(row,run=folder.name))
  except (OSError,ValueError,KeyError,TypeError):continue
 return result


def calculator_results():
 """Supplemental end-to-end gate; never inflate the nine-area radar with it."""
 rows=[]
 base=Path.home()/'.local/state/skycom/bench/calculator'
 for path in sorted(base.glob('*/*/summary.json')):
  try:
   report=read(path)
   for t in report.get('trials',[]):
    if t.get('version') not in ('calculator-native-v2','calculator-native-v3','calculator-native-v4','calculator-native-v5','calculator-native-v6'):continue
    item={k:t.get(k) for k in ('id','version','model','profile','expression','choose','execute','complete','passed','seconds','decision_seconds','memory_used','learning_after','recorded_at','initial_display','proof')}
    item['events']=[{k:e[k] for k in ('event','step','response','command','seconds','exit_code','output','display','foreground','passed','actual','expected','source') if k in e} for e in t.get('events',[]) if isinstance(e,dict)]
    rows.append(item)
  except (OSError,ValueError,TypeError):continue
 return rows[-80:]


def improvement_results():
 rows=[]
 base=Path.home()/'.local/state/skycom/improvement/episodes'
 for path in sorted(base.glob('*/report.json'))[-30:]:
  try:
   report=read(path)
   row={k:report.get(k) for k in ('id','model','status','promoted','hypothesis','development','holdout','reason','started_at','finished_at','holdout_scope')}
   row['progress']={}
   for name in ('development-baseline','development-pairs','holdout-pairs','live-pairs'):
    try:row['progress'][name]=len(read(path.with_name(name+'.json')))
    except (OSError,ValueError):row['progress'][name]=0
   rows.append(row)
  except (OSError,ValueError,TypeError):continue
 return rows


def live_improvement_results():
 rows=[]
 base=Path.home()/'.local/state/skycom/improvement/live'
 for path in sorted(base.glob('*/report.json'))[-10:]:
  try:
   report=read(path)
   trials=[{k:t.get(k) for k in ('cell','profile','case','status','choose','execute','complete','seconds','task_seconds','reason')} for t in report.get('trials',[])]
   from skycom.agent_metrics import summarize
   for projected, original in zip(trials, report.get('trials',[])): projected['metrics']=summarize(original)
   revisions=[{k:r.get(k) for k in ('profile','status','reason')} for r in report.get('revisions',[])]
   rows.append({'id':report['id'],'status':report['status'],'started':report['started'],'desktop_cutoff':report['desktop_cutoff'],'trials':trials,'revisions':revisions,'scope':report['scope']})
  except (OSError,ValueError,KeyError,TypeError):continue
 return rows
