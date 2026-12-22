import contextlib
import io
from pathlib import Path
import unittest
from unittest.mock import patch

from skycom import cli


class LaunchTests(unittest.TestCase):
    def test_known_installed_font_does_not_inventory_the_machine(self):
        with patch.object(Path, 'is_file', return_value=True), \
             patch.object(cli.subprocess, 'run') as probe:
            self.assertTrue(cli._font_installed('Atari Classic'))
        probe.assert_not_called()

    def test_dedicated_window_preserves_package_and_config(self):
        config = Path('/tmp/skycom profile/config.toml')
        with patch.object(cli, '_font_installed', return_value=True), \
             patch.object(cli.os.path, 'isdir', return_value=True), \
             patch.object(cli, 'CFG_PATH', config), \
             patch.object(cli.shutil, 'which', return_value='/old/exp31/skycom'), \
             patch.object(cli.subprocess, 'Popen') as launch, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.atari_window(), 0)
        args = launch.call_args.args[0]
        self.assertNotIn('/old/exp31/skycom', args)
        self.assertIn('--window-save-state=never', args)
        self.assertIn('SKYCOM_CONFIG=' + str(config.resolve()), args)
        self.assertIn('PYTHONPATH=' + str(Path(cli.__file__).resolve().parents[1]), args)
        self.assertEqual(args[-4:], [cli.sys.executable, '-m', 'skycom', '--in-window'])

    def test_nonterminal_dashboard_does_not_probe_or_change_terminal(self):
        with patch.object(cli.sys.stdin, 'isatty', return_value=False), \
             patch.object(cli, 'load_cfg') as load, \
             patch.object(cli.termios, 'tcgetattr') as terminal, \
             contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.run(), 2)
        load.assert_not_called()
        terminal.assert_not_called()

    def test_unknown_option_does_not_open_dashboard(self):
        with patch.object(cli.sys, 'argv', ['skycom', '--typo']), \
             patch.object(cli, 'run') as run, \
             contextlib.redirect_stderr(io.StringIO()), \
             self.assertRaises(SystemExit) as result:
            cli.main()
        self.assertEqual(result.exception.code, 2)
        run.assert_not_called()

    def test_wizard_saves_only_protocol_capable_local_model(self):
        for answer, expected in [('ready', False), ('DONE: ready', True)]:
            with self.subTest(answer=answer):
                cfg = dict(cli.DEFAULTS, judge='cloud', compute_model='previous')
                before = dict(cfg)
                tags = {'models': [{'name': cli.STARTER_MODELS[0], 'size': 1024**3}]}
                def wait(width, steps, status, worker):
                    return worker({})
                with patch.object(cli.shutil, 'which', return_value='/bin/ollama'), \
                     patch.object(cli, 'http_json', return_value=tags), \
                     patch.object(cli, '_setup_screen'), \
                     patch.object(cli, 'wiz_pick', return_value=0), \
                     patch.object(cli, 'wiz_wait', side_effect=wait), \
                     patch.object(cli, '_chat', return_value=answer) as chat, \
                     patch.object(cli, 'save_cfg') as save, \
                     patch.object(cli.os, 'read', return_value=b'q'):
                    cli.wizard(cfg, 0, None)
                self.assertEqual(save.called, expected)
                self.assertEqual(chat.call_args.args[0]['judge'], 'local')
                if expected:
                    self.assertEqual(cfg['judge'], 'local')
                    self.assertEqual(cfg['compute_model'], cli.STARTER_MODELS[0])
                else:
                    self.assertEqual(cfg, before)
