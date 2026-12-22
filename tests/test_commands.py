"""Real subprocess checks for packaged routing through ordinary shell syntax."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from skycom import cli, tools


class CommandTests(unittest.TestCase):
    def test_redirect_pipe_chain_and_expansion_use_current_package(self):
        with tempfile.TemporaryDirectory(prefix='skycom-shell-test-') as root:
            root = Path(root)
            stale = root / 'old-bin'
            stale.mkdir()
            sentinel = root / 'wrong-checkout'
            for name in ('skycom', 'ax'):
                executable = stale / name
                executable.write_text('#!/bin/sh\ntouch ' + shlex.quote(str(sentinel)) + '\nexit 99\n')
                executable.chmod(0o700)
            output = root / 'help with spaces.txt'
            with patch.dict(os.environ, {'PATH': str(stale) + os.pathsep + os.environ['PATH'],
                                         'SKYCOM_TEST_TOOL': 'ax'}):
                commands = [
                    'skycom tool ax --help > ' + shlex.quote(str(output)),
                    'ax --help | cat > ' + shlex.quote(str(output)),
                    'env skycom tool "$SKYCOM_TEST_TOOL" --help > ' + shlex.quote(str(output)),
                    'skycom tool "$(printf ax)" --help > ' + shlex.quote(str(output)),
                    'true && skycom tool ax --help > ' + shlex.quote(str(output)),
                ]
                for command in commands:
                    with self.subTest(command=command):
                        output.unlink(missing_ok=True)
                        result = cli.execute_command(command)
                        self.assertEqual(result.returncode, 0, result.stderr)
                        self.assertEqual(result.stdout, '')
                        self.assertIn('deterministic macOS', output.read_text())
                        self.assertFalse(sentinel.exists())

    def test_shell_quoting_literal_metacharacters_and_empty_argument(self):
        code = 'import json,sys; print(json.dumps(sys.argv[1:]))'
        command = shlex.join([cli.sys.executable, '-c', code,
                              'literal $SKYCOM_TEST_TOOL | > & ; `printf wrong`', '', 'two words'])
        result = cli.execute_command(command)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout),
                         ['literal $SKYCOM_TEST_TOOL | > & ; `printf wrong`', '', 'two words'])

    def test_missing_optional_dependency_keeps_external_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            executable = Path(root) / 'pdffill'
            executable.write_text('#!/bin/sh\nprintf external-fallback\n')
            executable.chmod(0o700)
            actual = tools.available
            with patch.object(tools, 'available', side_effect=lambda n: False if n == 'pdffill' else actual(n)), \
                 patch.dict(os.environ, {'PATH': root + os.pathsep + os.environ['PATH']}):
                result = cli.execute_command('pdffill --help | cat')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, 'external-fallback')

    def test_failure_status_and_short_circuit_are_preserved(self):
        result = cli.execute_command('skycom tool not-a-tool && printf SHOULD_NOT_RUN')
        self.assertEqual(result.returncode, 2)
        self.assertNotIn('SHOULD_NOT_RUN', result.stdout)
        self.assertIn('Unknown packaged tool', result.stderr)
        result = cli.execute_command('skycom tool not-a-tool || printf recovered')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, 'recovered')

    def test_private_shims_are_removed_and_routing_is_filtered(self):
        code = 'import os,json; print(json.dumps({k:os.environ[k] for k in ("PATH","SKYCOM_TOOL_CONFIG")}))'
        result = cli.execute_command(shlex.join([cli.sys.executable, '-c', code]),
                                     cfg={'compute_model':'selected', 'secret':'do-not-pass'})
        env = json.loads(result.stdout)
        self.assertEqual(json.loads(env['SKYCOM_TOOL_CONFIG']), {'compute_model':'selected'})
        self.assertFalse(Path(env['PATH'].split(os.pathsep)[0]).exists())

    def test_timeout_kills_descendant_and_removes_shims(self):
        with tempfile.TemporaryDirectory() as root:
            receipt = Path(root) / 'child.json'
            code = ('import os,json,time; '
                    'open(' + repr(str(receipt)) + ',"w").write(json.dumps([os.getpid(),os.environ["PATH"]])); '
                    'time.sleep(30)')
            command = shlex.join([cli.sys.executable, '-c', code]) + ' & wait'
            with self.assertRaises(subprocess.TimeoutExpired):
                cli.execute_command(command, timeout=.5)
            pid, path = json.loads(receipt.read_text())
            self.assertFalse(Path(path.split(os.pathsep)[0]).exists())
            # A reparented child can briefly remain a zombie, but cannot execute.
            result = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True)
            self.assertTrue(not result.stdout.strip() or result.stdout.strip().startswith('Z'), result.stdout)

    def test_wrapped_browser_action_cannot_finish_without_separate_read(self):
        import contextlib
        import io
        for command in ('env skycom browser click Save',
                        'skycom browser read && skycom browser click Save',
                        'skycom browser read > /tmp/hidden-read'):
            cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test')
            with self.subTest(command=command), \
                 patch.object(cli, 'ollama_info', return_value={'up':True}), \
                 patch.object(cli, '_chat', side_effect=['RUN: ' + command, 'DONE: saved']), \
                 patch.object(cli, 'execute_command', return_value=subprocess.CompletedProcess([], 0, 'observed', '')), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.do_task('save', max_steps=2, cfg=cfg), 1)
