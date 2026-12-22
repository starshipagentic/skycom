from pathlib import Path
import tarfile,json,hashlib,os,sys
assert sys.version_info >= (3,14), 'Use explicit tested Python3.14+'
os.umask(0o077)
root=Path(__file__).resolve().parent;p=root/'.starship/secrets';stage=p/'recovery-stage';out=root/'projects'
assert not out.exists();stage.mkdir(exist_ok=False)
excluded={'.venv','venv','node_modules','__pycache__','.pytest_cache'}
with tarfile.open(p/'originals.tar') as t:
 members=[m for m in t.getmembers() if not any(x in excluded for x in Path(m.name).parts)]
 assert not any(m.issym() or m.islnk() for m in members)
 t.extractall(stage,members=members,filter='data')
n=0
for row in json.loads((p/'source-baseline.json').read_text()):
 rel=Path(row['path']).relative_to('/Users/t')
 if any(x in excluded for x in rel.parts):continue
 q=stage/rel;assert hashlib.sha256(q.read_bytes()).hexdigest()==row['sha256'];n+=1
mapping={'dev/skycom':'skycom'}
out.mkdir();links=[]
for old,label in mapping.items():
 deck=out/label;(stage/old).rename(deck)
 for q in list(deck.rglob('*')):
  if not q.is_file() or '.git' in q.relative_to(deck).parts:continue
  name=q.name
  if name in {'.env','.npmrc','user_info.txt'} or (name.startswith('.env.') and not any(x in name for x in ['example','sample','template'])) or q.suffix in {'.pem','.key'}:
   rel=q.relative_to(deck);dest=p/label/rel;dest.parent.mkdir(parents=True,exist_ok=True);assert not dest.exists();q.rename(dest);q.symlink_to(os.path.relpath(dest,q.parent));links.append(str(q.relative_to(root)))

r={'result':'PASS','verified_files':n,'projects':mapping,'canonical_private_consumers':links,'original_git':'Original Skycom Git and unfinished source/evidence retained; wrapper is new commissioning history','excluded_from_active_only':sorted(excluded),'original_environments':'complete raw archive retained'}
(root/'.starship/runtime').mkdir(exist_ok=True);(root/'.starship/runtime/recovery.json').write_text(json.dumps(r,indent=2));print(json.dumps({'result':'PASS','verified_files':n,'projects':len(mapping),'private_consumers':len(links)}))

with tarfile.open(p/'config-originals.tar') as t:t.extractall(p/'configuration',filter='data')
for name,digest in json.loads((p/'config-baseline.json').read_text()).items():assert hashlib.sha256((p/'configuration/skycom'/name).read_bytes()).hexdigest()==digest
home=root/'.starship/runtime/home';(home/'.config').mkdir(parents=True,exist_ok=True);(home/'.config/skycom').symlink_to(os.path.relpath(p/'configuration/skycom',home/'.config'))
print('Canonical Skycom configuration recovered; ship HOME consumer linked; no activation')
