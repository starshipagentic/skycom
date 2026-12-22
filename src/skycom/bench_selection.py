"""Explicit benchmark model aliases and truthful per-model duration summaries."""
import json
import math
from pathlib import Path

ALIASES={'winnow':'Winnow-12B-Q8_0','gemma-e4b':'gemma-4-E4B-it-Q4_K_M'}
def resolve_models(values):
    names=list(dict.fromkeys(ALIASES.get(v.strip(),v.strip()) for value in values for v in value.split(',') if v.strip()))
    if not names:raise ValueError('Select at least one model')
    if any(v in names for v in ('all','direct')) and len(names)!=1:raise ValueError('all and direct must be selected alone')
    return names

def duration_summary(output,manifest,rows):
    def valid(n):return type(n) in (int,float) and math.isfinite(n) and n>=0
    groups=[]
    for path in (Path(output)/'timings').glob('*.json'):
        try:
            row=json.loads(path.read_text())
            if valid(row.get('seconds')):groups.append(row)
        except (OSError,ValueError):continue
    result=[]
    for model in dict.fromkeys(r['model'] for r in rows):
        selected=[r for r in rows if r['model']==model]
        measured=[r['total_seconds'] for r in selected if valid(r.get('total_seconds'))]
        stamps=[g for g in groups if g.get('model')==model]
        runtime={}
        for r in selected:
            info=r.get('runtime') or {}
            if valid(info.get('load_seconds')) and info.get('token'):runtime[info['token']]=info['load_seconds']
        pending=sum(r.get('status') in ('not_run','running','queued','pending') for r in selected)
        interrupted=sum(r.get('status')=='interrupted' for r in selected)
        blocked=sum(r.get('status') in ('blocked','unlock_input_required','external_device_required','memory_blocked') for r in selected)
        result.append({'model':model,'scheduled':len(selected),'passed':sum(r.get('status')=='passed' for r in selected),'pending':pending,'interrupted':interrupted,'blocked':blocked,
          'finished':not pending and not interrupted,'trial_seconds':sum(measured),'timed_trials':len(measured),
          'startup_seconds':sum(runtime.values()) if runtime else None,
          'model_elapsed_seconds':sum(g['seconds'] for g in stamps) if stamps else None,
          'timing_scope':'Model elapsed includes startup, trials and teardown; excludes other models and between-group cooldown. Trial total includes failed measured attempts. Missing historical wall time is unknown.'})
    return result
