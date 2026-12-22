import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom.preferences import default_model_status


class DefaultModelStatusTests(unittest.TestCase):
    def test_reports_actual_model_without_exporting_private_config(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root/'profiles').mkdir()
            (root/'default-profile').write_text('winnow\n')
            (root/'profiles/winnow.toml').write_text('compute_model = "gemma4:e4b"\nprivate_value = "DO_NOT_EXPORT"\n')
            with patch('skycom.preferences.preference_path', return_value=root/'default-profile'):
                result = default_model_status()
            self.assertEqual(result['profile'], 'winnow')
            self.assertEqual(result['model'], 'gemma4:e4b')
            self.assertNotIn('DO_NOT_EXPORT', str(result))
            self.assertIn('runtime not checked', result['status'])
            self.assertIn('not selected by benchmark', result['selection'])

    def test_missing_profile_is_not_reported_as_ready(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'default-profile'
            path.write_text('missing\n')
            with patch('skycom.preferences.preference_path', return_value=path):
                result = default_model_status()
            self.assertIsNone(result['model'])
            self.assertEqual(result['status'], 'missing configuration')
