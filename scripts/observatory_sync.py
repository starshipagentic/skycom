"""Publish changed benchmark receipts; retry failures and report connection freshness."""
import argparse,fcntl,json,os,time,urllib.request,urllib.error,hashlib
from pathlib import Path
from export_public_observatory import build,ROOT
STATE=Path.home()/'.local/state/skycom/observatory-publisher'
URL='https://skycom-observatory.fly.dev/api/publish'
def fingerprint():
 roots=[ROOT/'evidence',ROOT/'LABS',ROOT.parent/'skycom-labs',Path.home()/'.local/state/skycom']
 rows=[]
 for root in roots:
  if not root.exists():continue
  for p in root.rglob('*.json'):
   if STATE in p.parents:continue
   try:s=p.stat();rows.append((str(p),s.st_mtime_ns,s.st_size))
   except FileNotFoundError:pass
 return hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest()
def post(data):
 token=(STATE/'token').read_text().strip()
 req=urllib.request.Request(URL,data=json.dumps(data,separators=(',',':')).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+token},method='POST')
 with urllib.request.urlopen(req,timeout=45) as response:return json.load(response)
def run(once=False):
 STATE.mkdir(parents=True,exist_ok=True)
 lock=open(STATE/'lock','w')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:raise SystemExit('Publisher already running')
 previous=None;revision=None;heartbeat=0
 while True:
  try:
   current=fingerprint()
   if current!=previous:
    data=build()
    if fingerprint()!=current:raise RuntimeError('Receipts changed during export; retry')
    accepted=post(data)
    if accepted['accepted']!=data['revision']:raise RuntimeError('Receipt mismatch')
    dest=ROOT/'sites/skycom-observatory/dist/data/stats.json';tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(data,separators=(',',':')));tmp.replace(dest)
    previous=current;revision=data['revision'];heartbeat=time.monotonic()
    (STATE/'status.json').write_text(json.dumps({'revision':revision,'published_at':data['updated'],'status':'published'}))
    print('Published revision '+revision[:12],flush=True)
   elif time.monotonic()-heartbeat>=60:
    try:post({'heartbeat':True,'revision':revision})
    except urllib.error.HTTPError as e:
     if e.code==409:previous=None
     else:raise
    heartbeat=time.monotonic()
   if once:return
  except Exception as e:
   (STATE/'status.json').write_text(json.dumps({'status':'retrying','error_type':type(e).__name__}))
   print('Publication retry: '+type(e).__name__,flush=True)
   if once:raise
  time.sleep(15)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--once',action='store_true');args=p.parse_args();run(args.once)
