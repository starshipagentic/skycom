import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from skycom.procedures import CATALOG,route

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.key='keychain-disposable-roundtrip-v1'
        self.facts=dict.fromkeys(CATALOG[self.key]['requires'],True)

    def test_unoffered_reply_cannot_expand_scope(self):
        self.facts['appearance_dark_authorized']=True
        calls=[]
        def choose(rows,goal,**kwargs):
            calls.extend(rows)
            return 'CLICK:macos-appearance-dark-v1'
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_appearance.set_dark') as action:
            result=route('Test Keychain',self.facts,[self.key],SimpleNamespace(select=choose),root=root)
            self.assertEqual(result['status'],'no_matching_procedure')
            self.assertNotIn('macos-appearance-dark-v1',[row['node'] for row in calls])
            action.assert_not_called()

    def test_selection_cannot_mutate_caller_authority(self):
        def choose(*args,**kwargs):
            self.facts['owner_authorized']=False
            return 'CLICK:'+self.key
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip',return_value=dict.fromkeys(CATALOG[self.key]['success'],True)):
            self.assertTrue(route('Test Keychain',self.facts,[self.key],SimpleNamespace(select=choose),root=root)['verified'])

    def test_code_change_during_selection_blocks_dispatch(self):
        def choose(*args,**kwargs):
            CATALOG[self.key]['task']='Changed recipe'
            return 'CLICK:'+self.key
        task=CATALOG[self.key]['task']
        try:
            with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip') as action:
                with self.assertRaises(ValueError):route('Test Keychain',self.facts,[self.key],SimpleNamespace(select=choose),root=root)
                action.assert_not_called()
        finally:CATALOG[self.key]['task']=task

    def test_documentation_entry_cannot_dispatch(self):
        with self.assertRaises(ValueError):route('Unlock Chrome',{},['chrome-macos-password-unlock-v1'],None)

    def test_profile_parameter_is_offered_and_cannot_change_during_selection(self):
        key='chrome-profile-select-v1'
        params={key:{'profile':'Example'}};facts=dict.fromkeys(CATALOG[key]['requires'],True)
        def choose(rows,goal,**kwargs):
            self.assertIn('Example',rows[0]['label'])
            if rows[0]['node']=='profile-0':return 'CLICK:profile-0'
            params[key]['profile']='Different'
            return 'CLICK:'+key
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_app.ui_pid',return_value=1), patch('skycom.native_chrome_profile.labels',return_value=['Example','Different']), patch('skycom.native_chrome_profile.select',return_value={'profile_verified':True,'visible_window_verified':True,'existing_tabs_windows_preserved':True}) as native:
            self.assertTrue(route('Select Example',facts,[key],SimpleNamespace(select=choose),root=root,parameters=params)['verified'])
            native.assert_called_once_with('Example')

    def test_missing_profile_parameter_never_calls_model(self):
        key='chrome-profile-select-v1'
        decider=SimpleNamespace(select=lambda *a,**k:self.fail('should not select'))
        with self.assertRaises(ValueError):route('Select a profile',{},[key],decider)

    def test_observed_target_mismatch_removes_profile_procedure(self):
        key='chrome-profile-select-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        decider=SimpleNamespace(select=lambda *a,**k:'CLICK:profile-1')
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_app.ui_pid',return_value=1), patch('skycom.native_chrome_profile.labels',return_value=['Bound','Requested']), patch('skycom.native_chrome_profile.select') as native:
            result=route('Select Requested',facts,[key],decider,root=root,parameters={key:{'profile':'Bound'}})
            self.assertEqual(result['status'],'no_matching_procedure');native.assert_not_called()
