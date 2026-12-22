import json,sys
from pathlib import Path
root=Path(sys.argv[1]);rows=json.loads((root/'summary.json').read_text())
lines=['# Prompt × context × model: production proposer pilot','','Uses production propose() with the same hypothesis/instruction/abstain schema. All conditions receive the generated nine-tool catalog. Current versus causal prompt, minimal versus historical-repair context, Winnow versus Qwen on Bertha.','','Historical failures are reconstructed training examples, not new baseline failures. The new baseline is 4/4 for each model. Four fresh numeric/state variants test decisions only. One proposal per cell, temperature zero, baseline measured once per model; this is a pilot and not a randomized paired efficacy trial. No live tools or promotions.','','| Model | Prompt | Context | Candidate / 4 | Baseline / 4 | Seconds |','|---|---|---|---:|---:|---:|']
for r in rows:
 c=r.get('comparison',{});lines.append(f"| {r['profile']} | {r['prompt']} | {r['context']} | {c.get('candidate_passed','error')} | {c.get('baseline_passed','—')} | {r['seconds']:.1f} |")
for r in rows:
 lines+=['', '## '+r['cell'],'']
 if r.get('error'):lines+=[r['error']];continue
 p=r['proposal'];lines+=['[Exact request and raw proposal]('+r['cell']+'-proposal.json)', '', '**Hypothesis:** '+p['hypothesis'],'','**Instruction:** '+p['instruction'],'','Abstain: '+str(p['abstain']),'']
 for d in r['decisions']:lines += [f"- Case {d['id']}: {'PASS' if d['passed'] else 'FAIL'} — `{d['response']}`"]
(root/'README.md').write_text('\n'.join(lines)+'\n')
print(f'{len(rows)}/8 candidates finished')
