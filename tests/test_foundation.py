import copy
import json
import tempfile
import threading
import unittest
from pathlib import Path
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError
from skycom.foundation import normalized,filters,grade,snapshot,discover,maintenance
from skycom.foundation_catalog import ASPECTS,catalog
from skycom.observatory import handler

class FoundationTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
  self.config={'id':'model-config','model':'example','cohort':'cohort','role':'executor','recorded_at':'2026-10-12T00:00:00Z','source':'source','historical':False}
 def tearDown(self):self.temp.cleanup()
 def attempt(self,**kw):
  return normalized(dict(task='profiles.travis',aspect='execute',variant='standard',trial=1,status='passed',configuration='model-config',cohort='cohort',evidence='receipt',independently_verified=True,**kw))
 def envelope(self,rows,folder='cohort',**kw):
  path=self.root/folder;path.mkdir(exist_ok=True)
  value=dict(edition='foundation-1',closed=True,configuration=self.config,cohort='cohort',recorded_at='2026-10-12T00:00:00Z',attempts=rows);value.update(kw)
  (path/'foundation.json').write_text(json.dumps(value))
 def test_all_required_areas_exist_without_evidence(self):
  s=snapshot(self.root,maintenance_root=self.root)
  self.assertEqual(len(s['catalog']),9);self.assertEqual(len(s['empty']['areas']),9)
  self.assertEqual(s['empty']['score'],0);self.assertEqual(s['configurations'],[])
 def test_missing_slots_reduce_score_not_become_failure(self):
  a,w=filters(['profiles'],'execute');g=grade(self.config,[self.attempt()],a,w)
  self.assertAlmostEqual(g['score'],100/24)
  cell=g['areas'][0]['tasks'][0]['aspects']['execute']
  self.assertEqual((cell['passed'],cell['tested'],cell['untested']),(1,1,5))
  self.assertEqual(g['areas'][0]['cells']['choose']['score'],0)
 def test_equal_task_and_area_weighting(self):
  rows=[]
  for a in catalog():
   for task in a['tasks']:
    for aspect in ASPECTS:
     for variant in ('standard','challenge'):
      for trial in (1,2,3):
       r=dict(self.attempt(),task=task['id'],aspect=aspect,variant=variant,trial=trial)
       if a['id']=='profiles':rows.append(r)
  areas,w=filters();self.assertAlmostEqual(grade(self.config,rows,areas,w)['score'],100/9)
  areas,w=filters(['profiles']);self.assertEqual(grade(self.config,rows,areas,w)['score'],100)
 def test_duplicate_is_not_an_extra_pass_and_conflict_is_invalid(self):
  row=self.attempt();a,w=filters(['profiles'],'execute')
  one=grade(self.config,[row],a,w);two=grade(self.config,[row,row],a,w)
  self.assertEqual(one,two)
  g=grade(self.config,[row,dict(row,status='failed')],a,w)
  self.assertEqual(g['score'],0);self.assertEqual(g['areas'][0]['cells']['execute']['invalid'],1)
 def test_reject_invalid_weights_and_areas(self):
  for weights in ([],[1],[1,1,1,1],[0,0,0],[-1,1,1],[float('nan'),1,1],[float('inf'),1,1]):
   with self.assertRaises(ValueError):filters(weights=weights)
  with self.assertRaises(ValueError):filters([])
  with self.assertRaises(ValueError):filters(['unknown'])
 def test_pass_requires_independent_verification(self):
  with self.assertRaises(ValueError):normalized(dict(self.attempt(),independently_verified=False))
 def test_private_fields_and_invalid_numbers_are_not_projected(self):
  row=self.attempt(password='secret-sentinel',parameters={'body':'secret-sentinel'},seconds=float('nan'))
  self.assertNotIn('secret-sentinel',json.dumps(row));self.assertIsNone(row['seconds'])
 def test_newest_closed_cohort_wins_not_best_score(self):
  self.envelope([self.attempt()])
  self.envelope([dict(self.attempt(),status='failed')],folder='new',cohort='new',recorded_at='2026-10-13T00:00:00Z')
  self.envelope([self.attempt()],folder='open',cohort='open',recorded_at='2026-10-14T00:00:00Z',closed=False)
  s=snapshot(self.root,maintenance_root=self.root)
  self.assertEqual(s['configurations'][0]['cohort'],'new');self.assertEqual(s['configurations'][0]['score'],0)
 def test_direct_baseline_not_ranked(self):
  self.config['role']='direct';self.envelope([self.attempt()])
  s=snapshot(self.root,maintenance_root=self.root)
  self.assertEqual(s['configurations'],[]);self.assertEqual(len(s['baselines']),1)
 def test_maintenance_is_unattributed_revalidation(self):
  raw={'id':'cycle','started_at_ns':1,'status':'healthy','secret':'secret-sentinel','procedures':[{'procedure':'keychain-disposable-roundtrip-v1','status':'admitted','parameters':{'password':'secret-sentinel'},'qualification_id':'receipt'}]}
  (self.root/'maintenance.json').write_text(json.dumps(raw))
  event=maintenance(self.root)[0]
  self.assertIsNone(event['model']);self.assertFalse(event['automatic_learning'])
  self.assertNotIn('secret-sentinel',json.dumps(event))
 def test_recent_trials_include_interrupted_cohort_without_admission(self):
  from skycom.foundation import recent_trials
  folder=self.root/'foundation-auth-repeat-20261012-a'/'attempts'
  for i,status in enumerate(['passed','harness_error','unlock_input_required','interrupted']):
   path=folder/str(i);path.mkdir(parents=True)
   (path/'result.json').write_text(json.dumps({'model':'example','case':'mac-auth-fresh','status':status,'verified':status=='passed','total_seconds':2,'password':'private-sentinel'}))
  rows=recent_trials(self.root);self.assertEqual(len(rows),1)
  row=rows[0];self.assertEqual((row['passed'],row['tested'],row['blocked'],row['interrupted']),(1,2,1,1))
  self.assertEqual(row['score'],50);self.assertNotIn('private-sentinel',json.dumps(rows))
  self.assertEqual(discover(self.root)[0],[])
 def test_api_uses_same_grader_and_static_allowlist(self):
  self.envelope([self.attempt()]);server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.root,foundation_root=self.root,maintenance_root=self.root))
  worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  base='http://127.0.0.1:'+str(server.server_port)
  try:
   with urlopen(base+'/api/foundation?areas=profiles&aspect=execute') as response:body=json.load(response)
   self.assertEqual(body['configurations'][0]['score'],snapshot(self.root,areas=['profiles'],aspect='execute',maintenance_root=self.root)['configurations'][0]['score'])
   with urlopen(base+'/') as response:self.assertIn(b'SKYCOM',response.read())
   for path,code in [('/cohort/foundation.json',404),('/api/foundation?weights=1,2,3,4',400),('/api/foundation?areas=bad',400)]:
    with self.assertRaises(HTTPError) as error:urlopen(base+path)
    self.assertEqual(error.exception.code,code)
  finally:server.shutdown();server.server_close();worker.join()

if __name__=='__main__':unittest.main()

class RankingEvidenceTests(FoundationTests):
 def test_unmeasured_choice_has_no_winner_rank(self):
  self.envelope([self.attempt()])
  row=snapshot(self.root,aspect='choose')['configurations'][0]
  self.assertEqual(row['coverage'],0)
  self.assertIsNone(row['rank'])
  self.assertEqual(row['ranking_status'],'unmeasured')
 def test_partial_execution_has_no_winner_rank(self):
  self.envelope([self.attempt()])
  row=snapshot(self.root,aspect='execute')['configurations'][0]
  self.assertGreater(row['score'],0)
  self.assertIsNone(row['rank'])
  self.assertEqual(row['ranking_status'],'partial')
