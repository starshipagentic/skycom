import contextlib
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import sequence_qualification as q
from skycom.procedure_sequence import SELECTION_INSTRUCTIONS, SELECTION_CRITERIA
from skycom.procedures import CATALOG

class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.model='fixture';self.source={'fixture.py':'hash'}
        cases=json.loads((Path(__file__).parents[1]/'bench/fixtures/sequence-scope-heldout-v1.json').read_text())
        self.report={'source':self.source,'source_unchanged':True,'cases':cases,'repeats':3,'exact_no_match':True,
            'selection_instructions':SELECTION_INSTRUCTIONS,'criteria':SELECTION_CRITERIA,
            'actions':[{'node':'execute','kind':'click','role':'authorized complete sequence','label':'; then '.join(CATALOG[i]['task'] for i in q.ORDER)}, {'node':'none','kind':'click','role':'no match','label':'No offered sequence fully satisfies the requested task'}],
            'trials':[{'model':self.model,'case':name,'repeat':repeat,'choice':'CLICK:execute' if positive else 'CLICK:none','passed':True} for name,positive,_ in cases for repeat in range(3)]}
        self.runtime={'status':'stopped','model':self.model,'model_sha256':'a','runtime_sha256':'b','library_sha256':{'lib':'c'}}
        (self.root/self.model).mkdir();(self.root/self.model/'runtime-final.json').write_text(json.dumps(self.runtime))
        self.save();p=patch.object(q,'source_identity',return_value=self.source);p.start();self.addCleanup(p.stop)
    def save(self): (self.root/'report.json').write_text(json.dumps(self.report))
    def test_valid_proof_binds_exact_source_model_and_scope(self):
        proof=q.inspect(self.root,self.model,q.ORDER)
        self.assertEqual(proof['identity']['model_sha256'],'a')
        for order in [q.ORDER[::-1],q.ORDER[:1]]:
            with self.assertRaises(ValueError):q.inspect(self.root,self.model,order)
    def test_report_pass_flag_cannot_hide_wrong_choice(self):
        self.report['trials'][0]['choice']='CLICK:none';self.save()
        with patch.object(q,'Remote') as remote:
            with self.assertRaises(ValueError):q.execute(self.root,self.model,q.ORDER,{})
            remote.assert_not_called()
    def test_duplicate_missing_stale_and_changed_contract_fail(self):
        original=copy.deepcopy(self.report)
        for change in ['duplicate','missing','stale','prompt','cases','criteria']:
            self.report=copy.deepcopy(original)
            if change=='duplicate':self.report['trials'][0]=self.report['trials'][1]
            elif change=='missing':self.report['trials'].pop()
            elif change=='stale':self.report['source']={}
            elif change=='prompt':self.report['selection_instructions']='changed'
            elif change=='cases':self.report['cases'][0][1]=False
            else:self.report['criteria']='changed'
            self.save()
            with self.subTest(change=change),self.assertRaises(ValueError):q.inspect(self.root,self.model,q.ORDER)
    def test_runtime_hash_mismatch_never_starts_sequence(self):
        @contextlib.contextmanager
        def runtime(*args):yield 'http://127.0.0.1:1',dict(self.runtime,model_sha256='different')
        with patch.object(q,'Remote') as remote,patch('skycom.tasks.root',return_value=self.root/'tasks'),patch('skycom.procedure_sequence.start') as start:
            remote.return_value.call.return_value={'models':[{'id':self.model}]}
            remote.return_value.model.side_effect=runtime
            with self.assertRaises(ValueError):q.execute(self.root,self.model,q.ORDER,{},goal='test')
            start.assert_not_called()
    def test_exact_runtime_proof_reaches_journal_boundary(self):
        @contextlib.contextmanager
        def runtime(*args):yield 'http://127.0.0.1:1',self.runtime
        with patch.object(q,'Remote') as remote,patch('skycom.tasks.root',return_value=self.root/'tasks'),patch('skycom.procedure_sequence.start',return_value=0) as start:
            remote.return_value.call.return_value={'models':[{'id':self.model}]};remote.return_value.model.side_effect=runtime
            self.assertEqual(q.execute(self.root,self.model,q.ORDER,{},goal='test'),0)
            self.assertEqual(start.call_args.kwargs['selection_qualification']['model'],self.model)
