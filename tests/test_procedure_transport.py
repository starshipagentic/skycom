import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from skycom import cli
from skycom.procedure_transport import authentication_fds


class TransportTests(unittest.TestCase):
    def test_direct_child_receives_pipe_without_parent_reading_it(self):
        r, w = os.pipe()
        os.write(w, b'synthetic-test-input'); os.close(w)
        original = subprocess.Popen
        def child(command, **kwargs):
            self.assertFalse(kwargs['shell'])
            self.assertEqual(kwargs['pass_fds'], (r,))
            # Exercise actual exec inheritance, substituting only the desktop
            # procedure with a synthetic consumer which emits a boolean.
            return original([cli.sys.executable, '-c',
                "import os; print(os.read(int(os.environ['SKYCOM_BENCH_UNLOCK_FD']),4096)==b'synthetic-test-input')"], **kwargs)
        try:
            with patch.dict(os.environ, SKYCOM_BENCH_UNLOCK_FD=str(r)), patch.object(cli.subprocess, 'Popen', side_effect=child):
                result = cli.execute_command('skycom procedure run macos-fresh-authentication-v1 --durable')
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout.strip(), 'True')
        finally:
            os.close(r)

    def test_unrelated_and_shell_commands_cannot_receive_pipe(self):
        r, w = os.pipe()
        try:
            for command in ["skycom procedure list", "skycom procedure run macos-appearance-dark-v1", "skycom procedure run macos-fresh-authentication-v1; echo x"]:
                with self.subTest(command=command):
                    def child(cmd, **kwargs):
                        self.assertEqual(kwargs['pass_fds'], ())
                        self.assertNotIn('SKYCOM_BENCH_UNLOCK_FD', kwargs['env'])
                        raise RuntimeError('stop before desktop action')
                    with patch.dict(os.environ, SKYCOM_BENCH_UNLOCK_FD=str(r)), patch.object(cli.subprocess, 'Popen', side_effect=child):
                        with self.assertRaisesRegex(RuntimeError, 'stop before'):
                            cli.execute_command(command)
        finally:
            os.close(r); os.close(w)

    def test_invalid_inputs_fail_before_dispatch(self):
        argv = ['skycom', 'procedure', 'run', 'macos-fresh-authentication-v1']
        r, w = os.pipe()
        try:
            with tempfile.TemporaryFile() as file:
                for value in ['missing', '-1', '0', str(w), str(file.fileno())]:
                    with self.subTest(value=value), self.assertRaises(ValueError):
                        authentication_fds(argv, {'SKYCOM_BENCH_UNLOCK_FD': value})
        finally:
            os.close(r); os.close(w)

    def test_exact_registered_alias_preserves_arguments_and_auth_transport(self):
        argv=cli.command_argv('website-ente-mfa-check-v1 --durable')
        self.assertEqual(argv,['skycom','procedure','run','website-ente-mfa-check-v1','--durable'])
        r,w=os.pipe()
        try:
            self.assertEqual(authentication_fds(argv,{'SKYCOM_BENCH_UNLOCK_FD':str(r)}),(r,))
        finally:os.close(r);os.close(w)
        self.assertEqual(cli.command_argv('not-a-registered-recipe --durable'),['not-a-registered-recipe','--durable'])
        self.assertIsNone(cli.command_argv('website-ente-mfa-check-v1; echo extra'))

class PromotedCommandTests(unittest.TestCase):
    def test_gate_is_added_to_direct_recipe_and_sequence(self):
        from skycom.procedure_transport import promoted_argv
        command=['skycom','procedure','run','chrome-console-capture-v1']
        self.assertEqual(promoted_argv(command),command+['--durable','--promoted-only'])
        sequence=['skycom','sequence','macos-appearance-dark-v1']
        self.assertEqual(promoted_argv(sequence),sequence+['--promoted-only'])
    def test_shell_raw_tool_and_unqualified_resume_cannot_bypass(self):
        from skycom.procedure_transport import promoted_argv
        for command in (None,['ax','focus','Chrome'],['python','-c','pass'],['skycom','procedure','promote','x']):
            with self.assertRaises(ValueError):promoted_argv(command)
        with patch('skycom.tasks.read',return_value=[{'task_kind':'procedure','promoted_only':False}]):
            with self.assertRaises(ValueError):promoted_argv(['skycom','task','resume','test'])
    def test_adapter_rejects_raw_command_before_subprocess(self):
        from skycom import cli
        with patch.object(cli.subprocess,'Popen') as run:
            with self.assertRaises(ValueError):cli.execute_command('echo bypass',cfg={'promoted_procedures':True})
            run.assert_not_called()


class SequenceTransportTests(unittest.TestCase):
    def test_only_declared_auth_sequence_and_bound_resume_receive_input(self):
        reader,writer=os.pipe()
        try:
            for command in (['skycom','sequence','macos-fresh-authentication-v1'],['skycom','sequence','keychain-disposable-roundtrip-v1','macos-fresh-authentication-v1']):
                self.assertEqual(authentication_fds(command,{'SKYCOM_BENCH_UNLOCK_FD':str(reader)}),(reader,))
            self.assertEqual(authentication_fds(['skycom','sequence','keychain-disposable-roundtrip-v1'],{'SKYCOM_BENCH_UNLOCK_FD':str(reader)}),())
            with patch('skycom.tasks.read',return_value=[{'task_kind':'procedure_sequence','order':['macos-fresh-authentication-v1']}]):
                self.assertEqual(authentication_fds(['skycom','task','resume','fixture'],{'SKYCOM_BENCH_UNLOCK_FD':str(reader)}),(reader,))
        finally:os.close(reader);os.close(writer)
