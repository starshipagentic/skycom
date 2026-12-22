import json,tempfile,time,unittest
from pathlib import Path
from contextlib import nullcontext
from unittest.mock import patch
from skycom import live_learning as live

class LifecycleTests(unittest.TestCase):
 def run_fixture(self,adapter,seconds):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);request={'directory':tmp,'adapter':'fixture','cell':'test','profile':'test','case':{},'instruction':'','source_fingerprint':'fixture','cfg':{},'seconds':seconds}
   (p/'request.json').write_text(json.dumps(request))
   with patch.dict(live.ADAPTERS,{'fixture':adapter}),patch('skycom.desktop_lease.acquire',return_value=nullcontext()):live.worker(str(p/'request.json'))
   return json.loads((p/'result.json').read_text())
 def test_real_alarm_stops_fixture_and_cleans_up(self):
  calls=[]
  class Adapter:
   def prepare(self,*args):time.sleep(5)
   def execute(self,*args):calls.append('executed')
   def clean_up(self):calls.append('cleaned')
  start=time.monotonic();row=self.run_fixture(Adapter,.03)
  self.assertLess(time.monotonic()-start,1)
  self.assertEqual(row['status'],'timeout');self.assertEqual(calls,['cleaned']);self.assertFalse(row['passed'])
 def test_fixture_failure_is_blocked_not_a_controller_success(self):
  calls=[]
  class Adapter:
   def prepare(self,*args):raise RuntimeError('Fixture focus unavailable')
   def execute(self,*args):calls.append('executed')
   def clean_up(self):pass
  row=self.run_fixture(Adapter,1)
  self.assertEqual(row['status'],'blocked');self.assertEqual(calls,[]);self.assertNotIn('complete',row)
 def test_cutoff_does_not_dispatch_worker(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(live.subprocess,'Popen') as start:
   row=live.run_trial(Path(tmp),'test','fixture',{}, {},'',time.time()-1)
  start.assert_not_called();self.assertEqual(row['status'],'not_run')
