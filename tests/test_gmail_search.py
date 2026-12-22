import contextlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.gmail_search import search

class GmailSearchTests(unittest.TestCase):
    def test_existing_output_is_never_overwritten_and_browser_not_opened(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'result.json';out.write_text('keep')
            with patch('skycom.gmail_search.owned_tab') as tab:
                with self.assertRaises(FileExistsError):search('Profile','owner@example.com','query',str(out),None)
                tab.assert_not_called();self.assertEqual(out.read_text(),'keep')

    def test_account_mismatch_prevents_search_input(self):
        with tempfile.TemporaryDirectory() as tmp, patch('skycom.gmail_search.owned_tab',return_value=contextlib.nullcontext(lambda script:False)), patch('skycom.gmail_search.wait_for',return_value=False),patch('skycom.gmail_search.step') as step:
            with self.assertRaisesRegex(RuntimeError,'account'):search('Profile','owner@example.com','query',str(Path(tmp)/'r'),None)
            step.assert_not_called()

    def test_result_metadata_stays_in_private_file(self):
        def js(script):
            if 'JSON.stringify' in script:return json.dumps([{'subject':'private-subject','sender':'private-sender','date':'today'}])
            return True
        @contextlib.contextmanager
        def owned(record,*args):
            try:yield js
            finally:record['restored']=True
        with tempfile.TemporaryDirectory() as tmp,patch('skycom.gmail_search.owned_tab',side_effect=owned),patch('skycom.gmail_search.wait_for',return_value=True),patch('skycom.gmail_search.step'),patch('skycom.gmail_search.time.sleep'):
            out=Path(tmp)/'r';record=search('Profile','owner@example.com','query',str(out),None)
            self.assertTrue(record['results_saved']);self.assertTrue(record['restored'])
            self.assertNotIn('private-subject',json.dumps(record));self.assertIn('private-subject',out.read_text())
            self.assertEqual(out.stat().st_mode&0o777,0o600)
