import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.token_store import save_from_tab, verified_write_scope
from skycom.lanes.realbrowse import auth_recovery_required


class TokenStoreTests(unittest.TestCase):
    def test_verified_token_saved_privately_without_returning_secret(self):
        token = 'hf_' + 'x' * 24
        with tempfile.TemporaryDirectory() as directory:
            dest = Path(directory).resolve() / 'secrets' / 'token'
            response = io.BytesIO(json.dumps({'name':'fixture', 'auth':{'accessToken':{'role':'write'}}}).encode())
            with patch.dict(os.environ, {'SKYCOM_SECRET_PATH':str(dest)}), \
                 patch('skycom.lanes.realbrowse.run_js', side_effect=['https://huggingface.co', token]), \
                 patch('urllib.request.urlopen', return_value=response):
                result = save_from_tab(1, 'r2')
            self.assertEqual(dest.read_text(), token+'\n')
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            self.assertNotIn(token, json.dumps(result))
            with patch.dict(os.environ, {'SKYCOM_SECRET_PATH':str(dest)}), \
                 patch('skycom.lanes.realbrowse.run_js', return_value='https://huggingface.co'):
                with self.assertRaises(ValueError):
                    save_from_tab(1,'r2')
            self.assertEqual(dest.read_text(),token+'\n')

    def test_wrong_origin_never_extracts_secret(self):
        with patch('skycom.lanes.realbrowse.run_js', return_value='https://evil.invalid') as js:
            with self.assertRaises(ValueError):
                save_from_tab(1, 'r2')
            self.assertEqual(js.call_count, 1)

    def test_fine_grained_scope_requires_owner_read_and_write(self):
        def account(permissions,owner='fixture'):
            return {'name':'fixture','auth':{'accessToken':{'role':'fineGrained','fineGrained':{'scoped':[{'entity':{'name':owner,'type':'user'},'permissions':permissions}]}}}}
        self.assertEqual(verified_write_scope(account(['repo.content.read','repo.write'])),'owner-repositories-read-write')
        for payload in (account(['repo.content.read']),account(['repo.write']),account(['repo.content.read','repo.write'],'other')):
            with self.assertRaises(ValueError):verified_write_scope(payload)

    def test_recovery_message(self):
        self.assertTrue(auth_recovery_required('Your password has been exposed in known data breaches. You must set a new password here.'))
        self.assertFalse(auth_recovery_required('Forgot your password?'))
