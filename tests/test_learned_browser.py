import copy,json,tempfile,unittest
from pathlib import Path
from skycom.learned_browser import select,digest,guidance

class LearnedBrowser(unittest.TestCase):
    def test_unqualified_or_wrong_model_never_calls_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'registry.json'
            path.write_text(json.dumps({'recipes':{'draft':{'enabled':False,'models':['m']}}}))
            self.assertIsNone(select('task',{}, {'compute_model':'m','compute_provider':'ollama'},lambda *_:self.fail('called'),path))
            path.write_text(json.dumps({'recipes':{'draft':{'enabled':True,'models':['other']}}}))
            self.assertIsNone(select('task',{}, {'compute_model':'m','compute_provider':'ollama'},lambda *_:self.fail('called'),path))
    def test_exact_artifact_and_default_selection(self):
        strategy={'instruction':'Model-authored policy','runtime':{'enable_thinking':'off','response_tokens':1024}}
        entry={'enabled':True,'models':['m'],'strategy':strategy,'strategy_hash':digest(strategy),'description':'draft save and reopen','evidence':'test-evidence'}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'registry.json';path.write_text(json.dumps({'recipes':{'draft':entry}}))
            result=select('save draft',{}, {'compute_model':'m','compute_provider':'ollama'},lambda *_:'{"recipe":"draft"}',path)
            self.assertEqual(result['strategy'],strategy);self.assertIn('schema',guidance(result))
            self.assertIsNone(select('cancel',{}, {'compute_model':'m','compute_provider':'ollama'},lambda *_:'{"recipe":"default"}',path))
            altered=copy.deepcopy(entry);altered['strategy']['instruction']='changed';path.write_text(json.dumps({'recipes':{'draft':altered}}))
            self.assertRaises(ValueError,select,'task',{}, {'compute_model':'m','compute_provider':'ollama'},lambda *_:'{"recipe":"draft"}',path)
    def test_scoped_read_omission_keeps_finish_and_default_read(self):
        from skycom.structured import action_schema
        obs={'actions':[]}
        def ops(cfg):return [v['properties']['op']['enum'][0] for v in action_schema(obs,cfg)['anyOf']]
        self.assertIn('read',ops({}))
        self.assertNotIn('read',ops({'_learned_omit_read':True}))
        self.assertIn('finish',ops({'_learned_omit_read':True}))
