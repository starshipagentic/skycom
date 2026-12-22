"""Recovery-aware agent metrics from recorded traces; never execute or regrade a task.

Command admission measures the tool contract, not semantic correctness. The
original task verifier remains the sole authority for completion.
"""
import argparse,json,re,statistics
from pathlib import Path

VERSION='agent-efficiency-v1'

def summarize(trial):
    events=trial.get('events',[])
    decisions=[e for e in events if e.get('event')=='decision']
    actions=[e for e in events if e.get('event')=='action']
    rejected={e['step'] for e in events if e.get('event')=='rejected_action'}
    dispatched={e['step'] for e in actions}
    parsed=[]
    for event in decisions:
        match=re.fullmatch(r'(RUN|DONE|FAIL):[ \t]+([^\r\n]+)',event.get('response','').strip())
        parsed.append((event,match.group(1) if match and match.group(2).strip() else 'OFF_PROTOCOL'))
    run_steps={e['step'] for e,k in parsed if k=='RUN'}
    invalid={e['step'] for e,k in parsed if k=='OFF_PROTOCOL'}
    tool_errors={e['step'] for e in actions if e.get('exit_code')!=0}
    # A DONE followed by another decision was not accepted as task completion.
    last_step=max((e['step'] for e in decisions),default=0)
    premature_done={e['step'] for e,k in parsed if k=='DONE' and (e['step']<last_step or trial.get('complete') is not True)}
    errors=rejected|invalid|tool_errors|premature_done
    admitted=run_steps&dispatched
    first=parsed[0] if parsed else None
    kind='no_reply'
    if first:
        e,k=first
        kind='off_protocol' if k=='OFF_PROTOCOL' else 'rejected_command' if e['step'] in rejected else 'admitted_command' if e['step'] in admitted else k.lower()
    complete=trial.get('complete')
    clean=complete is True and trial.get('choose') is True and not errors
    recovered=complete is True and bool(errors)
    model_seconds=sum(e.get('seconds',0) for e in decisions)
    task_seconds=trial.get('task_seconds')
    return {'version':VERSION,'decision_steps':len(decisions),'step_limit':trial.get('step_limit',8),
      'run_proposals':len(run_steps),'admitted_commands':len(admitted),'rejected_commands':len(rejected),
      'unresolved_run_proposals':len(run_steps-dispatched-rejected),
      'command_admission_rate':len(admitted)/len(run_steps) if run_steps else None,
      'protocol_errors':len(invalid),'protocol_valid_rate':(len(decisions)-len(invalid))/len(decisions) if decisions else None,
      'tool_calls':len(actions),'tool_errors':len(tool_errors),'premature_done':len(premature_done),
      'first_reply_kind':kind,'first_step_admitted':bool(first and first[0]['step'] in admitted),
      'clean_completion':clean,'recovered_completion':recovered,'completion':complete,
      'recorded_error_steps':sorted(errors),'steps_after_first_error':last_step-min(errors) if errors else 0,
      'decision_seconds':model_seconds,'task_seconds':task_seconds,'fixture_seconds':trial.get('fixture_seconds'),
      'total_seconds':trial.get('seconds'),'other_task_seconds':max(0,task_seconds-model_seconds) if task_seconds is not None else None,
      'timing_note':'Other task time includes tools, observation and orchestration; not pure tool latency.',
      'recovery_note':'Recovery counts recorded protocol, guard, tool or rejected-DONE errors; does not infer unrecorded semantic mistakes.'}

def aggregate(trials):
    measured=[t for t in trials if any(e.get('event')=='decision' for e in t.get('events',[]))]
    rows=[summarize(t) for t in measured]
    runs=sum(r['run_proposals'] for r in rows);admitted=sum(r['admitted_commands'] for r in rows)
    successes=[r for r in rows if r['completion'] is True]
    def med(values):return statistics.median(values) if values else None
    return {'scheduled_trials':len(trials),'measured_trials':len(rows),'not_measured':len(trials)-len(rows),
      'completed':len(successes),'clean_completed':sum(r['clean_completion'] for r in rows),
      'recovered_completed':sum(r['recovered_completion'] for r in rows),
      'command_admission_rate':admitted/runs if runs else None,'admitted_commands':admitted,'run_proposals':runs,
      'protocol_errors':sum(r['protocol_errors'] for r in rows),'rejected_commands':sum(r['rejected_commands'] for r in rows),
      'first_step_admitted':sum(r['first_step_admitted'] for r in rows),
      'total_model_steps':sum(r['decision_steps'] for r in rows),
      'total_tool_calls':sum(r['tool_calls'] for r in rows),
      'total_decision_seconds':sum(r['decision_seconds'] for r in rows),
      'total_task_seconds':sum(r['task_seconds'] for r in rows if r['task_seconds'] is not None),
      'total_trial_seconds':sum(r['total_seconds'] for r in rows if r['total_seconds'] is not None),
      'median_tool_calls':med([r['tool_calls'] for r in rows]),
      'median_steps_all':med([r['decision_steps'] for r in rows]),
      'median_steps_completed':med([r['decision_steps'] for r in successes]),
      'median_task_seconds_all':med([r['task_seconds'] for r in rows if r['task_seconds'] is not None]),
      'median_task_seconds_completed':med([r['task_seconds'] for r in successes if r['task_seconds'] is not None])}

def project(report):
    groups={}
    for trial in report['trials']:
        key=trial['profile']+' / '+trial['cell'];groups.setdefault(key,[]).append(trial)
    return {'version':VERSION,'source_run':report.get('id'),'groups':{k:aggregate(v) for k,v in groups.items()},
      'trials':[{'profile':t['profile'],'cell':t['cell'],'case':t['case'],'status':t['status'],
                 'choose':t.get('choose'),'execute':t.get('execute'),'complete':t.get('complete'),
                 'metrics':summarize(t)} for t in report['trials']]}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('--output',type=Path);args=p.parse_args(argv)
    result=project(json.loads(args.report.read_text()));text=json.dumps(result,indent=2)+'\n'
    if args.output:args.output.write_text(text)
    else:print(text,end='')

if __name__=='__main__':main()
