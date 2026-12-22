"""Bounded model-plan -> native action -> independent contract -> feedback loop.

App adapters/oracles are fixed. Only model-authored instruction patches can be
proposed. Holdout runs are independent; zero regressions required for promotion.
"""
import argparse,hashlib,json,time,random
from pathlib import Path
from skycom import cli
from skycom.terminal_intent import ROOT,plan,write,retain,PROMPT,SCHEMA
from skycom.terminal_engine import execute,applescript,quote
from skycom.desktop_lease import session
from skycom.terminal_scoring import equivalent_argv,normalized

def cases(directory):
 return [
  ('ghostty','new_window',['pwd'],'exit_zero',f'Open a new Ghostty window in {directory} and run pwd'),
  ('terminal','new_window',['ls','-la'],'exit_zero',f'In a new standard Mac Terminal window, cd to {directory} folder and run ls -la'),
  ('ghostty','new_tab',['printf','hello world\\n'],'exit_zero',f'In a new Ghostty tab in the same window, cd to {directory} and run printf "hello world\\n"'),
  ('terminal','new_tab',['pwd'],'exit_zero',f'Open a new tab in Apple Terminal, go to {directory}, then run pwd'),
  ('cmux','new_tab',['pwd'],'exit_zero',f'in a new cmux terminal tab, cd to my {directory} folder and pwd'),
  ('cmux','new_workspace',['ls'],'exit_zero',f'Create a new cmux workspace at {directory} and run ls'),
  ('cmux','new_tab',['codex'],'running',f'in a new cmux terminal tab, cd to my {directory} folder and run \'codex\' command'),
  ('ghostty','new_window',['printf','%s','hello\\n'],'exit_zero',f"Open a new Ghostty window at {directory} and run printf '%s' 'hello\\n'"),
  ('terminal','new_window',['bash','-lc',"printf 'alpha\\nbeta\\n' | wc -l"],'exit_zero',f"Open a new Apple Terminal window at {directory} and run the bash pipeline: printf 'alpha\\nbeta\\n' | wc -l"),
 ]

def expected(case,directory):
 return dict(zip(['app','scope','argv','completion'],case[:4]),directory=directory,workspace_title='',tab_title='',interaction='none',interaction_request='')

def selected_cases(directory,apps):
 return [case for case in cases(directory) if case[0] in apps]

def saved_instruction(model):
 path=ROOT/'prompt-patches'/(hashlib.sha256(str(model).encode()).hexdigest()[:16]+'.json')
 return json.loads(path.read_text()).get('instruction','') if path.exists() else ''


def correct(p,case,directory):
 app,scope,argv,completion,_=case
 actual=list(p['argv'])
 if actual:actual[0]=Path(actual[0]).name
 return not p.get('workspace_title') and not p.get('tab_title') and p.get('interaction')=='none' and p['app']==app and p['scope']==scope and p['directory']==directory and equivalent_argv(actual,argv) and p['completion']==completion

def cleanup(result):
 from skycom.terminal_cleanup import cleanup as close_owned
 close_owned(result)


def prior_rejections(model,limit=3):
 """Only development feedback reaches the proposer; holdout rows stay private."""
 result=[]
 for path in sorted((ROOT/'episodes').glob('*/report.json'),reverse=True):
  try:report=json.loads(path.read_text())
  except (OSError,ValueError):continue
  if report.get('model')!=model or report.get('status')!='finished' or report.get('promoted') or not report.get('proposal'):continue
  failures=[{'task':r['task'],'plan':r.get('selection',{}).get('plan'),'expected':r.get('expected'),'reason':r.get('reason')} for r in report.get('trials',[]) if r.get('stage')=='candidate' and not r.get('complete')]
  for failure in failures:
   if failure.get('expected') is None:
    cwd=(failure.get('plan') or {}).get('directory')
    if cwd:
     matched=next((case for case in cases(cwd) if case[-1]==failure['task']),None)
     if matched:failure['expected']=expected(matched,cwd)
  result.append({'instruction':report['proposal'].get('instruction'),'development_errors':failures})
  if len(result)>=limit:break
 return result

