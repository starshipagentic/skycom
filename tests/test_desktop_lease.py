import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from skycom import desktop_lease
from skycom.procedures import CATALOG,execute

class DesktopLeaseTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.patch=patch.object(desktop_lease,'path',return_value=Path(self.tmp.name)/'desktop.lock');self.patch.start();self.addCleanup(self.patch.stop)
 def test_held_lock_blocks_before_receipt_or_native_action(self):
  procedure=CATALOG['macos-appearance-dark-v1'];facts=dict.fromkeys(procedure['requires'],True)
  root=Path(self.tmp.name)/'receipts'
  import fcntl
  with desktop_lease.path().open('w') as holder,patch('skycom.native_appearance.set_dark') as action:
   fcntl.flock(holder,fcntl.LOCK_EX|fcntl.LOCK_NB)
   with self.assertRaisesRegex(RuntimeError,'no UI action dispatched'):execute(procedure,facts,root=root)
   action.assert_not_called()
  self.assertFalse(root.exists())
 def test_exception_releases_lock(self):
  with self.assertRaises(ValueError):
   with desktop_lease.acquire():raise ValueError('test')
  with desktop_lease.acquire():pass
 def test_background_procedure_is_not_blocked_by_desktop_lease(self):
  calls=[]
  operation=desktop_lease.serialized(lambda procedure:calls.append(procedure['id']))
  with desktop_lease.acquire():operation({'id':'keychain-disposable-roundtrip-v1'})
  self.assertEqual(calls,['keychain-disposable-roundtrip-v1'])

 def test_nested_session_reuses_descriptor_and_other_thread_is_blocked(self):
  import threading
  errors=[]
  def other():
   try:
    with desktop_lease.acquire():pass
   except RuntimeError:errors.append('busy')
  with desktop_lease.acquire():
   first=desktop_lease.current_fd()
   with desktop_lease.acquire():self.assertEqual(desktop_lease.current_fd(),first)
   worker=threading.Thread(target=other);worker.start();worker.join()
   self.assertEqual(errors,['busy'])
  self.assertIsNone(desktop_lease.current_fd())

 def test_child_adopts_same_open_lock_without_releasing_parent(self):
  import os,subprocess,sys
  child="from pathlib import Path; from skycom import desktop_lease as d; d.path=lambda:Path(__import__('sys').argv[1])\nwith d.acquire():\n print('owned')"
  with desktop_lease.acquire():
   env=dict(os.environ);fds=desktop_lease.inherit(env)
   result=subprocess.run([sys.executable,'-c',child,str(desktop_lease.path())],env=env,pass_fds=fds,capture_output=True,text=True)
   self.assertEqual(result.returncode,0,result.stderr);self.assertEqual(result.stdout.strip(),'owned')
   probe=subprocess.run([sys.executable,'-c',child,str(desktop_lease.path())],capture_output=True,text=True)
   self.assertNotEqual(probe.returncode,0)
  probe=subprocess.run([sys.executable,'-c',child,str(desktop_lease.path())],capture_output=True,text=True)
  self.assertEqual(probe.returncode,0,probe.stderr)
