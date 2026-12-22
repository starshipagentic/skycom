import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from skycom.procedures import CATALOG, eligible, select, execute

class ProcedureTests(unittest.TestCase):
    def facts(self):return dict.fromkeys(next(iter(CATALOG.values()))['requires'],True)

    def test_no_candidate_without_authorization_or_observed_prompt(self):
        for key in ('owner_authorized','apple_auth_prompt','secret_pipe_available'):
            facts=self.facts();facts.pop(key)
            self.assertEqual(eligible(facts),[])

    def test_unknown_selection_cannot_be_executed(self):
        self.assertIsNone(select(self.facts(),SimpleNamespace(select=lambda *a,**k:'CLICK:invented'), 'Unlock Chrome'))

    def test_private_inputs_are_not_forwarded_to_decider(self):
        requests=[];facts=self.facts();facts['secret']='test-private-input'
        def choose(*a,**k):requests.append((a,k));return 'CLICK:chrome-macos-password-unlock-v1'
        self.assertEqual(select(facts,SimpleNamespace(select=choose), 'Unlock Chrome')['version'],1)
        self.assertNotIn('test-private-input',repr(requests))

class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.procedure=CATALOG['keychain-disposable-roundtrip-v1']
        self.facts=dict.fromkeys(self.procedure['requires'],True)

    def test_missing_authority_never_dispatches(self):
        self.facts['owner_authorized']=False
        with patch('skycom.native_keychain.roundtrip') as adapter:
            with self.assertRaises(ValueError):execute(self.procedure,self.facts)
            adapter.assert_not_called()

    def test_partial_success_is_failed_and_private_payload_omitted(self):
        def adapter():
            return dict(created=True,verified=True,secret='private-test-value')
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip',adapter):
            result=execute(self.procedure,self.facts,root=root)
            self.assertFalse(result['verified'])
            path=next(Path(root).glob('*.json'))
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertNotIn('private-test-value',path.read_text())
            self.assertEqual(json.loads(path.read_text())['status'],'failed')

    def test_exception_leaves_failed_receipt_without_exception_text(self):
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip',side_effect=RuntimeError('private-test-value')):
            with self.assertRaises(RuntimeError):execute(self.procedure,self.facts,root=root)
            text=next(Path(root).glob('*.json')).read_text()
            self.assertNotIn('private-test-value',text)
            self.assertEqual(json.loads(text)['status'],'executor_error')

    def test_actual_task_reaches_selector(self):
        calls=[]
        decider=SimpleNamespace(select=lambda actions,goal,**kw:calls.append(goal) or 'CLICK:none')
        self.assertIsNone(select(self.facts,decider,'Test disposable Keychain item'))
        self.assertIn('Test disposable Keychain item',calls[0])

if __name__=='__main__':unittest.main()

class AuthenticationProcedureTests(unittest.TestCase):
    def test_no_inherited_pipe_never_opens_a_prompt(self):
        import os
        procedure=CATALOG['macos-fresh-authentication-v1']
        facts=dict.fromkeys(procedure['requires'],True)
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{'SKYCOM_BENCH_UNLOCK_FD':'-1'}), patch('skycom.native_authentication.check') as adapter:
            with self.assertRaises(ValueError):execute(procedure,facts,root=root)
            adapter.assert_not_called()

class MFAProcedureTests(unittest.TestCase):
    def test_shared_journey_requires_cleanup_and_all_independent_checks(self):
        procedure=CATALOG['website-ente-mfa-check-v1']
        facts=dict.fromkeys(procedure['requires'],True)
        for cleanup_ok in (False,True):
            record=dict.fromkeys(procedure['success'],True)
            record.update(disposable_entry_trashed=cleanup_ok,seed='synthetic-private-seed',code='123456')
            with tempfile.TemporaryDirectory() as root, patch('skycom.mfa_enrollment.run',return_value=record) as run:
                result=execute(procedure,facts,root=root)
                self.assertEqual(result['verified'],cleanup_ok)
                self.assertTrue(run.call_args.kwargs['cleanup'])
                receipt=next(Path(root).glob('*.json')).read_text()
                self.assertNotIn('synthetic-private-seed',receipt)
                self.assertNotIn('123456',receipt)

    def test_catalog_lists_all_executable_entries_without_optional_state(self):
        import contextlib,io
        from skycom.procedures import main,EXECUTABLE
        output=io.StringIO()
        with contextlib.redirect_stdout(output):self.assertEqual(main(['list']),0)
        listed={row['id'] for row in json.loads(output.getvalue())}
        self.assertTrue(EXECUTABLE<=listed)
