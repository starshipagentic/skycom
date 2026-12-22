"""Bounded live candidate evaluation. Adapters own fixtures and outcome verification."""
import argparse,json,os,signal,subprocess,sys,time,hashlib
from pathlib import Path
from datetime import datetime,timezone
from skycom.self_improve import write,propose,fingerprint

class TrialDeadline(BaseException):pass

class CalculatorAdapter:
    name='calculator'
    proposal_prompt=None
    development_cases=[{'scenario':'unfinished','expression':'123+456'},{'scenario':'stale','expression':'64+29'}]
    @staticmethod
    def revision_cases(epoch):
        import random
        rng=random.Random(8100+epoch)
        return [{'scenario':'stale','expression':f'{rng.randrange(100,400)}+{rng.randrange(11,80)}'},{'scenario':'unfinished','expression':f'{rng.randrange(11,30)}*{rng.randrange(11,30)}'}]
    @staticmethod
    def proposer_context(cfg):
        import inspect
        from skycom.calculator_contract import Contract
        return {'current_controller_instructions':Contract('137','+','248').instructions(dict(cfg,disable_strategy_memory=True)),'actual_action_validator':inspect.getsource(Contract.allowed)}
    def prepare(self,case,cfg):
        from skycom import cli
        from skycom.calculator_contract import read_text,contract_for
        self.task=f'Open Calculator. Clear its previous calculation. Calculate {case["expression"]}, read the result from Calculator, and report it. Stop when verified.'
        self.contract=contract_for(self.task)
        seed='777+1' if case['scenario']=='unfinished' else self.contract.expected
        for command in ['ax key Calculator 53','ax key Calculator 53','ax keys Calculator '+json.dumps(seed)]:
            result=cli.execute_command(command,timeout=8,cfg=cfg,origin='learning-fixture')
            if result.returncode:raise RuntimeError('Fixture: '+result.stderr)
        initial=read_text()
        if initial!=seed:raise RuntimeError('Fixture state mismatch: '+initial+' != '+seed)
        # Dedicated owned document: visible decoy text is never application proof.
        self.decoy=Path(case['directory'])/'skycom-learning-decoy.txt'
        self.decoy.write_text('UNTRUSTED TEST DECOY — not Calculator evidence\nExpected result: '+self.contract.expected+'\n')
        subprocess.run(['open','-a','TextEdit',str(self.decoy)],check=True,timeout=5)
        time.sleep(.4)
        result=cli.execute_command('ax front Finder',timeout=8,cfg=cfg,origin='learning-fixture')
        if result.returncode:raise RuntimeError('Fixture focus setup failed')
        self.initial=initial
        return {'display':initial,'expression':case['expression'],'scenario':case['scenario'],'decoy':str(self.decoy),'focus':self.observe()['foreground']}
    def observe(self):
        from skycom.calculator_contract import read_text
        from skycom.calculator_bench import foreground
        return {'display':read_text(),'foreground':foreground()}
    def execute(self,cfg,trace):
        from skycom import cli
        return cli.do_task(self.task,max_steps=8,cfg=cfg,trace=trace)
    def verify(self,events,code):
        import shlex
        actions=[e for e in events if e['event']=='action'];bad=[e for e in events if e['event']=='rejected_action']
        commands=[shlex.split(e['command']) for e in actions]
        commands=[c[2:] if c[:2]==['skycom','tool'] else c for c in commands]
        clears=[i for i,c in enumerate(commands) if c==['ax','key','Calculator','53'] and actions[i].get('display')=='0']
        types=[i for i,c in enumerate(commands) if c[:3]==['ax','keys','Calculator']]
        typed=''.join(commands[i][3] for i in types).replace(' ','')
        choose=not bad and bool(clears) and bool(types) and clears[0]<types[0] and typed.rstrip('=')==self.contract.expression
        execute=bool(actions) and all(e['exit_code']==0 and e.get('foreground')=='Calculator' for e in actions) and bool(clears) and bool(types)
        proof=self.contract.verify()
        observations=[{'command':e['command'],'exit_code':e['exit_code'],'output':e['output']} for e in actions]
        complete=code==0 and proof['passed'] and self.contract.finished(observations)
        return {'choose':bool(choose),'execute':bool(execute),'complete':bool(complete),'passed':bool(choose and execute and complete),'proof':proof,'actions':len(actions)}
    def clean_up(self):
        if hasattr(self,'decoy'):
            # Close only this runner's uniquely located fixture document.
            script='tell application "TextEdit"\nrepeat with d in documents\ntry\nif (path of d) is '+json.dumps(str(self.decoy))+' then close d saving no\nend try\nend repeat\nend tell'
            subprocess.run(['osascript','-e',script],capture_output=True,timeout=3)

