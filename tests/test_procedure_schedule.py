import contextlib,io,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess
from skycom import procedure_schedule as schedule

class ScheduleTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.folder=Path(self.tmp.name)
  replacement=patch.object(schedule,'paths',return_value=(self.folder/'job.plist',self.folder/'logs'))
  replacement.start();self.addCleanup(replacement.stop)

 def test_spec_preserves_venv_and_never_forces_restart(self):
  spec=schedule.specification('/venv/bin/python','/checkout','/private/logs')
  self.assertEqual(spec['ProgramArguments'],['/venv/bin/python','-m','skycom.procedure_schedule','tick'])
  self.assertEqual(spec['StartInterval'],86400);self.assertFalse(spec['RunAtLoad'])
  self.assertNotIn('KeepAlive',spec)
 def test_tick_has_fixed_nondesktop_scope_and_no_secret_parameters(self):
  with patch('skycom.procedure_maintenance.maintain',return_value={'id':'cycle','status':'healthy','seconds':1}) as maintain,contextlib.redirect_stdout(io.StringIO()):
   self.assertEqual(schedule.tick(),0)
  self.assertEqual(maintain.call_args.args[0],['keychain-disposable-roundtrip-v1'])
  self.assertEqual(maintain.call_args.kwargs,{'refresh_after_seconds':86400})
 def test_failed_bootstrap_removes_only_new_definition(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'agents/job.plist';logs=Path(tmp)/'logs'
   with patch.object(schedule,'paths',return_value=(path,logs)),patch.object(schedule,'launch',return_value=CompletedProcess([],1,'','')):
    with self.assertRaisesRegex(RuntimeError,'bootstrap'):schedule.install()
   self.assertFalse(path.exists())
 def test_existing_definition_is_never_overwritten(self):
  with tempfile.TemporaryDirectory() as tmp:
   path=Path(tmp)/'job.plist';path.write_text('existing')
   with patch.object(schedule,'paths',return_value=(path,Path(tmp)/'logs')),patch.object(schedule,'launch') as launch:
    with self.assertRaisesRegex(ValueError,'already exists'):schedule.install()
    launch.assert_not_called()
   self.assertEqual(path.read_text(),'existing')

 @patch.object(schedule,'permission_preflight',return_value={'ready':True})
 def test_configured_console_scope_reaches_maintenance(self,preflight):
  schedule.configure([schedule.ALLOWED,'chrome-console-capture-v1'],'Travis')
  with patch('skycom.procedure_maintenance.maintain',return_value={'id':'cycle','status':'healthy','seconds':1}) as maintain,contextlib.redirect_stdout(io.StringIO()):
   self.assertEqual(schedule.tick(),0)
  self.assertEqual(maintain.call_args.args[0],[schedule.ALLOWED,'chrome-console-capture-v1'])
  self.assertEqual(maintain.call_args.kwargs['parameters'],{'chrome-console-capture-v1':{'profile':'Travis'}})
  self.assertEqual((self.folder/'logs/scope.json').stat().st_mode&0o777,0o600)
 def test_invalid_configuration_preserves_previous_scope(self):
  schedule.configure([schedule.ALLOWED])
  for allowed,profile in [([],None),(['gmail-unsent-draft-v1'],None),(['chrome-console-capture-v1'],None),([schedule.ALLOWED],'Travis')]:
   with self.assertRaises(ValueError):schedule.configure(allowed,profile)
   self.assertEqual(schedule.configured_scope(),{'allowed':[schedule.ALLOWED],'profile':None})
 def test_tampered_configuration_does_not_execute(self):
  schedule.configure([schedule.ALLOWED]);path=self.folder/'logs/scope.json'
  path.chmod(0o644)
  with patch('skycom.procedure_maintenance.maintain') as maintain:
   with self.assertRaises(ValueError):schedule.tick()
   maintain.assert_not_called()
  path.unlink();target=self.folder/'target';target.write_text('{}');path.symlink_to(target)
  with self.assertRaises(OSError):schedule.configured_scope()

 def test_missing_background_permission_stops_before_regression_or_ui(self):
  import json
  schedule.configure(['chrome-console-capture-v1'],'Travis')
  with patch.object(schedule,'permission_preflight',return_value={'ready':False,'accessibility_trusted':False}),patch('skycom.procedure_maintenance.maintain') as maintain,contextlib.redirect_stdout(io.StringIO()):
   self.assertEqual(schedule.tick(),2)
   maintain.assert_not_called()
  record=json.loads((self.folder/'logs/last-tick.json').read_text())
  self.assertEqual(record['status'],'prerequisite_missing')
  self.assertNotIn('cycle_id',record)
  self.assertEqual((self.folder/'logs/last-tick.json').stat().st_mode&0o777,0o600)
 def test_keychain_does_not_require_accessibility(self):
  self.assertTrue(schedule.permission_preflight([schedule.ALLOWED])['ready'])
  self.assertFalse(schedule.permission_preflight([schedule.ALLOWED])['accessibility_required'])
