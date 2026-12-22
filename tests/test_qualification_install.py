import tempfile,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from skycom.qualification_install import readback_and_cleanup

class InstallerQualificationTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name)
  p=patch.object(Path,'home',return_value=self.home);p.start();self.addCleanup(p.stop)
  self.app=self.home/'.local/state/skycom/app-installs/ente-4.4.25-test/Ente Auth.app';self.app.mkdir(parents=True)
  self.receipt={'installed_path':str(self.app),'verified':True}
 def test_verified_copy_removed_after_independent_readback(self):
  with patch('skycom.qualification_install.running_apps',return_value=[]),patch('skycom.qualification_install.verify_bundle',return_value=True) as check:
   self.assertTrue(readback_and_cleanup(self.receipt));check.assert_called_once_with(self.app)
  self.assertFalse(self.app.parent.exists())
 def test_running_copy_is_never_deleted(self):
  app=Mock();app.bundleURL.return_value.path.return_value=str(self.app)
  with patch('skycom.qualification_install.running_apps',return_value=[app]):
   with self.assertRaisesRegex(ValueError,'running'):readback_and_cleanup(self.receipt)
  self.assertTrue(self.app.exists())
 def test_outside_path_or_failed_receipt_is_not_deleted(self):
  with patch('skycom.qualification_install.running_apps',return_value=[]),patch('skycom.qualification_install.verify_bundle',return_value=True):
   for receipt in ({'installed_path':'/Applications/Ente Auth.app','verified':True},dict(self.receipt,verified=False)):
    with self.assertRaises(ValueError):readback_and_cleanup(receipt)
  self.assertTrue(self.app.exists())

 def test_cli_status_uses_exact_installer_mode(self):
  import contextlib,io
  from skycom import procedures
  with patch('skycom.procedure_qualification.status',return_value={'qualified':True}) as status,contextlib.redirect_stdout(io.StringIO()):
   procedures.main(['status','ente-auth-install-check-v1','--launch'])
  self.assertEqual(status.call_args.kwargs['parameters'],{'download':False,'launch':True})
