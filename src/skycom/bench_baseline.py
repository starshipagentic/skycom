"""Check only previously proven capabilities; challenger failures stay benchmarks."""
import argparse
import json
from pathlib import Path


INFRA={'not_run','running','harness_error','interrupted','not_implemented','unsupported'}


def check(baseline, manifest, rows):
    problems=[];blocked=[]
    if manifest['version']!=baseline['version']:
        blocked.append('benchmark version differs')
    if baseline.get('case_contracts') and manifest.get('catalog'):
        for case,contract in baseline['case_contracts'].items():
            if manifest['catalog'].get(case)!=contract:blocked.append(case+': case contract differs')
    elif baseline.get('catalog_sha256') and manifest.get('catalog_hash')!=baseline['catalog_sha256']:
        blocked.append('case catalog contract differs')
    selected=[r for r in rows if r['model']==baseline['model']]
    for case in baseline['cases']:
        attempts=[r for r in selected if r['case']==case]
        if len({r.get('trial') for r in attempts})<baseline['repeats']:
            blocked.append(case+': missing required repetitions');continue
        for row in attempts:
            if row['status'] in INFRA or (row['status']=='blocked' and not any(e.get('kind')=='decision' for e in row.get('events',[]))):
                blocked.append(case+': '+row['status']);continue
            if row.get('mode')!=baseline['mode'] or row.get('runtime',{}).get('model_sha256')!=baseline['weights_sha256']:
                blocked.append(case+': model weights or decision mode differ');continue
            if row['status']!='passed' or row.get('verified') is not True or row.get('restored') is not True:
                problems.append(case+': '+row['status'])
    status='failed' if problems else 'blocked' if blocked else 'passed'
    return {'status':status,'model':baseline['model'],'cases':len(baseline['cases']),
            'regressions':problems,'blocked':blocked,
            'ignored_challenger_attempts':len(rows)-len(selected)}


def main(argv=None):
    parser=argparse.ArgumentParser(prog='skycom bench check')
    parser.add_argument('baseline',type=Path);parser.add_argument('run',type=Path)
    args=parser.parse_args(argv)
    baseline=json.loads(args.baseline.read_text());manifest=json.loads((args.run/'manifest.json').read_text())
    rows=[]
    for item in manifest['schedule']:
        path=args.run/'attempts'/item['key']/'result.json'
        rows.append(json.loads(path.read_text()) if path.is_file() else dict(item,status='not_run'))
    result=check(baseline,manifest,rows);print(json.dumps(result,indent=2))
    return {'passed':0,'failed':1,'blocked':2}[result['status']]


if __name__=='__main__':raise SystemExit(main())
