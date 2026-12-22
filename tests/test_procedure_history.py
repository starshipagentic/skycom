import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.procedures import CATALOG, execute, eligible
from skycom.procedure_history import health,fingerprint

class HistoryTests(unittest.TestCase):
    def setUp(self):
        self.p=CATALOG['keychain-disposable-roundtrip-v1']
        self.facts=dict.fromkeys(self.p['requires'],True)

    def test_three_failures_quarantine_and_prevent_execution(self):
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip',return_value={}) as adapter:
            for _ in range(3):execute(self.p,self.facts,root=root)
            self.assertTrue(health(self.p,root)['quarantined'])
            self.assertNotIn(self.p,eligible(self.facts,root=root))
            with self.assertRaises(ValueError):execute(self.p,self.facts,root=root)
            self.assertEqual(adapter.call_count,3)

    def test_old_pass_is_not_current_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'old.json').write_text(json.dumps(dict(procedure=self.p['id'],version=1,status='passed',verified=True,source_fingerprint='old')))
            result=health(self.p,root)
            self.assertEqual(result['historical_attempts'],1)
            self.assertEqual(result['current_source_passes'],0)

    def test_success_breaks_failure_streak(self):
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip') as adapter:
            adapter.side_effect=[{}, {}, dict.fromkeys(self.p['success'],True), {}, {}]
            for _ in range(5):execute(self.p,self.facts,root=root)
            self.assertFalse(health(self.p,root)['quarantined'])

    def test_changed_source_does_not_clear_quarantine(self):
        with tempfile.TemporaryDirectory() as root, patch('skycom.native_keychain.roundtrip',return_value={}):
            for _ in range(3):execute(self.p,self.facts,root=root)
            with patch('skycom.procedure_history.fingerprint',return_value='new-source'):
                self.assertTrue(health(self.p,root)['quarantined'])
                self.assertEqual(health(self.p,root)['current_source_attempts'],0)