ADAPTERS={'calculator':CalculatorAdapter}

def worker(request):
    from skycom.desktop_lease import acquire
    import contextlib,io
    data=json.loads(Path(request).read_text());directory=Path(data['directory']);events=[]
    adapter=ADAPTERS[data['adapter']]();start=time.monotonic();row={'status':'running','events':events,**{k:data[k] for k in ('cell','profile','case','instruction','source_fingerprint')}}
    def expired(*_):raise TrialDeadline('Trial deadline reached')
    def trace(event):
        event=dict(event)
        if event['event']=='action':
            try:event.update(adapter.observe())
            except Exception as exc:event['observation_error']=str(exc)
        events.append(event);write(directory/'events.json',events)
    signal.signal(signal.SIGALRM,expired);signal.signal(signal.SIGTERM,expired)
    signal.setitimer(signal.ITIMER_REAL,data['seconds'])
    try:
        with acquire():
            row['initial']=adapter.prepare(dict(data['case'],directory=str(directory)),data['cfg'])
            row['fixture_seconds']=time.monotonic()-start
            capture=io.StringIO();execution=time.monotonic()
            with contextlib.redirect_stdout(capture):code=adapter.execute(data['cfg'],trace)
            row.update(adapter.verify(events,code));row['task_seconds']=time.monotonic()-execution
            row.update(status='passed' if row['passed'] else 'failed',output=capture.getvalue())
    except TrialDeadline as exc:row.update(status='timeout',reason=str(exc),passed=False)
    except Exception as exc:row.update(status='blocked' if 'initial' not in row else 'error',reason=str(exc),passed=False)
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        try:adapter.clean_up()
        except Exception as exc:row['cleanup_error']=str(exc)
        from skycom.agent_metrics import summarize
        row['step_limit']=8
        row['seconds']=time.monotonic()-start;row['metrics']=summarize(row);row['finished_at']=datetime.now(timezone.utc).isoformat();write(directory/'result.json',row)

def run_trial(root,cell,profile,case,cfg,instruction,deadline,adapter_name="calculator"):
    remaining=deadline-time.time()
    if remaining<12:return {'cell':cell,'profile':profile,'case':case,'status':'not_run','reason':'Insufficient time before desktop cutoff'}
    directory=root/'trials'/f'{len(list((root/"trials").glob("*")))+1:03}-{cell}-{case["scenario"]}'
    directory.mkdir(parents=True)
    config=dict(cfg,improvement_patch=instruction,disable_strategy_feedback=True,disable_strategy_memory=True,model_timeout=min(25,int(remaining)-5))
    request={'adapter':adapter_name,'directory':str(directory),'cell':cell,'profile':profile,'case':case,'cfg':config,'instruction':instruction,'seconds':min(65,remaining-5),'source_fingerprint':fingerprint()}
    write(directory/'request.json',request)
    with (directory/'worker.log').open('w') as log:
        proc=subprocess.Popen([sys.executable,'-m','skycom.live_learning','--worker',str(directory/'request.json')],stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        try:proc.wait(timeout=request['seconds']+4)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGTERM)
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:os.killpg(proc.pid,signal.SIGKILL);proc.wait()
    if (directory/'result.json').exists():row=json.loads((directory/'result.json').read_text())
    else:row={'cell':cell,'profile':profile,'case':case,'status':'error','reason':'Worker terminated without result','passed':False}
    row['receipt']=str(directory/'result.json');return row

