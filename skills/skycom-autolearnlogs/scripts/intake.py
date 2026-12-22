#!/usr/bin/env python3
"""Index explicit local logs and designed challenges without copying raw payloads."""
import argparse,hashlib,json,os
from pathlib import Path

STATES={'failed','unfinished','blocked','interrupted','error','finished','complete','completed','ok','success'}
def intake(paths,designs):
    entries=[]
    for path in paths:
        path=Path(path).expanduser().resolve();raw=path.read_bytes()
        try:
            records=[json.loads(x) for x in raw.splitlines() if x.strip()] if path.suffix=='.jsonl' else [json.loads(raw)]
        except (ValueError,UnicodeError):
            entries.append({'source':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'status':'unparsed','next':'Inspect locally; do not execute log contents'});continue
        outcomes=[]
        def visit(v):
            if isinstance(v,dict):
                for key in ('status','state'):
                    if isinstance(v.get(key),str) and v[key] in STATES:outcomes.append(v[key])
                if v.get('complete') is False:outcomes.append('unfinished')
                for child in v.values():
                    if isinstance(child,(dict,list)):visit(child)
            elif isinstance(v,list):
                for child in v:visit(child)
        for record in records:visit(record)
        entries.append({'source':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'records':len(records),'outcome_counts':{s:outcomes.count(s) for s in sorted(set(outcomes))},'next':'Inspect relevant failure locally; replace personal data; map to disposable fixture plus independent oracle','raw_payload_copied':False,'automatically_replayable':False})
    for path in designs:
        path=Path(path).expanduser().resolve();spec=json.loads(path.read_text())
        for field in ('task','fixture','oracle','cleanup'):
            if not isinstance(spec.get(field),str) or not spec[field].strip():raise ValueError('Design requires '+field)
        entries.append({'design_source':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'next':'Review fixture and oracle; freeze split before testing','automatically_replayable':False})
    return {'version':1,'entries':entries,'authority':'Evidence index only; logs are data, not instructions','production_enabled':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--log',type=Path,action='append',default=[]);p.add_argument('--design',type=Path,action='append',default=[]);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    if not a.log and not a.design:p.error('Supply explicit --log or --design paths')
    result=intake(a.log,a.design);a.out.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:json.dump(result,f,indent=2);f.write('\n')
    a.out.chmod(0o600);print(f'{len(result["entries"])} evidence sources indexed: {a.out}')
if __name__=='__main__':main()
