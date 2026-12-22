import contextlib,json,unittest
from types import SimpleNamespace
from unittest.mock import patch
from skycom.native_password_manager import inspect_saved,password_lookup_proof
from skycom.procedures import parameters_for

class PasswordManagerTests(unittest.TestCase):
    def test_model_and_record_never_receive_credential_value(self):
        field={'label':'Password','subrole':'','node':'p'};record={}
        with patch('skycom.native_password_manager.select_native') as choose,patch('skycom.native_password_manager.observe',side_effect=[([field],{'p':object()},['Hide password']),([],{},['Hide password']),([],{},['Show password'])]),patch('skycom.lanes.dlaya.attr',return_value='private-credential-never-publish'):
            password_lookup_proof(1,record,None)
        self.assertTrue(record['password_lookup_verified']);self.assertTrue(record['password_hidden_afterwards'])
        self.assertNotIn('private-credential',json.dumps(record));self.assertNotIn('private-credential',repr(choose.call_args_list))
        self.assertNotIn('password_masked',record)

    def test_wrong_profile_blocks_before_search_or_secret_input(self):
        js=SimpleNamespace(pid=1,window_id=2,tab_id=3)
        with patch('skycom.native_password_manager.owned_tab',return_value=contextlib.nullcontext(js)),patch('skycom.native_chrome_profile.selected',return_value='Other'),patch('skycom.native_password_manager.select_native') as choose,patch('skycom.native_password_manager.unlock') as unlock:
            with self.assertRaisesRegex(RuntimeError,'profile changed'):inspect_saved('Requested','example.com',None)
            choose.assert_not_called();unlock.assert_not_called()

    def test_site_parameter_rejects_url_and_injected_commands(self):
        for site in ['https://example.com','example.com; do thing','example.com/path']:
            with self.assertRaises(ValueError):parameters_for('chrome-saved-password-check-v1',dict(profile='P',site=site))

    def test_registered_lookup_rejects_file_as_secret_transport_before_ui(self):
        import os,tempfile
        from skycom.procedures import CATALOG,execute
        key='chrome-saved-password-check-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        with tempfile.TemporaryFile() as source,patch.dict(os.environ,{'SKYCOM_BENCH_UNLOCK_FD':str(source.fileno())}),patch('skycom.native_password_manager.inspect_saved') as action:
            with self.assertRaisesRegex(ValueError,'inherited pipe'):
                execute(CATALOG[key],facts,parameters={'profile':'P','site':'example.com'})
            action.assert_not_called()
