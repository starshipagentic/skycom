import unittest
from skycom.bench_private_native import redact_code_label

class EntePrivacyTests(unittest.TestCase):
    def test_spaced_and_plain_codes_redacted(self):
        self.assertEqual(redact_code_label('Account 123 456 next 654321'),'Account [code] next [code]')
        self.assertEqual(redact_code_label('Account 123\u00a0456'),'Account [code]')
        self.assertEqual(redact_code_label('Use Password'),'Use Password')

    def test_private_confirmation_does_not_compare_redacted_identities(self):
        from unittest.mock import patch
        from skycom.native_ente import _trash_confirmation
        label='Trash code?\nAre you sure you want to trash code for Skycom Enrollment (skycom-12345678)?'
        with patch('skycom.native_ente._private_labels',return_value=[label]):
            self.assertTrue(_trash_confirmation(1,'Skycom Enrollment','skycom-12345678'))
            self.assertFalse(_trash_confirmation(1,'Skycom Enrollment','skycom-87654321'))
        with patch('skycom.native_ente._private_labels',return_value=[label,label]):
            self.assertFalse(_trash_confirmation(1,'Skycom Enrollment','skycom-12345678'))
