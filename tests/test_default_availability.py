import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom.preferences import check_local_model,default_main


class DefaultAvailabilityTests(unittest.TestCase):
    cfg={'compute_provider':'ollama','compute_endpoint':'http://localhost:1234','compute_model':'wanted:latest','judge':'local','use_local':'on'}

    def test_running_server_with_wrong_model_is_rejected(self):
        with patch('skycom.cli.http_json',return_value={'models':[{'name':'other:latest'}]}):
            with self.assertRaisesRegex(ValueError,'not listed'):check_local_model(self.cfg)

    def test_absent_runtime_preserves_previous_default(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'profiles').mkdir();default=root/'default-profile'
            default.write_text('previous\n')
            (root/'profiles/new.toml').write_text('compute_provider="ollama"\ncompute_model="wanted:latest"\ncompute_endpoint="http://localhost:1234"\n')
            with patch('skycom.preferences.preference_path',return_value=default),patch('skycom.cli.http_json',return_value=None):
                with self.assertRaisesRegex(ValueError,'did not answer'):default_main(['new'])
            self.assertEqual(default.read_text(),'previous\n')

    def test_exact_identity_and_ollama_default_tag(self):
        with patch('skycom.cli.http_json',return_value={'models':[{'name':'wanted:latest'}]}):
            self.assertEqual(check_local_model(self.cfg),'wanted:latest')
            self.assertEqual(check_local_model(dict(self.cfg,compute_model='wanted')),'wanted')
            with self.assertRaises(ValueError):check_local_model(dict(self.cfg,compute_model='wanted:q4'))

    def test_openai_alias(self):
        with patch('skycom.cli.http_json',return_value={'data':[{'id':'file.gguf','aliases':['chosen']}]}):
            self.assertEqual(check_local_model(dict(self.cfg,compute_provider='openai-local',compute_model='chosen')),'chosen')
