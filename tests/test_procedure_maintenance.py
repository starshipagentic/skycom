import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom.procedure_maintenance import maintain
from skycom.procedures import CATALOG

class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'receipts';self.key='keychain-disposable-roundtrip-v1'
        self.facts=dict.fromkeys(CATALOG[self.key]['requires'],True)

    def test_current_admission_does_not_repeat_live_operations(self):
        with patch('skycom.procedure_maintenance.status',return_value={'qualified':True,'qualification_id':'old','checked_at_ns':time.time_ns()}),patch('skycom.procedure_maintenance.qualify') as run:
            result=maintain([self.key],self.facts,root=self.root)
            run.assert_not_called();self.assertEqual(result['procedures'][0]['status'],'retained')

    def test_changed_source_requires_qualification_and_readback(self):
        with patch('skycom.procedure_maintenance.status',side_effect=[{'qualified':False},{'qualified':True}]),patch('skycom.procedure_maintenance.qualify',return_value={'id':'new'}) as run:
            result=maintain([self.key],self.facts,root=self.root)
            run.assert_called_once();self.assertEqual(result['procedures'][0]['status'],'admitted')

    def test_quarantine_requests_repair_without_dispatch(self):
        with patch('skycom.procedure_maintenance.health',return_value={'quarantined':True,'source_fingerprint':'x'}),patch('skycom.procedure_maintenance.qualify') as run:
            result=maintain([self.key],self.facts,root=self.root)
            run.assert_not_called();self.assertEqual(result['status'],'repair_required')

    def test_unsupported_or_unauthorized_scope_has_no_effect(self):
        with patch('skycom.procedure_maintenance.qualify') as run:
            for scope,facts in [([],self.facts),(['gmail-unsent-draft-v1'],self.facts),([self.key],{})]:
                with self.assertRaises(ValueError):maintain(scope,facts,root=self.root)
            run.assert_not_called();self.assertFalse(self.root.parent.joinpath('maintenance').exists())

    def test_concurrent_maintenance_is_rejected_before_live_checks(self):
        import fcntl
        folder=self.root.parent/'maintenance';folder.mkdir()
        with (folder/'cycle.lock').open('w') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with patch('skycom.procedure_maintenance.qualify') as run:
                with self.assertRaisesRegex(ValueError,'already active'):
                    maintain([self.key],self.facts,root=self.root)
                run.assert_not_called()

    def test_aged_admission_rechecks_and_retains_trigger(self):
        old={'qualified':True,'qualification_id':'old','checked_at_ns':time.time_ns()-90000*10**9}
        with patch('skycom.procedure_maintenance.status',side_effect=[old,{'qualified':True}]),patch('skycom.procedure_maintenance.qualify',return_value={'id':'new'}) as run:
            result=maintain([self.key],self.facts,root=self.root)
            run.assert_called_once()
            self.assertEqual(result['procedures'][0]['trigger'],'age_due')
            self.assertEqual(result['procedures'][0]['previous_qualification_id'],'old')

    def test_missing_or_future_timestamp_forces_revalidation(self):
        for timestamp in (None,time.time_ns()+10**12):
            old={'qualified':True,'qualification_id':'old','checked_at_ns':timestamp}
            with patch('skycom.procedure_maintenance.status',side_effect=[old,{'qualified':False}]),patch('skycom.procedure_maintenance.qualify',return_value={'id':'new'}) as run:
                result=maintain([self.key],self.facts,root=self.root)
                run.assert_called_once();self.assertEqual(result['status'],'repair_required')

    def test_invalid_interval_has_no_effect(self):
        for value in (-1,float('nan'),float('inf'),True,'daily'):
            with self.assertRaises(ValueError):maintain([self.key],self.facts,root=self.root,refresh_after_seconds=value)
        self.assertFalse((self.root.parent/'maintenance').exists())

    def test_console_maintenance_uses_profile_scope_and_retains_fresh_admission(self):
        key='chrome-console-capture-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        parameters={key:{'profile':'Travis'}}
        fresh={'qualified':True,'qualification_id':'console-new','checked_at_ns':time.time_ns()}
        with patch('skycom.procedure_maintenance.status',side_effect=[{'qualified':False},fresh,fresh]),patch('skycom.procedure_maintenance.qualify',return_value={'id':'console-new'}) as run:
            first=maintain([key],facts,root=self.root,parameters=parameters)
            second=maintain([key],facts,root=self.root,parameters=parameters)
            run.assert_called_once_with(key,facts,root=self.root,parameters={'profile':'Travis'})
            self.assertEqual(first['procedures'][0]['status'],'admitted')
            self.assertEqual(second['procedures'][0]['status'],'retained')

    def test_console_requires_profile_before_maintenance_starts(self):
        key='chrome-console-capture-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        with patch('skycom.procedure_maintenance.qualify') as run:
            with self.assertRaises(ValueError):maintain([key],facts,root=self.root)
            run.assert_not_called()
        self.assertFalse((self.root.parent/'maintenance').exists())

    def test_existing_only_handoff_is_retained_without_new_browser_actions(self):
        key='huggingface-login-handoff-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        params={key:{'profile':'Travis','account':'owner@example.test','existing_only':True}}
        with patch('skycom.procedure_maintenance.status',return_value={'qualified':True,'qualification_id':'session','checked_at_ns':time.time_ns()}),patch('skycom.procedure_maintenance.qualify') as run:
            result=maintain([key],facts,root=self.root,parameters=params)
            run.assert_not_called();self.assertEqual(result['procedures'][0]['status'],'retained')
        params[key]['existing_only']=False
        with patch('skycom.procedure_maintenance.qualify') as run:
            with self.assertRaisesRegex(ValueError,'existing-only'):maintain([key],facts,root=self.root,parameters=params)
            run.assert_not_called()
