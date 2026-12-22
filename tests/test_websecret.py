import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch

from skycom.lanes import websecret as ws


METADATA = '''class: "genp"
    "acct"<blob>="fixture"
    "icmt"<blob>="mira@example.test"
    "svce"<blob>="websecret"
class: "genp"
    "acct"<blob>="unrelated"
    "svce"<blob>="other-service"
'''


class KeychainTests(unittest.TestCase):
    def test_username_uses_comment_without_requesting_password(self):
        with patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, METADATA, '')) as sec:
            self.assertEqual(ws.get_account('fixture'), 'mira@example.test')
        self.assertNotIn('-g', sec.call_args.args)
        self.assertNotIn('-w', sec.call_args.args)

    def test_username_falls_back_to_alias_and_decodes_unicode_metadata(self):
        metadata = METADATA.replace('"mira@example.test"', '<NULL>')
        with patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, metadata, '')):
            self.assertEqual(ws.get_account('fixture'), 'fixture')
        value = 'mïra@example.test'
        metadata = METADATA.replace('"mira@example.test"', '0x' + value.encode().hex() + ' "display"')
        self.assertEqual(list(ws.records(metadata))[0]['icmt'], value)

    def test_list_does_not_attach_another_services_account(self):
        output = io.StringIO()
        with patch.object(ws.sys, 'argv', ['websecret', 'list']), \
             patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, METADATA, '')) as sec, \
             contextlib.redirect_stdout(output):
            self.assertEqual(ws.main(), 0)
        self.assertEqual(output.getvalue(), 'fixture\n')
        sec.assert_called_once_with('dump-keychain')

    def test_has_never_fetches_a_password(self):
        with patch.object(ws.sys, 'argv', ['websecret', 'has', 'fixture']), \
             patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, '', '')) as sec:
            self.assertEqual(ws.main(), 0)
        self.assertNotIn('-w', sec.call_args.args)
        self.assertNotIn('-g', sec.call_args.args)

    def test_password_whitespace_is_preserved(self):
        password = '  synthetic\t\n'
        encoded = 'password: 0x' + password.encode().hex() + ' "display"\n'
        with patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, '', encoded)):
            self.assertEqual(ws.get_pw('websecret', 'fixture'), password)

    def test_literal_hex_password_is_not_decoded(self):
        with patch.object(ws, 'sec', return_value=subprocess.CompletedProcess([], 0, '', 'password: "deadbeef"\n')):
            self.assertEqual(ws.get_pw('websecret', 'fixture'), 'deadbeef')

    def test_explicit_keychain_is_passed_without_changing_defaults(self):
        with patch.dict(ws.os.environ, {'SKYCOM_KEYCHAIN': '/tmp/owned.keychain-db'}), \
             patch.object(ws.subprocess, 'run', return_value=subprocess.CompletedProcess([], 44, '', '')) as run:
            self.assertEqual(ws.sec('find-generic-password', '-s', 'websecret').returncode, 44)
        self.assertEqual(run.call_args.args[0][-1], '/tmp/owned.keychain-db')

    def test_permission_and_timeout_failures_do_not_disclose_command(self):
        for result in [subprocess.CompletedProcess([], 36, '', 'private text'),
                       subprocess.TimeoutExpired(['security', 'synthetic-password'], 15)]:
            kwargs = {'side_effect': result} if isinstance(result, Exception) else {'return_value': result}
            with patch.object(ws.subprocess, 'run', **kwargs), self.assertRaises(RuntimeError) as error:
                ws.sec('find-generic-password')
            self.assertNotIn('private text', str(error.exception))
            self.assertNotIn('synthetic-password', str(error.exception))

    def test_totp_rfc6238_sha1_vectors(self):
        # Public RFC test secret, not a credential.
        secret = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ'
        for timestamp, expected in [(59, '94287082'), (1111111109, '07081804'),
                                    (1111111111, '14050471'), (1234567890, '89005924'),
                                    (2000000000, '69279037'), (20000000000, '65353130')]:
            with patch.object(ws.time, 'time', return_value=timestamp):
                self.assertEqual(ws.totp(secret, digits=8), expected)
