import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom.cmux_setup import automation_edit,prepare_config
from skycom.terminal_recipe import Cmux


class CmuxSetupTests(unittest.TestCase):
    def test_jsonc_comments_and_other_settings_preserved(self):
        original='''{ // keep this\n "automation": {"portBase": 9200, /* socket */ "socketControlMode": "cmuxOnly",}, "theme": "a,}",}'''
        updated,changed=automation_edit(original)
        self.assertTrue(changed)
        self.assertEqual(updated,original.replace('"cmuxOnly"','"automation"'))
        self.assertEqual(automation_edit(updated),(updated,False))

    def test_existing_object_and_new_object(self):
        for original in ('{}','{"theme":"dark"}','{"automation":{}}','{"automation":{"portBase":9000}}'):
            updated,changed=automation_edit(original)
            self.assertTrue(changed)
            self.assertEqual(automation_edit(updated),(updated,False))

    def test_explicit_restrictions_and_invalid_files_preserved(self):
        for original in ('{"automation":{"socketControlMode":"off"}}','{"automation":{"socketControlMode":"password"}}','{"automation":{},"automation":{}}','{bad}', '{"automation":null}'):
            with self.assertRaises(ValueError):automation_edit(original)

    def test_backup_and_idempotence(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)/'cmux.json';original='{/* retained */}';p.write_text(original)
            first=prepare_config(p)
            self.assertEqual(Path(first['backup']).read_text(),original)
            self.assertFalse(prepare_config(p)['changed'])
            self.assertEqual(len(list(p.parent.glob('*.bak'))),1)

    def test_user_operation_never_replayed(self):
        client=Cmux()
        with patch.object(client,'_raw',side_effect=[{},RuntimeError('mutation connection lost')]) as raw, patch('skycom.cmux_setup.recover') as repair:
            with self.assertRaises(RuntimeError):client.call('workspace.create',{})
            self.assertEqual([c.args[0] for c in raw.call_args_list],['system.ping','workspace.create'])
            repair.assert_not_called()

    def test_missing_cmux_never_writes_configuration(self):
        client=Cmux();client.binary='/nonexistent/skycom-test-cmux'
        with patch('skycom.cmux_setup.recover') as repair:
            with self.assertRaises(FileNotFoundError):client.call('system.identify',{})
            repair.assert_not_called()

    def test_recovery_retries_probe_before_dispatching_once(self):
        client=Cmux()
        with patch.object(client,'_raw',side_effect=[RuntimeError('broken'),RuntimeError('still restricted'),{}, {'created':True}]) as raw, patch('skycom.cmux_connection.diagnose',return_value={'kind':'ancestry_restricted'}), patch('skycom.cmux_setup.recover',return_value={'changed':True}), patch('skycom.cmux_setup.restart_listener') as restart:
            self.assertEqual(client.call('workspace.create',{}),{'created':True})
            self.assertEqual([c.args[0] for c in raw.call_args_list],['system.ping','system.ping','system.ping','workspace.create'])
            restart.assert_called_once()
            self.assertTrue(client.recovery['listener_restarted'])
