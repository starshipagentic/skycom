import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import cli


class ConfigTests(unittest.TestCase):
    def test_roundtrip_and_permissions(self):
        with tempfile.TemporaryDirectory() as root, patch.object(cli, 'CFG_PATH', Path(root)/'config'):
            cfg = dict(cli.DEFAULTS, font='a "quoted" name', extra='back\\slash\nnewline')
            cli.save_cfg(cfg)
            self.assertEqual(cli.load_cfg(), cfg)
            self.assertEqual(cli.CFG_PATH.stat().st_mode & 0o777, 0o600)

    def test_corruption_is_visible(self):
        with tempfile.TemporaryDirectory() as root, patch.object(cli, 'CFG_PATH', Path(root)/'config'):
            cli.CFG_PATH.write_text('compute_model = broken')
            with self.assertRaisesRegex(ValueError, 'invalid config'):
                cli.load_cfg()

    def test_failed_replacement_preserves_old_config(self):
        with tempfile.TemporaryDirectory() as root, patch.object(cli, 'CFG_PATH', Path(root)/'config'):
            cli.save_cfg(cli.DEFAULTS)
            before = cli.CFG_PATH.read_bytes()
            with patch.object(cli.os, 'replace', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    cli.save_cfg(dict(cli.DEFAULTS, compute_model='changed'))
            self.assertEqual(cli.CFG_PATH.read_bytes(), before)
            self.assertEqual(list(Path(root).iterdir()), [cli.CFG_PATH])

    def test_configure_verifies_before_save(self):
        with patch.object(cli, 'load_cfg', return_value=dict(cli.DEFAULTS)), \
             patch.object(cli, 'openai_model_available', return_value=True), \
             patch.object(cli, '_chat', return_value='DONE: ready'), \
             patch.object(cli, 'save_cfg') as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.configure_main(['--provider','openai-local','--model','Winnow-12B','--endpoint','http://localhost:18092']),0)
            self.assertEqual(save.call_args.args[0]['compute_provider'], 'openai-local')

    def test_bad_protocol_cannot_replace_config(self):
        with patch.object(cli, 'load_cfg', return_value=dict(cli.DEFAULTS)), \
             patch.object(cli, 'openai_model_available', return_value=True), \
             patch.object(cli, '_chat', return_value='ready'), \
             patch.object(cli, 'save_cfg') as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.configure_main(['--provider','openai-local','--model','test','--endpoint','http://localhost:1']),1)
            save.assert_not_called()

    def test_dashboard_health_never_does_network_io(self):
        cfg = dict(cli.DEFAULTS, compute_provider='openai-local',compute_model='test')
        with patch.object(cli, 'http_json', side_effect=AssertionError('render blocked')), patch.object(cli, 'LIVE', {}):
            self.assertIsNone(cli.compute_health(cfg)[0])
        with patch.object(cli, 'http_json', side_effect=AssertionError('render blocked')), \
             patch.object(cli, 'LIVE', {'local_api':(cli.OLLAMA,'test',True)}):
            self.assertTrue(cli.compute_health(cfg)[0])
            self.assertIsNone(cli.compute_health(dict(cfg,compute_model='other'))[0])
