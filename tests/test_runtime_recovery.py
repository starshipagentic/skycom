"""Offline refusal paths for the repository's foreground recovery helper."""
import importlib.util
from pathlib import Path
import socket
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('winnow_runtime',Path(__file__).resolve().parents[1]/'scripts/winnow_runtime.py')
runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)


class RuntimeRecoveryTests(unittest.TestCase):
    def test_occupied_port_is_never_replaced(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));listener.listen()
            with self.assertRaisesRegex(RuntimeError,'occupied'):
                runtime.available_port(listener.getsockname()[1])
            with socket.create_connection(listener.getsockname(),timeout=1):pass

    def test_recently_closed_connection_allows_restart(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(('127.0.0.1', 0)); listener.listen()
            address = listener.getsockname()
            with socket.create_connection(address, timeout=1) as client:
                connection, _ = listener.accept()
                connection.close()  # Server actively closes: local TIME_WAIT.
                self.assertEqual(client.recv(1), b'')
        runtime.available_port(address[1])

    def test_live_reusable_listener_is_still_rejected(self):
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(('127.0.0.1', 0)); listener.listen()
            with self.assertRaisesRegex(RuntimeError, 'occupied'):
                runtime.available_port(listener.getsockname()[1])

    def test_bad_host_cannot_become_ssh_options(self):
        for host in ('-oProxyCommand=bad','host;echo bad','host with space'):
            with self.subTest(host=host), patch.object(runtime.subprocess,'Popen') as spawn:
                with self.assertRaises(ValueError):runtime.tunnel(SimpleNamespace(host=host))
                spawn.assert_not_called()

    def test_missing_mount_never_checks_out_downloads_or_launches(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(runtime.subprocess,'check_output') as git, \
             patch.object(runtime.os,'execv') as launch:
            args=SimpleNamespace(runtime=Path(folder),storage=Path(folder))
            with self.assertRaisesRegex(RuntimeError,'not mounted'):runtime.serve(args)
            git.assert_not_called();launch.assert_not_called()

    def test_changed_runtime_is_rejected_before_launch(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(runtime.os.path,'ismount',return_value=True), \
             patch.object(runtime.subprocess,'check_output',return_value='different-revision\n'), \
             patch.object(runtime.os,'execv') as launch:
            args=SimpleNamespace(runtime=Path(folder),storage=Path(folder))
            with self.assertRaisesRegex(RuntimeError,'revision differs'):runtime.serve(args)
            launch.assert_not_called()

    def test_managed_runtime_leases_the_actual_model_directory(self):
        import json,os
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();binary=root/'.build/bin/winnow-server'
            binary.parent.mkdir(parents=True);binary.touch()
            config=root/'storage.json';fast=root/'Model-Library/Skycom'
            config.write_text(json.dumps({'fast':{'path':str(fast)}}))
            args=SimpleNamespace(runtime=root,storage=root,storage_manager=root/'skycom',dry_run=True,port=18091)
            with patch.dict(os.environ,{'SKYCOM_STORAGE_CONFIG':str(config)}), \
                 patch.object(runtime.os.path,'ismount',return_value=True), \
                 patch.object(runtime.os,'chdir'), \
                 patch.object(runtime.subprocess,'check_output',return_value=runtime.REVISION+'\n'), \
                 patch.object(runtime.subprocess,'run',return_value=SimpleNamespace(returncode=0)), \
                 patch.object(runtime.os,'execv') as launch:
                runtime.serve(args)
                self.assertEqual(launch.call_args.args[1][1:6],['storage','run','Winnow-12B','--',runtime.sys.executable])
                config.write_text(json.dumps({'fast':{'path':str(root/'different')}}))
                launch.reset_mock()
                with self.assertRaisesRegex(RuntimeError,'does not own'):runtime.serve(args)
                launch.assert_not_called()