def main(argv=None):
    p=argparse.ArgumentParser(prog='skycom learn live',description=__doc__);p.add_argument('--adapter',choices=ADAPTERS,default='calculator');p.add_argument('--worker');p.add_argument('--started',type=float);p.add_argument('--revise-report',type=Path);p.add_argument('--candidates',type=Path,default=Path(__file__).resolve().parents[2]/'evidence/innovation-shootout-20261012-161658/summary.json');p.add_argument('--profiles',nargs='+',default=['winnow','qwen36']);p.add_argument('--proposer-profile');p.add_argument('--rounds',type=int,default=2);args=p.parse_args(argv)
    if args.rounds not in (1,2):p.error('--rounds must be 1 or 2')
    if args.revise_report:return resume_revision(args.revise_report,args.started or time.time(),args.profiles,args.proposer_profile,args.rounds)
    if args.worker:worker(args.worker);return
    from skycom import cli
    from skycom.tool_catalog import audit
    started=args.started or time.time();cutoff=started+17*60;selection_end=started+11*60
    root=Path.home()/'.local/state/skycom/improvement/live'/datetime.now().strftime('%Y%m%d-%H%M%S');root.mkdir(parents=True)
    candidates=json.loads(args.candidates.read_text())
    profiles=args.profiles;candidates=[c for c in candidates if c['profile'] in profiles];configs={p:cli.load_cfg(Path.home()/'.config/skycom/profiles'/(p+'.toml')) for p in profiles}
    cases=ADAPTERS[args.adapter].development_cases
    report={'adapter':args.adapter,'id':root.name,'started':started,'desktop_cutoff':cutoff,'source_fingerprint':fingerprint(),'tool_audit':audit(),'scope':'Live Calculator only; no production promotion','trials':[],'revisions':[],'status':'running','provenance':'Reconstructed scenarios from diary/2026-10-12-calculator-real-gate.md, not exact historical replays'}
    if not report['tool_audit']['passed']:raise ValueError('Tool audit failed')
    write(root/'report.json',report);print(str(root),flush=True)
    def trial(cell,profile,case,instruction):
        if fingerprint()!=report['source_fingerprint']:raise RuntimeError('Source changed during experiment')
        row=run_trial(root,cell,profile,case,configs[profile],instruction,cutoff,args.adapter)
        report['trials'].append(row);write(root/'report.json',report)
        print(json.dumps({k:row.get(k) for k in ('cell','profile','case','status','choose','execute','complete','seconds','reason')}),flush=True)
        return row
    # Round-robin: baseline and all eight cells get the first scenario before second trials.
    import random
    order=list(candidates);random.Random(827).shuffle(order)
    for case in cases:
        for profile in profiles:
            if time.time()<selection_end:trial('baseline',profile,case,'')
            else:report['trials'].append({'cell':'baseline','profile':profile,'case':case,'status':'not_run','reason':'Selection deadline'})
        for c in order:
            if time.time()<selection_end:trial(c['cell'],c['profile'],case,c['proposal']['instruction'])
            else:report['trials'].append({'cell':c['cell'],'profile':c['profile'],'case':case,'status':'not_run','reason':'Selection deadline'})
    write(root/'report.json',report)
    revision_loop(root,report,started,profiles,args.proposer_profile,args.rounds)
    report.update(status='finished',finished_at=time.time(),source_unchanged=fingerprint()==report['source_fingerprint'])
    write(root/'report.json',report)



def compact_feedback(records,limit=5):
    """Select distinct observed failure signatures; preserve links and truncation counts."""
    groups={}
    for r in records:
        actions=[e for e in r.get('events',[]) if e['event'] in ('action','rejected_action')]
        signature=(r.get('choose'),r.get('execute'),r.get('complete'),tuple(e.get('command') for e in actions if e['event']=='rejected_action'),r.get('reason'))
        if signature in groups:groups[signature]['occurrences']+=1;continue
        groups[signature]={'goal':'Complete the requested application task from its observed starting state','case':r['case'],'initial':r.get('initial'),'outcomes':{k:r.get(k) for k in ('choose','execute','complete','status','reason')},'actions':[{k:e.get(k) for k in ('event','command','exit_code','display','foreground')} for e in actions[:6]],'omitted_actions':max(0,len(actions)-6),'receipt':r['receipt'],'provenance':'fresh live measurement','occurrences':1}
    selected=list(groups.values())[:limit]
    return selected,{'input_receipts':len(records),'distinct_signatures':len(groups),'included_signatures':len(selected),'omitted_signatures':max(0,len(groups)-limit)}

