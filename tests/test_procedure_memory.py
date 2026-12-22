import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from skycom.procedure_memory import bound_summary
from skycom.procedures import CATALOG,select

class BoundMemoryTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
  self.key='gmail-search-v1';self.procedure=CATALOG[self.key]
  self.params={'profile':'Travis','account':'owner@example.test','query':'private topic','output_path':'/private/results'}
 def row(self,name,**kw):
  row=dict(procedure=self.key,version=self.procedure['version'],parameters=self.params,source_fingerprint='current',status='passed',verified=True);row.update(kw)
  (self.root/name).write_text(json.dumps(row))
 def test_other_bindings_and_old_source_do_not_become_current_success(self):
  self.row('exact.json');self.row('other-account.json',parameters=dict(self.params,account='other@example.test'));self.row('old.json',source_fingerprint='old')
  self.row('missing.json',parameters=None)
  with patch('skycom.procedure_memory.fingerprint',return_value='current'):summary=bound_summary(self.procedure,self.params,self.root)
  self.assertEqual(summary['current_passes'],1);self.assertEqual(summary['historical_passes'],2)
  for private in self.params.values():self.assertNotIn(private,json.dumps(summary))
 def test_only_fixed_failure_stages_leave_receipts(self):
  self.row('failed.json',status='executor_error',verified=False,failure_stage='private error text')
  with patch('skycom.procedure_memory.fingerprint',return_value='current'):summary=bound_summary(self.procedure,self.params,self.root)
  self.assertEqual(summary['failure_stages'],{'unclassified':1});self.assertNotIn('private error',json.dumps(summary))
 def test_routing_receives_scoped_memory_without_prepared_contents(self):
  observed=[]
  def choose(rows,goal,**kw):
   observed.append(rows)
   return 'CLICK:gmail-search-v1'
  with patch('skycom.procedure_memory.fingerprint',return_value='current'):
   self.row('pass.json')
   select(dict.fromkeys(self.procedure['requires'],True),SimpleNamespace(select=choose),'Search the prepared Gmail query',allowed_ids=[self.key],root=self.root,parameters={self.key:self.params})
  encoded=json.dumps(observed[-1]);self.assertIn('Exact-binding memory',encoded);self.assertIn('current_passes',encoded)
  self.assertNotIn(self.params['query'],encoded);self.assertNotIn(self.params['output_path'],encoded)
