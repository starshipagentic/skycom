import hashlib,io,shutil,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from skycom import app_install as app

class InstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.home=Path(self.tmp.name)
        self.stack=__import__('contextlib').ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(Path,'home',return_value=self.home))
        self.disk=self.stack.enter_context(patch.object(app.shutil,'disk_usage',return_value=SimpleNamespace(free=100*1024**3)))
        payload=b'pinned installer bytes';self.payload=payload
        self.stack.enter_context(patch.object(app,'SHA256',hashlib.sha256(payload).hexdigest()))
        self.stack.enter_context(patch.object(app,'ARCHIVE_BYTES',len(payload)))
        cache=self.home/'Library/Caches/Homebrew/downloads';cache.mkdir(parents=True)
        self.archive=cache/'hash--ente-auth-v4.4.25.dmg';self.archive.write_bytes(payload)

    def test_low_space_blocks_before_network_or_mount(self):
        self.disk.return_value=SimpleNamespace(free=app.RESERVE_BYTES)
        with patch.object(app,'run') as run,patch.object(app.urllib.request,'urlopen') as fetch:
            with self.assertRaisesRegex(ValueError,'reserve'):app.install(download=True)
            run.assert_not_called();fetch.assert_not_called()

    def test_bad_checksum_never_mounts_or_copies(self):
        self.archive.write_bytes(b'changed installer')
        with patch.object(app,'run') as run:
            with self.assertRaisesRegex(ValueError,'checksum'):app.install()
            run.assert_not_called()

    def test_download_is_verified_before_mounting(self):
        response=io.BytesIO(b'wrong bytes');response.url='https://example.test/pinned'
        with patch.object(app.urllib.request,'urlopen',return_value=response),patch.object(app,'run') as run:
            with self.assertRaisesRegex(ValueError,'checksum'):app.install(download=True)
            run.assert_not_called()

    def test_verification_failure_still_detaches_owned_installer(self):
        calls=[]
        def run(*args):
            calls.append(args)
            if 'attach' in args:
                mount=Path(args[args.index('-mountpoint')+1]);(mount/'Ente Auth.app').mkdir();(mount/'Ente Auth.app/payload').write_text('app')
            if args[0]=='/usr/bin/ditto':shutil.copytree(args[1],args[2],dirs_exist_ok=True)
            return SimpleNamespace(stderr=b'')
        with patch.object(app,'run',side_effect=run),patch.object(app,'verify_bundle',side_effect=[True,ValueError('signature changed')]):
            with self.assertRaisesRegex(ValueError,'signature'):app.install()
        self.assertEqual(calls[-1][1],'detach')
        destination=next(args[2] for args in calls if args[0]=='/usr/bin/ditto')
        self.assertTrue(Path(destination).is_relative_to(self.home/'.local/state/skycom/app-installs'))

    def test_existing_authenticator_blocks_launch_before_install_effects(self):
        with patch.object(app,'running_apps',return_value=[object()]),patch.object(app,'run') as run:
            with self.assertRaisesRegex(ValueError,'existing Ente'):app.install(download=True,launch=True)
            run.assert_not_called()
        self.assertFalse((self.home/'.local/state/skycom/app-installs').exists())

    def test_launch_reads_only_exact_copy_window_and_quits_owned_process(self):
        from unittest.mock import Mock
        target=self.home/'Ente Auth.app';owned=Mock()
        owned.bundleURL.return_value.path.return_value=str(target)
        owned.processIdentifier.return_value=123;owned.terminate.return_value=True;owned.isTerminated.return_value=True
        with patch.object(app,'running_apps',side_effect=[[],[owned]]),patch.object(app,'verify_bundle',return_value=True),patch.object(app,'run') as run,patch('skycom.native_app.frontmost_application',return_value=None),patch('ApplicationServices.AXUIElementCreateApplication',return_value='root'),patch('skycom.lanes.dlaya.attr',return_value=['window']):
            result=app.launch_check(target)
        self.assertTrue(result['launch_window_verified']);owned.terminate.assert_called_once()
        run.assert_called_once_with('/usr/bin/open','-a',str(target.resolve()))

    def test_install_connects_launch_stage_and_checks_its_result(self):
        def run(*args):
            if 'attach' in args:
                mount=Path(args[args.index('-mountpoint')+1]);(mount/'Ente Auth.app').mkdir();(mount/'Ente Auth.app/payload').write_text('app')
            if args[0]=='/usr/bin/ditto':shutil.copytree(args[1],args[2],dirs_exist_ok=True)
            return SimpleNamespace(stderr=b'')
        with patch.object(app,'run',side_effect=run),patch.object(app,'verify_bundle',return_value=True),patch.object(app,'running_apps',return_value=[]),patch.object(app,'launch_check',return_value={'launched':True,'launch_window_verified':True}) as launch:
            result=app.install(launch=True)
        launch.assert_called_once_with(Path(result['installed_path']))
        self.assertTrue(result['requested_launch_verified']);self.assertTrue(result['installer_detached'])