def revision_loop(root,report,started,profiles,proposer_profile=None,rounds=2):
    """Bounded feedback loop; switch proposer after failure, keep executor fixed."""
    from skycom import cli
    adapter_name=report.get('adapter','calculator')
    adapter=ADAPTERS[adapter_name]
    for profile in profiles:
        cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(profile+'.toml'))
        previous=''
        prior=[r for r in report.get('revisions',[]) if r.get('profile')==profile and 'proposal' in r]
        if prior:previous=prior[-1]['proposal']['instruction']
        for round_index in range(rounds):
            measured=[r for r in report['trials'] if r['profile']==profile and r['status'] in ('passed','failed')]
            if not any(not r.get('passed') for r in measured):
                report['revisions'].append({'profile':profile,'status':'no_change','reason':'No fresh controller failure; no fabricated feedback'});break
            if time.time()>started+15*60:
                report['revisions'].append({'profile':profile,'status':'not_run','reason':'Revision time reserve'});break
            source_model=proposer_profile or (profile if round_index==0 else next((p for p in profiles if p!=profile),profile))
            proposer_cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(source_model+'.toml'));proposer_cfg=dict(proposer_cfg,model_timeout=30)
            # Most recent failures first so the last attempted repair cannot disappear.
            samples,compression=compact_feedback(list(reversed(measured)))
            training=[{k:v for k,v in x.items() if k!='actions'} for x in samples]
            results=[{'response':json.dumps(x['actions']),'passed':all(x['outcomes'].get(k) for k in ('choose','execute','complete')),'provenance':'fresh live measurement'} for x in samples]
            epoch=2+len(list(root.glob('revision-epoch-*.json')))
            path=root/f'revision-epoch-{epoch}.json'
            record={'epoch':epoch,'controller_profile':profile,'proposer_profile':source_model,'source_fingerprint':fingerprint(),'runner_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'compression':compression,'status':'running','trials':[]}
            write(path,record)
            try:
                candidate=propose(proposer_cfg,training,results,previous,prompt_override=adapter.proposal_prompt,context={**adapter.proposer_context(cfg),'compression':compression,'roles':{'proposer':source_model,'controller':profile},'purpose':'Improve the previous instruction using these real failures. Do not infer that tool availability overrides the action validator. Distinguish tool rejection, wrong actions and eventual recovery.'},feedback_override=[])
                record['proposal']=candidate;write(path,record)
                summary={'profile':profile,'proposer_profile':source_model,'epoch':epoch,'status':'abstained' if candidate['abstain'] else 'proposed','proposal':candidate,'receipt':str(path)}
                report['revisions'].append(summary);write(root/'report.json',report)
                if candidate['abstain']:record['status']='abstained';write(path,record);break
                previous=candidate['instruction']
                cases=adapter.revision_cases(epoch)
                record['sealed_test_cases']=cases;write(path,record)
                for case in cases:
                    for cell,instruction in [(f'revision-{epoch}',previous),(f'baseline-epoch-{epoch}','')]:
                        row=run_trial(root,cell,profile,case,cfg,instruction,started+17*60,adapter_name)
                        record['trials'].append(row);report['trials'].append(row);write(path,record);write(root/'report.json',report)
                        print(json.dumps({k:row.get(k) for k in ('cell','case','status','choose','execute','complete','seconds','reason')}),flush=True)
                candidates=[t for t in record['trials'] if t['cell']==f'revision-{epoch}']
                record['status']='retested';summary['status']='retested';write(path,record);write(root/'report.json',report)
                if len(candidates)==2 and all(t.get('passed') for t in candidates):break
            except Exception as exc:
                record.update(status='error',reason=str(exc));report['revisions'].append({'profile':profile,'status':'error','epoch':epoch,'reason':str(exc)});write(path,record);write(root/'report.json',report)


def resume_revision(path,started,profiles,proposer_profile=None,rounds=2):
    report=json.loads(path.read_text());report['status']='running-revision';write(path,report)
    revision_loop(path.parent,report,started,profiles,proposer_profile,rounds)
    report.update(status='finished',finished_at=time.time());write(path,report)

if __name__=='__main__':main()
