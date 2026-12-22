"""Run bounded automatic learning episodes; each reads prior rejected feedback.

Stop between episodes at the time/round bound or on a crash. Never interrupt
an app action merely because the observation timeout elapsed.
"""
import argparse,json,subprocess,sys,time
from pathlib import Path
from skycom.terminal_intent import ROOT,write

def main():
 p=argparse.ArgumentParser();p.add_argument('--rounds',type=int,default=2);p.add_argument('--minutes',type=float,default=10);p.add_argument('--profile',default='winnow');p.add_argument('--directory',default=str(Path.home()));p.add_argument('--endpoint');p.add_argument('--model');p.add_argument('--apps',nargs='+',choices=['cmux','ghostty','terminal'],default=['cmux','ghostty','terminal']);p.add_argument('--model-timeout',type=float,default=35);a=p.parse_args()
 if not 1<=a.rounds<=10 or a.minutes<=0:p.error('rounds must be 1..10 and minutes positive')
 start=time.monotonic();root=ROOT/'series'/str(time.time_ns());root.mkdir(parents=True)
 report={'status':'running','profile':a.profile,'rounds':[],'time_limit_minutes':a.minutes};write(root/'report.json',report);print(root,flush=True)
 for number in range(1,a.rounds+1):
  if time.monotonic()-start>=a.minutes*60:break
  log=root/f'round-{number}.log'
  with log.open('w') as output:
   command=[sys.executable,str(Path(__file__).with_name('terminal_learning_loop.py')),'--profile',a.profile,'--directory',a.directory,'--model-timeout',str(a.model_timeout),'--apps',*a.apps]
   if a.endpoint:command+=['--endpoint',a.endpoint]
   if a.model:command+=['--model',a.model]
   process=subprocess.Popen(command,stdout=output,stderr=subprocess.STDOUT)
   report['active_pid']=process.pid;write(root/'report.json',report);code=process.wait()
  report['rounds'].append({'number':number,'exit_code':code,'log':str(log)});report.pop('active_pid',None);write(root/'report.json',report)
  print(f'Round {number} exited {code}',flush=True)
  if code:break
 report.update(status='finished',seconds=time.monotonic()-start);write(root/'report.json',report)
if __name__=='__main__':main()
