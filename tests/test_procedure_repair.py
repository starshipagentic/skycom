import json
import tempfile
import unittest
from pathlib import Path
from skycom.procedure_history import fingerprint
from skycom.procedure_repair import case,queue
from skycom.procedures import CATALOG


class RepairQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)/'receipts';self.root.mkdir()
        self.procedure=CATALOG['gmail-unsent-draft-v1']
    def tearDown(self):self.temp.cleanup()
    def receipt(self,index,status,current=True):
        row={'procedure':self.procedure['id'],'version':self.procedure['version'],
             'source_fingerprint':fingerprint(self.procedure) if current else 'old',
             'started_at_ns':index,'status':status,'verified':status=='passed',
             'failure_stage':'fill_body','private_body':'PRIVATE_SENTINEL'}
        (self.root/f'{index}.json').write_text(json.dumps(row))
    def test_failure_becomes_deduplicated_case_without_private_payload(self):
        self.receipt(1,'executor_error');self.receipt(2,'executor_error')
        rows=queue(self.root);self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['reason'],'latest_execution_failed')
        self.assertEqual(rows[0]['failure_stages'],{'fill_body':2})
        self.assertFalse(rows[0]['automatic_execution'])
        self.assertEqual(rows[0]['required_outcome_checks'],self.procedure['success'])
        self.assertNotIn('PRIVATE_SENTINEL',json.dumps(rows))
        self.assertEqual(rows[0]['case_id'],queue(self.root)[0]['case_id'])
    def test_later_pass_resolves_nonquarantined_failure_but_keeps_receipt(self):
        self.receipt(1,'failed');self.receipt(2,'passed')
        self.assertEqual(queue(self.root),[]);self.assertTrue((self.root/'1.json').exists())
    def test_old_failures_do_not_imply_current_failure_but_quarantine_persists(self):
        self.receipt(1,'failed',False);self.assertIsNone(case(self.procedure,self.root))
        self.receipt(2,'failed',False);self.receipt(3,'failed',False);self.receipt(4,'passed')
        self.assertEqual(case(self.procedure,self.root)['reason'],'quarantined')
    def test_interrupted_execution_requires_reconciliation_not_replay(self):
        self.receipt(1,'started');result=case(self.procedure,self.root)
        self.assertEqual(result['reason'],'interrupted_execution')
        self.assertIn('before considering another dispatch',result['next_steps'][0])

    def test_latest_current_source_maintenance_failure_enters_queue(self):
        folder=self.root.parent/'maintenance';folder.mkdir()
        report={'started_at_ns':1,'procedures':[{'procedure':self.procedure['id'],'status':'repair_required','source_fingerprint':fingerprint(self.procedure),'private':'PRIVATE_SENTINEL'}]}
        (folder/'first.json').write_text(json.dumps(report))
        rows=queue(self.root);self.assertEqual(rows[0]['reason'],'qualification_failed')
        self.assertNotIn('PRIVATE_SENTINEL',json.dumps(rows))
        report['started_at_ns']=2;report['procedures'][0]['status']='admitted'
        (folder/'second.json').write_text(json.dumps(report))
        self.assertEqual(queue(self.root),[])