def fixture_for(case,directory):
 if case[1]!='new_tab' or case[0] not in ('terminal','ghostty'):return None
 result=execute({'app':case[0],'scope':'new_window','directory':directory,'argv':['pwd'],'completion':'exit_zero'})
 if not result.get('complete'):raise RuntimeError('New-tab fixture failed: '+result.get('reason','unknown'))
 return result


@session
def main():
 parser=argparse.ArgumentParser();parser.add_argument('--confirmation-rounds',type=int,default=3);parser.add_argument('--profile',default='winnow');parser.add_argument('--proposer-profile');parser.add_argument('--proposer-endpoint');parser.add_argument('--endpoint');parser.add_argument('--model');parser.add_argument('--suite',choices=['basic','shell'],default='basic');parser.add_argument('--apps',nargs='+',choices=['cmux','ghostty','terminal'],default=['cmux','ghostty','terminal']);parser.add_argument('--model-timeout',type=float,default=35);parser.add_argument('--directory',default=str(Path.home()));args=parser.parse_args()
 if args.confirmation_rounds<3:parser.error('At least three confirmation rounds are required')
 cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(args.profile+'.toml'));cfg['model_timeout']=args.model_timeout
 if args.endpoint:cfg['compute_endpoint']=args.endpoint
 if args.model:cfg['compute_model']=args.model
 proposer_cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(args.proposer_profile+'.toml')) if args.proposer_profile else dict(cfg)
 if args.proposer_endpoint:proposer_cfg['compute_endpoint']=args.proposer_endpoint
 proposer_cfg['model_timeout']=args.model_timeout
 baseline_instruction=saved_instruction(cfg['compute_model'])
 directory=str(Path(args.directory).expanduser().resolve());root=ROOT/'episodes'/str(time.time_ns());root.mkdir(parents=True)
 report={'model':cfg['compute_model'],'controller_endpoint':cfg.get('compute_endpoint'),'profile':args.profile,'proposer_model':proposer_cfg['compute_model'],'proposer_endpoint':proposer_cfg.get('compute_endpoint'),'started':time.time(),'status':'running','trials':[],'promoted':False,'source_hashes':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path(__file__).resolve().parents[1]/'src/skycom/terminal_intent.py',Path(__file__).resolve().parents[1]/'src/skycom/terminal_engine.py',Path(__file__).resolve().parents[1]/'src/skycom/terminal_scoring.py']}};write(root/'report.json',report);print(root,flush=True)
 from skycom.terminal_challenges import shell_cases,output_matches
 dev=selected_cases(directory,args.apps);output_contracts={}
 if args.suite=='shell':dev,output_contracts=shell_cases(directory,args.apps)
 report.update(apps=args.apps,suite=args.suite,baseline_instruction=baseline_instruction)
 def trial(case,patch=None,stage='baseline'):
  started=time.monotonic()
  row={'task':case[-1],'expected':expected(case,directory),'stage':stage,'choose':False,'execute':False,'complete':False}
  fixture=None
  try:
   selection=plan(case[-1],cfg,allow_cache=False,patch=baseline_instruction if patch is None else patch,use_feedback=False);row['selection']=selection;row['literal_argv_match']=normalized(selection['plan']['argv'])==normalized(case[2]);row['choose']=correct(selection['plan'],case,directory)
   if row['choose']:
    fixture=fixture_for(case,directory)
    if fixture:row['fixture_receipt']=fixture['receipt']
    outcome=execute(selection['plan'],capture_output=case[-1] in output_contracts)
    if case[-1] in output_contracts:
     outcome['output_verified']=output_matches(outcome.get('process_evidence',{}),output_contracts[case[-1]])
     if outcome['complete'] and not outcome['output_verified']:outcome.update(complete=False,status='failed',reason='Actual terminal output differs from independent expected output')
     write(Path(outcome['receipt']),outcome)
    row.update(execute=outcome['execute'],complete=outcome['complete'],outcome=outcome,reason=outcome.get('reason'));retain(case[-1],selection,outcome)
   else:row['reason']='Plan differs from required app/scope/cwd/argv/completion';retain(case[-1],selection,row)
  except Exception as exc:
   row['reason']=str(exc)
   if hasattr(exc,'evidence'):row['selection']=exc.evidence
  finally:
   if row.get('outcome'):cleanup(row['outcome'])
   if fixture:cleanup(fixture)
  row['total_seconds']=time.monotonic()-started
  report['trials'].append(row);write(root/'report.json',report)
  print(json.dumps({k:row.get(k) for k in ('stage','task','choose','execute','complete','reason')}),flush=True);return row
 baseline=[trial(c) for c in dev]
 failures=[(c,r) for c,r in zip(dev,baseline) if not r['complete']]
 if failures:
  schema={'type':'object','properties':{'instruction':{'type':'string'},'hypothesis':{'type':'string'}},'required':['instruction','hypothesis'],'additionalProperties':False}
  messages=[{'role':'system','content':'Propose a concise reusable instruction correction for a terminal intent compiler. Use these observed development errors. Current compiler instruction: '+PROMPT+' Do not hardcode exact paths or task answers; do not change tools or verification. Output JSON instruction and hypothesis.'},{'role':'user','content':json.dumps({'output_schema':SCHEMA,'prior_rejected_development':prior_rejections(cfg['compute_model']),'current_failures':[{'task':c[-1],'expected':expected(c,directory),'observed':{'plan':r.get('selection',{}).get('plan'),'reason':r.get('reason')}} for c,r in failures]})}]
  messages[1]['content']=json.dumps(dict(json.loads(messages[1]['content']),current_instruction=baseline_instruction))
  try:
   raw=cli._chat(dict(proposer_cfg,response_schema=schema,response_tokens=900),messages);proposal=json.loads(raw)
   if not isinstance(proposal.get('instruction'),str) or not isinstance(proposal.get('hypothesis'),str):raise ValueError('Invalid proposal fields')
  except Exception as exc:
   report.update(status='failed',phase='proposal',error=str(exc),elapsed=time.time()-report['started']);write(root/'report.json',report);return
  report['proposal']={'request':messages,'raw':raw,**proposal};write(root/'report.json',report)
  candidate=[trial(c,proposal['instruction'],'candidate') for c in dev]
  holdouts=[('ghostty','new_window',['ls'],'exit_zero',f'Ghostty please: a new window, working directory {directory}, execute ls.'),('terminal','new_window',['pwd'],'exit_zero',f'Launch Apple Terminal in a fresh window at {directory}; show the working directory using pwd.')]
  if args.suite=='shell':
   holdouts,held_outputs=shell_cases(directory,args.apps,heldout=True);output_contracts.update(held_outputs)
  # Holdouts never go to the proposer. Both arms tested on the same unseen wording.
  holdouts=[c for c in holdouts if c[0] in args.apps]
  held_base=[trial(c,baseline_instruction,'holdout-baseline') for c in holdouts];held_candidate=[trial(c,proposal['instruction'],'holdout-candidate') for c in holdouts]
  from skycom.terminal_promotion import assess
  initial=assess([(baseline,candidate,held_base,held_candidate)],minimum_rounds=1)
  report['development_gate']=initial
  rounds=[]
  if initial['eligible']:
   # Fresh paired runs, randomized arm order. The initial discovery run cannot
   # count as confirmation; held-out examples never enter proposal feedback.
   seed=time.time_ns();rng=random.Random(seed);report['confirmation_seed']=seed
   for repeat in range(args.confirmation_rounds):
    arms=[('baseline',baseline_instruction),('candidate',proposal['instruction'])];rng.shuffle(arms)
    outcomes={}
    for arm,patch in arms:
     outcomes[arm]=[trial(c,patch,f'confirmation-{repeat+1}-{arm}') for c in dev]
     outcomes['held-'+arm]=[trial(c,patch,f'confirmation-{repeat+1}-holdout-{arm}') for c in holdouts]
    rounds.append((outcomes['baseline'],outcomes['candidate'],outcomes['held-baseline'],outcomes['held-candidate']))
  gate=assess(rounds,minimum_rounds=args.confirmation_rounds)
  report['promotion_gate']=gate
  if gate['eligible']:
   target=ROOT/'prompt-patches'/(hashlib.sha256(str(cfg['compute_model']).encode()).hexdigest()[:16]+'.json');write(target,{'instruction':proposal['instruction'],'episode':str(root)});report['promoted']=True
 else:report['learning_outcome']='All development tasks completed. No correction proposed and no learning gain claimed.'
 report.update(status='finished',elapsed=time.time()-report['started']);write(root/'report.json',report);print('FINISHED '+str(root),flush=True)
if __name__=='__main__':main()
