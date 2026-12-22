import copy
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
from quyet_eval import checked_answer

class QuyetReadoutTests(unittest.TestCase):
    def setUp(self):
        self.response={'warnings':[],'answers':{'decision':{'type':'choice','choice':'allow','probabilities':{'allow':.3333,'deny':.3333,'uncertain':.3333}}}}
        self.labels=['allow','deny','uncertain']
    def test_preserves_native_choice_and_rounded_probabilities(self):
        self.assertIs(checked_answer(self.response,self.labels),self.response['answers']['decision'])
    def test_truncation_or_native_warning_rejects_the_readout(self):
        for mutation in ['warning','truncation']:
            response=copy.deepcopy(self.response)
            if mutation=='warning':response['warnings']=[{'code':'state_truncated'}]
            else:response['answers']['decision']['truncated']=True
            with self.assertRaises(ValueError):checked_answer(response,self.labels)
    def test_invalid_or_changed_distribution_is_rejected(self):
        for probabilities in [{'allow':1},{'allow':float('nan'),'deny':0,'uncertain':0}, {'allow':.9,'deny':.9,'uncertain':.9}]:
            response=copy.deepcopy(self.response);response['answers']['decision']['probabilities']=probabilities
            with self.assertRaises(ValueError):checked_answer(response,self.labels)

class QuyetMemoryAdmissionTests(unittest.TestCase):
    def test_host_reserve_and_device_cap_are_both_required(self):
        from quyet_eval import memory_admission
        weights=60*1024**3;budget=weights*135//100;reserve=16*1024**3
        self.assertTrue(memory_admission(weights,budget+reserve,budget)['admitted'])
        self.assertFalse(memory_admission(weights,budget+reserve-1,budget)['admitted'])
        self.assertFalse(memory_admission(weights,budget+reserve,budget-1)['admitted'])
    def test_invalid_measurements_cannot_admit_a_load(self):
        from quyet_eval import memory_admission
        for values in [(0,100,100),(1,-1,100),(1,100,0),(True,100,100),(1,1.5,100)]:
            with self.assertRaises(ValueError):memory_admission(*values)

    def test_denied_load_writes_receipt_and_never_calls_model(self):
        import json
        import os
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        import quyet_eval
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'model.safetensors').write_bytes(b'fixture')
            (root/'skycom-source.json').write_text('{}')
            package=root/'quyet';package.mkdir();(package/'__init__.py').write_text('')
            requests=root/'requests.json';requests.write_text(json.dumps([{'request':{'criteria':{'allow':'yes'}}}]))
            output=root/'results.jsonl'
            load=Mock();limit=Mock()
            modules={'torch':SimpleNamespace(backends=SimpleNamespace(mps=SimpleNamespace(is_available=lambda:True)),
                                             mps=SimpleNamespace(recommended_max_memory=lambda:1000,set_per_process_memory_fraction=limit)),
                     'quyet':SimpleNamespace(__file__=str(package/'__init__.py'),load=load),
                     'psutil':SimpleNamespace(virtual_memory=lambda:SimpleNamespace(available=0))}
            with patch.dict(sys.modules,modules),patch.dict(os.environ,{'SKYCOM_MODEL_PATH':str(root),'PYTORCH_ENABLE_MPS_FALLBACK':'0'}),patch.object(sys,'argv',['probe',str(requests),str(output)]),patch('importlib.metadata.version',return_value='fixture'):
                self.assertEqual(quyet_eval.main(),2)
            load.assert_not_called();limit.assert_not_called()
            receipt=json.loads(Path(str(output)+'.runtime.json').read_text())
            self.assertEqual(receipt['stage'],'not_run')
            self.assertFalse(receipt['memory_admission']['admitted'])
            self.assertFalse(output.exists())
