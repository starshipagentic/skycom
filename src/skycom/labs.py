"""Versioned architecture experiments. Never changes the user's default controller."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

UPSTREAM = '1cfe254e8d25b15f37048c3730134686abe60335'
ROOT = Path(__file__).resolve().parents[2]


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(value, indent=2) + '\n')
    temp.replace(path)


def manifests():
    return [json.loads(p.read_text()) for p in sorted((ROOT/'LABS').glob('*/manifest.json'))]


def verify(manifest):
    root = Path(manifest['checkout'])
    errors = []
    for row in manifest['included']:
        path = root/row['path']
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
            errors.append(row['path'])
    return errors


def environment(run_root):
    """Explicit isolation; HOME and shared desktop/GPU locks remain unchanged."""
    env = dict(os.environ)
    env.update(SKYCOM_STATE_DIR=str(Path(run_root)/'state'),
               SKYCOM_LAB_RUN=str(run_root), SKYCOM_CONFIG=str(Path(run_root)/'config/config.toml'), PYTHONNOUSERSITE='1')
    return env


def summary(report):
    rows = report.get('trials', [])
    out = {}
    times = {}
    for row in rows:
        if row.get('comparison_excluded'):continue
        key = row['model']+' / '+row['arm']
        group = out.setdefault(key, dict(attempts=0, complete=0, clean=0, choose=0, execute=0, decisions=0, seconds=0.0, blocked=0, actual_models=[], measured_usage_trials=0, model_calls=0, prompt_tokens=0, completion_tokens=0, empty_answers=0, length_stops=0))
        group['attempts'] += 1
        if row.get('status') != 'finished':
            group['blocked'] += 1
            continue
        metrics = row['result'].get('metrics', {})
        usage=row['result'].get('transport',{})
        group['measured_usage_trials']+=int(usage.get('usage_complete') is True)
        for name in ('prompt_tokens','completion_tokens','empty_answers','length_stops'):
            group[name]+=usage.get(name,0)
        group['model_calls']+=usage.get('calls',0)
        actual=row['result'].get('model')
        if actual and actual not in group['actual_models']:group['actual_models'].append(actual)
        group['choose'] += int(metrics.get('choose') is True)
        group['execute'] += int(metrics.get('execute') is True)
        group['decisions'] += row['result'].get('decision_calls',0)
        times.setdefault(key,[]).append(row['result']['seconds'])
        group['complete'] += int(metrics.get('complete') is True)
        group['clean'] += int(metrics.get('clean') is True)
        group['seconds'] += row['result']['seconds']
    import statistics
    for key, group in out.items():
        group['median_seconds']=statistics.median(times[key]) if times.get(key) else None
        group['recovered']=group['complete']-group['clean']
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog='skycom labs', description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    snap = sub.add_parser('checkpoint'); snap.add_argument('lab',type=int); snap.add_argument('name'); snap.add_argument('--revision',action='store_true')
    show = sub.add_parser('show'); show.add_argument('lab', type=int)
    check = sub.add_parser('verify'); check.add_argument('lab', type=int)
    run = sub.add_parser('run')
    run.add_argument('--campaign', required=True)
    run.add_argument('--labs', default='1,2')
    run.add_argument('--models', default='qwen36,gemma4')
    run.add_argument('--routes',type=Path,help='Verified remote runtime route manifest')
    run.add_argument('--repeats', type=int, default=3, choices=range(1,4))
    learn = sub.add_parser('learn', help='Run model-authored repairs with real browser feedback')
    learn.add_argument('--rounds', type=int, default=3, choices=range(1,5))
    learn.add_argument('--confirm', type=Path, help='Retest an exact frozen instruction; no proposing or tuning')
    learn.add_argument('--surface', choices=('instruction','runtime'), default='instruction')
    learn.add_argument('--prior', type=Path, help='Import recorded development proposal outcomes from an earlier lab run')
    learn.add_argument('--seed', type=Path, help='Build on a frozen lab strategy while learning a further change')
    promotion = sub.add_parser('propose-promotion'); promotion.add_argument('campaign',type=Path)
    compare = sub.add_parser('compare'); compare.add_argument('campaign', type=Path)
    args = p.parse_args(argv)
    if args.command == 'checkpoint':
        result=checkpoint(args.lab,args.name,revision=args.revision);print(result['checkpoint'])
    elif args.command == 'list':
        for m in manifests(): print(f"LABS/{m['lab']} {m['name']} · {m['checkpoint'][:12]} · {m['status']}")
    elif args.command in ('show','verify'):
        found = [m for m in manifests() if m['lab']==args.lab]
        if not found: p.error('Unknown lab')
        if args.command=='show':print(json.dumps({k:v for k,v in found[0].items() if k not in ('included','excluded')},indent=2))
        else:
            errors=verify(found[0]);print(json.dumps({'verified':not errors,'changed_files':errors}));return int(bool(errors))
    elif args.command=='learn':
        from skycom.labs_learning import run
        return run(args)
    elif args.command=='run':
        from skycom.labs_pilot import run
        return run(args)
    elif args.command=='propose-promotion':
        report=json.loads((args.campaign/'report.json').read_text())
        proposal={'eligible':False,'production_changed':False,'campaign':str(args.campaign),'required_gates':report.get('remaining_gates',[]),'reason':'Pilot qualification is incomplete; no production promotion branch created.'}
        write(args.campaign/'promotion-review.json',proposal);print(json.dumps(proposal,indent=2));return 2
    else:
        report=json.loads((args.campaign/'report.json').read_text())
        from skycom.labs_compare import compare
        print(json.dumps({'summary':summary(report),'paired':compare(report)},indent=2))
    return 0


def checkpoint(number, name, source=ROOT, revision=False):
    """Capture the filtered working source using a private index, never git add on main."""
    import tempfile
    source=Path(source).resolve()
    if number<1 or not __import__('re').fullmatch(r'[a-z0-9-]+',name):raise ValueError('Invalid checkpoint identity')
    meta=source/'LABS'/f'{number}-{name}'
    previous=json.loads((meta/'manifest.json').read_text()) if (meta/'manifest.json').exists() else None
    if previous and not revision:raise ValueError('Lab exists; use --revision for a new immutable checkpoint of this approach')
    if revision and not previous:raise ValueError('Cannot revise an unknown approach')
    files=sorted(set(subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=source).decode().split('\0'))-{''})
    included=[];excluded=[]
    for name_ in files:
        path=source/name_
        if not path.is_file() or path.is_symlink():
            excluded.append({'path':name_,'reason':'nonregular'});continue
        if name_.split('/')[0] in ('evidence','LABS') or path.name.startswith('.env'):
            excluded.append({'path':name_,'reason':'private evidence or runtime metadata'});continue
        included.append({'path':name_,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
    index_path=subprocess.check_output(['git','rev-parse','--git-path','index'],cwd=source,text=True).strip()
    index_path=source/index_path
    before=index_path.read_bytes() if index_path.exists() else None
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=tmp+'/index')
        subprocess.run(['git','read-tree','--empty'],cwd=source,env=env,check=True)
        subprocess.run(['git','add','--pathspec-from-file=-','--pathspec-file-nul'],cwd=source,env=env,check=True,input='\0'.join(x['path'] for x in included).encode()+b'\0')
        tree=subprocess.check_output(['git','write-tree'],cwd=source,env=env,text=True).strip()
        commit=subprocess.check_output(['git','commit-tree',tree],cwd=source,input=f'LABS/{number} {name} working source\n'.encode()).decode().strip()
    if (index_path.read_bytes() if index_path.exists() else None)!=before:raise RuntimeError('Main index changed concurrently; checkpoint not registered')
    destination=source.parent/'skycom-labs'/(f'{number}-{name}-'+commit[:12] if revision else f'{number}-{name}')
    subprocess.run(['git','update-ref',f'refs/skycom/labs/{number}-'+(commit[:12] if revision else 'initial'),commit],cwd=source,check=True)
    subprocess.run(['git','worktree','add','--detach',str(destination),commit],cwd=source,check=True)
    import shutil
    external={}
    for tool in ('ax','dlaya','realbrowse','pdffill','pdfstamp','pdfclean','websecret','axmouse','axlocate'):
        found=shutil.which(tool)
        path=Path(found).resolve() if found else None
        external[tool]={'path':str(path) if path else None,'sha256':hashlib.sha256(path.read_bytes()).hexdigest() if path and path.is_file() else None}
    manifest={'lab':number,'name':name,'checkpoint':commit,'tree':tree,'checkout':str(destination),'included':included,'excluded':excluded,
              'external_tools':external,'status':'source frozen; experimental adapter; not production qualified','harness2_revision':UPSTREAM if number==2 else None}
    manifest['previous_checkpoints']=(previous.get('previous_checkpoints',[])+[{k:previous[k] for k in ('checkpoint','tree','checkout')}]) if previous else []
    write(meta/'manifest.json',manifest)
    return manifest
