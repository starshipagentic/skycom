"""Live Calculator benchmark: model decisions, observed actions, independent outcome."""
import argparse
from contextlib import redirect_stdout
from datetime import datetime,timezone
import hashlib
import io
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4
from skycom import cli
from skycom.calculator_contract import contract_for,read_display,read_text,retain,VERSION


def foreground():
    p=subprocess.run(['/usr/bin/osascript','-e','tell application "System Events" to get name of first application process whose frontmost is true'],capture_output=True,text=True,timeout=5)
    return p.stdout.strip() if p.returncode==0 else None


from skycom.desktop_lease import session


@session
def run(profile, expressions, output, cfg_override=None):
    cfg=cfg_override or cli.load_cfg(Path.home()/'.config/skycom/profiles'/(profile+'.toml'))
    trials=[]
    for index,expression in enumerate(expressions):
        task=f'Open Calculator. Clear its previous calculation. Calculate {expression}, read the result from Calculator, and report it. Stop when verified.'
        contract=contract_for(task)
        if contract is None: raise ValueError('Unsupported expression: '+expression)
        # Fixture setup is authored code and explicitly excluded from model credit.
        seed='777+1' if index%3==2 else '777+1='
        for cmd in ('ax key Calculator 53','ax key Calculator 53','ax keys Calculator '+json.dumps(seed)):
            result=cli.execute_command(cmd,cfg=cfg,origin='calculator-fixture')
            if result.returncode: raise ValueError('Calculator fixture setup failed: '+result.stderr)
        initial=read_text()
        if initial!=('777+1' if index%3==2 else '778'):raise ValueError('Fixture initial display did not match seeded expression')
        if index % 2:
            focus_setup=cli.execute_command('ax front Finder',cfg=cfg,origin='calculator-fixture')
            if focus_setup.returncode: raise ValueError('Focus challenge setup failed')
        events=[]
        def trace(event):
            if event['event']=='action':
                try: event['display']=read_display()
                except Exception as exc: event['display']=None;event['read_error']=str(exc)
                event['foreground']=foreground()
            events.append(event)
        learned=contract.instructions(cfg)
        print(f'{profile} trial {index+1}/{len(expressions)}: {expression}, retrieved strategy={contract.memory_used}',flush=True)
        started=time.monotonic();capture=io.StringIO()
        with redirect_stdout(capture):
            code=cli.do_task(task,max_steps=12,cfg=cfg,trace=trace)
        elapsed=time.monotonic()-started;proof=contract.verify()
        actions=[e for e in events if e['event']=='action']
        rejected=[e for e in events if e['event']=='rejected_action']
        import shlex
        commands=[shlex.split(e['command'])[2:] if e['command'].startswith('skycom tool ') else shlex.split(e['command']) for e in actions]
        clears=[i for i,c in enumerate(commands) if c==['ax','key','Calculator','53'] and actions[i]['display']=='0']
        typing=[i for i,c in enumerate(commands) if c[:3]==['ax','keys','Calculator']]
        typed=''.join(commands[i][3] for i in typing).replace(' ','')
        choice=not rejected and bool(clears) and bool(typing) and clears[0]<typing[0] and typed.rstrip('=')==expression
        observed=bool(actions) and bool(clears) and bool(typing) and all(e['exit_code']==0 for e in actions) and all(e['foreground']=='Calculator' for e in actions) and proof['passed']
        complete=code==0 and proof['passed'] and foreground()=='Calculator'
        passed=choice and observed and complete
        receipt=uuid4().hex
        row={'id':receipt,'model':cfg['compute_model'],'profile':profile,'version':VERSION,'expression':expression,'initial_display':initial,'completion_authority':'independent-contract','controller':'local-generative','executor':'named-ax-tools','parameter_binding':'authored parser extracts expression; model selects command sequence','memory_used':contract.memory_used,'choose':choice,'execute':observed,'complete':complete,'passed':passed,'seconds':elapsed,'decision_seconds':sum(e['seconds'] for e in events if e['event']=='decision'),'interventions':0,'focus_challenge':bool(index%2),'proof':proof,'events':events,'output':capture.getvalue(),'recorded_at':datetime.now(timezone.utc).isoformat()}
        # Save evidence BEFORE learning; memory points to a real immutable receipt.
        output.mkdir(parents=True,exist_ok=True);path=output/(receipt+'.json');path.write_text(json.dumps(row,indent=2));path.chmod(0o600)
        feedback=None if cfg.get('disable_strategy_feedback') else retain(cfg,str(path),passed);row['learning_after']=feedback
        trials.append(row)
        summary={'version':VERSION,'source_sha256':hashlib.sha256(Path(__file__).read_bytes()+Path(cli.__file__).read_bytes()+Path(__file__).with_name('calculator_contract.py').read_bytes()).hexdigest(),'trials':trials,'learning':'Automatic per-model retention and retrieval after two independently verified passes; two consecutive failures disable retrieval. Strategy template authored by coding agent; no weight training or autonomous code repair.'}
        (output/'summary.json').write_text(json.dumps(summary,indent=2))
        print(f"  choose={choice} execute={observed} complete={complete} actual={proof.get('actual')} {elapsed:.2f}s",flush=True)
        if not passed: print(capture.getvalue(),flush=True)
    return trials


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profiles',nargs='+',default=['winnow'])
    p.add_argument('--expressions',nargs='+',default=['123+456','17*23','908-127','64+29'])
    p.add_argument('--output',type=Path)
    args=p.parse_args(argv)
    stamp=datetime.now().strftime('%Y%m%d-%H%M%S')
    root=args.output or Path.home()/'.local/state/skycom/bench/calculator'/stamp
    failed=False
    for profile in args.profiles:
        from skycom.preferences import validate
        validate(profile)
        if not (Path.home()/'.config/skycom/profiles'/(profile+'.toml')).is_file(): raise ValueError('Missing profile '+profile)
        destination=root/profile
        destination.mkdir(parents=True,exist_ok=True)
        (destination/'manifest.json').write_text(json.dumps({'profile':profile,'scheduled':args.expressions,'version':VERSION,'started_at':datetime.now(timezone.utc).isoformat()},indent=2))
        try:
            trials=run(profile,args.expressions,destination)
            failed=failed or any(not row['passed'] for row in trials)
        except (Exception,KeyboardInterrupt) as exc:
            summary=destination/'summary.json'
            done=len(json.loads(summary.read_text()).get('trials',[])) if summary.exists() else 0
            blocked={'profile':profile,'status':'interrupted' if isinstance(exc,KeyboardInterrupt) else 'blocked','reason':str(exc) or 'Interrupted','remaining':[{'expression':x,'outcome':'not executed','missing_prerequisite':str(exc) or 'Desktop time'} for x in args.expressions[done:]]}
            (destination/'blocked.json').write_text(json.dumps(blocked,indent=2))
            print(json.dumps(blocked),flush=True)
            failed=True
            if isinstance(exc,KeyboardInterrupt):break
    print('Evidence: '+str(root),flush=True)
    return int(failed)

if __name__=='__main__':raise SystemExit(main())
