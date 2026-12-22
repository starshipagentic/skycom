"""Ten real proposal calls; research only, no dispatch or promotion."""
import inspect,json,time
from pathlib import Path
from datetime import datetime
from skycom import cli,self_improve as loop
from skycom.calculator_contract import Contract
from skycom.tool_catalog import help_for

cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles/winnow.toml')
assert cli.model_route(cfg)=='local'
root=Path('evidence')/('innovation-probe-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
root.mkdir(parents=True)
receipt=loop.ROOT/'episodes/20261012-151946-a1727a'
context={
 'purpose':'Reliable everyday Mac control. First bounded learning adapter is Calculator. Explore improvements, not claims of success.',
 'architecture':'Model chooses commands; Python restricts allowed actions, executes tools, observes Calculator AX display and independently verifies arithmetic. A proposed instruction patch is appended to the existing system instructions. No weight training.',
 'existing_instructions':Contract('123','+','456').instructions(cfg),
 'tool_help':help_for('ax'),
 'controller_action_contract':inspect.getsource(Contract.allowed),
 'completion_contract':inspect.getsource(Contract.finished),
 'development_cases':loop.cases(418),
 'baseline_results':json.loads((receipt/'development-baseline.json').read_text()),
 'previous_failure_feedback':loop.prior_feedback(cfg),
 'live_evidence':'Latest real task 123+456 passed Choose Execute Complete in 13.86 seconds. Subsequent fixture setup failed: Target app did not obtain focus. User reports possible concurrent desktop use; cause not proven.',
 'known_limits':'Decision cases are six authored templates, two numeric instances each. Baseline is 12/12 so this set cannot show accuracy improvement. Holdout reuses templates. No novel workflow or cross-app learning established. Strict exact-command grading can reject valid alternative actions.'
}
lenses=[
 'Diagnose why previous proposals regressed. Suggest a genuinely different state-aware instruction.',
 'Find a flaw in the learning experiment itself that prevents discovery; propose a stronger experiment.',
 'Improve recovery when another app steals focus. Distinguish a prompt repair from a required tool change.',
 'Reduce unnecessary actions and latency while preserving independent verification. Specify a fair speed test.',
 'Design a strategy that differentiates uncleared, cleared, typed, evaluated and verified states. Avoid resetting valid progress.',
 'Challenge the exact-command evaluator: identify legitimate alternatives and how to grade effects independently.',
 'Propose novel hard development scenarios from observed failures, without inventing new successes.',
 'Find a reusable principle extending to another ordinary app. Specify what transfers and what must be revalidated.',
 'Suggest a better mechanism for learning from rejected candidates instead of repeating clear-first advice.',
 'Act as a skeptical experimentalist: find the strongest reason this loop could fool us and propose a falsifiable remedy.'
]
schema={'type':'object','properties':{k:{'type':'string'} for k in ['hypothesis','evidence','proposal','change_kind','test','risk']},'required':['hypothesis','evidence','proposal','change_kind','test','risk'],'additionalProperties':False}
config=dict(cfg,response_tokens=750,response_schema=schema)
rows=[]
print('Evidence: '+str(root),flush=True)
loop.write(root/'context.json',context)
for i,lens in enumerate(lenses,1):
 messages=[{'role':'system','content':'You are proposing a research candidate for SkyCom. Use the supplied actual architecture and failure evidence. Think beyond superficial rewording. Do not invent measurements or claim success. Distinguish prompt-only, executor change, and evaluator change. Proposals requiring code changes are teacher-review ideas, not eligible for the current automatic prompt promotion. Never weaken outcome verification or permissions. Return JSON hypothesis, evidence, proposal, change_kind, test, risk.'},{'role':'user','content':json.dumps({'investigation':lens,'context':context})}]
 loop.write(root/f'{i:02}-request.json',{'model':cfg['compute_model'],'endpoint':cfg['compute_endpoint'],'temperature':0,'response_tokens':750,'schema':schema,'messages':messages})
 start=time.monotonic()
 try:
  raw=cli._chat(config,messages)
  row={'call':i,'lens':lens,'seconds':time.monotonic()-start,'raw':raw,'response':json.loads(raw),'error':None}
 except Exception as exc:
  row={'call':i,'lens':lens,'seconds':time.monotonic()-start,'error':str(exc)}
 rows.append(row);loop.write(root/f'{i:02}-response.json',row);loop.write(root/'summary.json',rows)
 print(json.dumps(row),flush=True)
