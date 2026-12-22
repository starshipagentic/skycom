import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from skycom.native_json_decision import configuration,choose


class NativeJsonDecisionTests(unittest.TestCase):
    def test_uses_inherited_model_and_never_cloud(self):
        cfg={'compute_provider':'ollama','compute_model':'test-model','compute_endpoint':'http://127.0.0.1:1234'}
        with patch.dict('os.environ',{'SKYCOM_TOOL_CONFIG':json.dumps(cfg)}):
            self.assertEqual(configuration()['compute_model'],'test-model')
        with patch.dict('os.environ',{'SKYCOM_TOOL_CONFIG':'{"compute_provider":"cloud"}'}):
            with self.assertRaises(ValueError):configuration()

    def test_only_offered_actions_are_admitted(self):
        row=SimpleNamespace(handle='r1',label='Appearance',operations=['CLICK'])
        table=SimpleNamespace(elements=[row])
        choice,target=choose(table,'Appearance',None,{},chat=lambda *_:'{"choice":"CLICK:r1"}')
        self.assertEqual(choice,'CLICK:r1');self.assertIs(target,row)
        self.assertEqual(choose(table,'Missing',None,{},chat=lambda *_:'{"choice":"BLOCKED"}'),('BLOCKED',None))
        for value in ('CLICK:r99','TYPE_TEXT:r1','DONE'):
            with self.assertRaises(ValueError):choose(table,'Appearance',None,{},chat=lambda *_:json.dumps({'choice':value}))
