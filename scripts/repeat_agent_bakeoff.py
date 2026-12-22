"""Repeat a recorded initial matrix with recovery metrics and a desktop deadline.

Uses the live_learning adapter installed in this checkout. Never changes model
instructions, completion checks or promotes a candidate. Existing receipts stay intact.
"""
import argparse,json,time
from pathlib import Path
from datetime import datetime
from skycom import cli
from skycom.live_learning import run_trial
from skycom.self_improve import fingerprint,write
from skycom.agent_metrics import project

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--profiles',nargs='+',default=['winnow','qwen36'])
    parser.add_argument('--minutes',type=float,default=17)
    args=parser.parse_args()
    if not 0<args.minutes<=19:parser.error('minutes must be between 0 and 19')
    old=json.loads(args.source.read_text())
    # Initial matrix is explicitly bounded by the first twenty recorded trials.
    selected=[t for t in old['trials'][:20] if t['profile'] in args.profiles]
    missing=set(args.profiles)-{t['profile'] for t in selected}
    if missing:parser.error('No initial trials for profiles: '+', '.join(sorted(missing)))
    started=time.time();root=Path.home()/'.local/state/skycom/improvement/live'/datetime.now().strftime('%Y%m%d-%H%M%S')
    root.mkdir(parents=True);source=fingerprint()
    report={'id':root.name,'status':'running','started':started,'desktop_cutoff':started+args.minutes*60,'source_fingerprint':source,'source_report':str(args.source.resolve()),'scope':'Calculator repeat; unchanged candidate instructions and completion oracle; no promotion','provenance':'Same initial matrix and order as source report; fresh native application trials','trials':[],'revisions':[]}
    write(root/'report.json',report);print(root,flush=True)
    for trial in selected:
        if fingerprint()!=source:raise RuntimeError('Controller source changed during rerun')
        cfg=cli.load_cfg(Path.home()/'.config/skycom/profiles'/(trial['profile']+'.toml'))
        row=run_trial(root,trial['cell'],trial['profile'],trial['case'],cfg,trial.get('instruction',''),report['desktop_cutoff'])
        report['trials'].append(row);write(root/'report.json',report)
        write(root/'metrics.json',project(report))
        print(json.dumps({k:row.get(k) for k in ('profile','cell','status','choose','execute','complete','metrics','reason')}),flush=True)
    report.update(status='finished',elapsed_seconds=time.time()-started)
    write(root/'report.json',report);write(root/'metrics.json',project(report))
    print('FINISHED '+str(root),flush=True)

if __name__=='__main__':main()
