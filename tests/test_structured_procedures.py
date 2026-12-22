import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import structured, tasks
from skycom.procedures import CATALOG
from test_structured import CFG, SPEC, Bridge

class MixedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name)
        env=patch.dict(os.environ,SKYCOM_STATE_DIR=str(root));env.start();self.addCleanup(env.stop)
        receipts=root/'receipts';receipts.mkdir()
        rp=patch('skycom.structured_procedures.root_path',return_value=receipts);rp.start();self.addCleanup(rp.stop)
        ep=patch('skycom.procedures.root_path',return_value=receipts);ep.start();self.addCleanup(ep.stop)
        self.key='keychain-disposable-roundtrip-v1'
        self.checks=dict.fromkeys(CATALOG[self.key]['success'],True)

    def model(self,cfg,messages):
        if len(messages)==1:return json.dumps({'requirements':['Save browser form','Test Keychain']})
        state=json.loads(messages[-1]['content'])
        obs=state['observation']
        if self.key not in obs.get('native_procedures_verified',[]):return json.dumps({'op':'procedure','value':self.key})
        return json.dumps({'op':'click','ref':'r0'})

    def test_one_task_native_and_browser_verified(self):
        bridge=Bridge()
        with patch('skycom.native_keychain.roundtrip',return_value=self.checks) as native:
            code=structured.start('Test Keychain and save',dict(CFG,required_procedures=[self.key]),5,SPEC,bridge,self.model)
            self.assertEqual(code,0);self.assertEqual(native.call_count,1);self.assertEqual(bridge.writes,1)
            ident=next(tasks.root().iterdir()).name
            self.assertEqual(structured.resume(ident,5,bridge,self.model),0)
            self.assertEqual(native.call_count,1);self.assertEqual(bridge.writes,1)

    def test_browser_pass_alone_cannot_skip_native_requirement(self):
        bridge=Bridge();bridge.saved=True
        with patch('skycom.native_keychain.roundtrip',return_value=self.checks) as native:
            self.assertEqual(structured.start('Test Keychain',dict(CFG,required_procedures=[self.key]),1,SPEC,bridge,self.model),0)
            self.assertEqual(native.call_count,1)

    def test_browser_only_scope_refuses_native_model_action(self):
        with patch('skycom.native_keychain.roundtrip') as native:
            self.assertEqual(structured.start('Save',CFG,3,SPEC,Bridge(),self.model),1)
            native.assert_not_called()

    def test_native_interruption_does_not_repeat_on_resume(self):
        with patch('skycom.native_keychain.roundtrip',side_effect=KeyboardInterrupt) as native:
            bridge=Bridge()
            self.assertEqual(structured.start('Test Keychain and save',dict(CFG,required_procedures=[self.key]),3,SPEC,bridge,self.model),1)
            ident=next(tasks.root().iterdir()).name
            self.assertEqual(structured.resume(ident,3,bridge,self.model),1)
            self.assertEqual(native.call_count,1);self.assertEqual(bridge.writes,0)

    def test_profile_parameter_is_frozen_and_passed_to_registered_executor(self):
        self.key='chrome-profile-select-v1'
        cfg=dict(CFG,required_procedures=[self.key],procedure_parameters={self.key:{'profile':'Example Profile'}})
        with patch('skycom.native_chrome_profile.select',return_value={'profile_verified':True,'visible_window_verified':True,'existing_tabs_windows_preserved':True}) as native:
            self.assertEqual(structured.start('Select Example Profile and save',cfg,3,SPEC,Bridge(),self.model),0)
            native.assert_called_once_with('Example Profile')

    def test_profile_scope_requires_explicit_parameter(self):
        with self.assertRaises(ValueError):
            structured.start('Choose a profile',dict(CFG,required_procedures=['chrome-profile-select-v1']),3,SPEC,Bridge(),self.model)

    def test_mixed_qualified_requirement_blocks_unadmitted_native_action(self):
        with patch('skycom.procedure_qualification.status',return_value={'qualified':False}), patch('skycom.native_keychain.roundtrip') as native:
            self.assertEqual(structured.start('Test Keychain then save',dict(CFG,required_procedures=[self.key],qualified_procedures=True),3,SPEC,Bridge(),self.model),1)
            native.assert_not_called()

    def test_mixed_profile_admission_checks_exact_bound_parameter(self):
        self.key='chrome-profile-select-v1'
        cfg=dict(CFG,required_procedures=[self.key],procedure_parameters={self.key:{'profile':'Other Profile'}},qualified_procedures=True)
        def admission(procedure,*,parameters=None):return {'qualified':parameters=={'profile':'Admitted Profile'}}
        with patch('skycom.procedure_qualification.status',side_effect=admission) as check,patch('skycom.native_chrome_profile.select') as native:
            self.assertEqual(structured.start('Select Other Profile and save',cfg,3,SPEC,Bridge(),self.model),1)
            native.assert_not_called();self.assertEqual(check.call_args.kwargs['parameters'],{'profile':'Other Profile'})
