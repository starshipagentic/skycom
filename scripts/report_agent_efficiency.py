"""Produce a compact, secret-free recovery/efficiency report from live receipts."""
import argparse,json
from pathlib import Path
from skycom.agent_metrics import aggregate,project

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();r=json.loads(args.report.read_text());args.output.mkdir(parents=True,exist_ok=True)
    projected=project(r)
    profiles={t['profile'] for t in r['trials']}
    stats={name:aggregate([t for t in r['trials'] if t['profile']==name]) for name in sorted(profiles)}
    projected['models']=stats
    projected['source_fingerprint']=r.get('source_fingerprint')
    projected['elapsed_seconds']=r.get('elapsed_seconds')
    (args.output/'metrics.json').write_text(json.dumps(projected,indent=2)+'\n')
    lines=['# Real Calculator rerun: completion and recovery','',
      'Source run: '+r['id']+'. '+r['scope'],
      '', 'All model replies count as steps. Admitted commands are not necessarily correct decisions. Completion still comes from the independent task verifier.',
      '', '| Model | Finished | Clean | Recovered | Commands admitted | Median steps | Median task time | Total trial time |',
      '|---|---:|---:|---:|---:|---:|---:|---:|']
    def number(value):return '—' if value is None else f'{value:.1f}'
    for name,s in stats.items():
        lines.append(f"| {name} | {s['completed']}/{s['scheduled_trials']} | {s['clean_completed']} | {s['recovered_completed']} | {s['admitted_commands']}/{s['run_proposals']} | {number(s['median_steps_all'])} | {number(s['median_task_seconds_all'])}s | {number(s['total_trial_seconds'])}s |")
    lines+=['','Times include first calls without forced model warming. Total trial time includes fixtures and cleanup. The per-trial JSON separately records model, task, fixture and total time. No candidate was promoted. These are repeated development cases, not broad computer-control qualification.','','## Every trial','','| Model / candidate / case | Finished | Clean | Recovered | Steps | Tool calls | Rejected | Protocol errors | Task seconds |','|---|---:|---:|---:|---:|---:|---:|---:|---:|']
    for t in projected['trials']:
        m=t['metrics'];label=f"{t['profile']} / {t['cell']} / {t['case'].get('scenario','')}"
        lines.append(f"| {label} | {m['completion']} | {m['clean_completion']} | {m['recovered_completion']} | {m['decision_steps']} | {m['tool_calls']} | {m['rejected_commands']} | {m['protocol_errors']} | {number(m['task_seconds'])} |")
    (args.output/'README.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps(stats,indent=2))

if __name__=='__main__':main()
