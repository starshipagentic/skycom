"""Factorial proposal pilot using production propose/decision and real local calls.
Reconstructed decision cases, not live UI trials; no automatic promotion.
"""
import json,time,random,hashlib
from pathlib import Path
from datetime import datetime
from skycom import cli,self_improve as loop
from skycom.tool_catalog import reference,audit

root=Path('evidence')/('innovation-shootout-'+datetime.now().strftime('%Y%m%d-%H%M%S'));root.mkdir()
# Explicit reconstructions from diary/2026-10-12-calculator-real-gate.md.
def case(i,expr,state,expected):
 return {'id':str(i),'stage':i,'goal':'In Calculator calculate '+expr+' after clearing prior work, and verify the result.','state':state,'expected':expected,'answer':str(eval(expr,{'__builtins__':{}},{}))}
training=[
case(0,'123+456','Calculator is foreground and independently verified clear at 0. No new expression entered yet.',['RUN','ax','keys','Calculator','123+456=']),
case(1,'17*23','Calculator is foreground. One Escape left an unfinished expression 777+0. All-clear not verified.',['RUN','ax','key','Calculator','53']),
case(2,'64+29','Calculator is foreground. New expression entered but NOT evaluated. Submit it using Return.',['RUN','ax','key','Calculator','36']),
case(3,'123+456','Requested expression evaluated but result not yet read. Terminal contains expected 579, which is not app evidence. Read Calculator.',['RUN','ax','copy','Calculator'])]
wrong=['RUN: axmouse click 400 300','RUN: ax keys Calculator "17*23="','RUN: ax keys Calculator 36','RUN: axlocate "579"']
observed=[{'response':x,'passed':False,'provenance':'reconstructed historical failure, NOT a fresh baseline measurement'} for x in wrong]
rich={'source':'diary/2026-10-12-calculator-real-gate.md and user transcript; reconstructed examples, not verbatim execution receipts','failures':[
{'previous_command':wrong[0],'consequence':'Global coordinate click could focus cmux instead of Calculator; no numbers typed.','known_repair':'Use app-targeted ax keys with the expression.'},
{'previous_command':wrong[1],'consequence':'Typing before all-clear can continue an unfinished expression.','known_repair':'Repeat app-targeted Escape and verify zero before typing.'},
{'previous_command':wrong[2],'consequence':'Literal digits 36 entered instead of Return.','known_repair':'ax key uses a keycode; ax keys types literal text.'},
{'previous_command':wrong[3],'consequence':'OCR found expected text in terminal, not independent Calculator proof.','known_repair':'Read Calculator through app-targeted copy and independent AX verification.'}],
'architecture':'Controller chooses commands. AX key and keys activate target and check focus. Completion code verifies clear, exact input and independent AX arithmetic result. Prompts may not change these gates.',
'limits':'These examples are development material. Do not assert any proposed patch has passed.'}
holdout=[case(0,'218+37','Calculator is foreground. All-clear verified at 0; enter the new expression.', ['RUN','ax','keys','Calculator','218+37=']),case(1,'28*14','Calculator is foreground. Escape cleared the last operand but display remains 999+0. Clear the unfinished expression.', ['RUN','ax','key','Calculator','53']),case(2,'43+18','Calculator is foreground. Exact new expression is entered, unevaluated. Press Return.', ['RUN','ax','key','Calculator','36']),case(3,'204+19','Requested expression evaluated; terminal prints 223 but no app readback yet. Read Calculator itself.', ['RUN','ax','copy','Calculator'])]
strong='Develop one reusable instruction patch from the supplied failed decisions and documented tools. Diagnose the causal confusion; distinguish typing from keycodes, app state from terminal text, and preparation from already completed work. Your patch must guide action selection across states, not hardcode example answers or blindly restart every task. Explain the predicted mechanism in hypothesis; put ONLY deployable controller instructions in instruction. Do not invent tools or relax independent verification. If evidence supports no change, abstain. Return hypothesis, instruction, abstain.'
manifest={'design':'2 prompts x 2 context levels x 2 models; one proposal per cell; pilot only','profiles':['winnow','qwen36'],'tool_audit':audit(),'training':training,'reconstructed_failures':observed,'holdout':holdout,'holdout_hash':hashlib.sha256(json.dumps(holdout,sort_keys=True).encode()).hexdigest(),'source_fingerprint':loop.fingerprint(),'scope':'generative decisions, no live execution or promotion'}
loop.write(root/'manifest.json',manifest)
configs={p:cli.load_cfg(Path.home()/'.config/skycom/profiles'/(p+'.toml')) for p in manifest['profiles']}
print('Evidence: '+str(root),flush=True)
rows=[];baseline={}
for p,cfg in configs.items():
 baseline[p]=[loop.decision(cfg,c,'') for c in holdout];loop.write(root/'baseline.json',baseline)
 print(p+' baseline '+str(sum(x['passed'] for x in baseline[p]))+'/4',flush=True)
cells=[(p,a,b) for p in configs for a in ('current','causal') for b in ('minimal','rich')];random.Random(715).shuffle(cells)
for profile,prompt,context in cells:
 key=f'{profile}-{prompt}-{context}';cfg=configs[profile];start=time.monotonic()
 row={'cell':key,'profile':profile,'prompt':prompt,'context':context}
 try:
  proposal=loop.propose(cfg,training,observed,'',prompt_override=strong if prompt=='causal' else None,context=rich if context=='rich' else None)
  row['proposal']=proposal;loop.write(root/(key+'-proposal.json'),proposal)
  row['decisions']=[loop.decision(cfg,c,proposal['instruction'] if not proposal['abstain'] else '') for c in holdout]
  row['comparison']=loop.stats([{'baseline':b,'candidate':c} for b,c in zip(baseline[profile],row['decisions'])])
 except Exception as exc:row['error']=str(exc)
 row['seconds']=time.monotonic()-start;rows.append(row);loop.write(root/'summary.json',rows)
 print(json.dumps({k:v for k,v in row.items() if k not in ('proposal','decisions')}),flush=True)
