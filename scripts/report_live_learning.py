"""Readable projection of live receipts; never regrade recorded outcomes."""
import json,sys,statistics
from pathlib import Path
root=Path(sys.argv[1]);r=json.loads((root/'report.json').read_text())
lines=['# Live learning bakeoff','',f"Run: {r['id']} · {r['status']}",'',r['scope'],'',r['provenance'],'','Choose includes rejected proposals; Execute requires observed app actions; Complete requires the independent whole-task contract. An eventual correct number does not erase missing clear/input evidence. All candidates used fixed tools and verification. Historical retained strategy was disabled equally for all arms; no candidate updated shared memory.','', '| Model / instruction | Trials | Choose | Execute | Complete | Median task seconds |','|---|---:|---:|---:|---:|---:|']
groups={}
for t in r['trials']:groups.setdefault((t['profile'],t['cell']),[]).append(t)
for (p,c),ts in groups.items():
 times=[t['task_seconds'] for t in ts if 'task_seconds' in t]
 vals=[sum(t.get(k) is True for t in ts) for k in ('choose','execute','complete')]
 lines.append(f"| {p} / {c} | {len(ts)} | {vals[0]} | {vals[1]} | {vals[2]} | {statistics.median(times):.2f} |" if times else f"| {p} / {c} | {len(ts)} | {vals[0]} | {vals[1]} | {vals[2]} | — |")
lines+=['','## Automatic revisions','']
for v in r['revisions']:
 lines += [f"### {v['profile']} — {v['status']}",'',v.get('reason','')]
 if 'proposal' in v:
  lines += ['','**Model hypothesis:** '+v['proposal']['hypothesis'],'','**Exact model instruction:** '+v['proposal']['instruction'],'']
lines+=['','## Every trial','']
for t in r['trials']:
 lines += [f"- {t['profile']} / {t['cell']} / {t['case']['scenario']} {t['case']['expression']}: **{t['status']}**. "+(f"[Receipt]({t['receipt']})" if 'receipt' in t else t.get('reason',''))]
(root/'README.md').write_text('\n'.join(lines)+'\n')
print(f"{len(r['trials'])} trials; {len(r['revisions'])} revision records; {r['status']}")
