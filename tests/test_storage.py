import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name).resolve()
        self.fast=self.root/'fast';self.cold=self.root/'archive'
        self.fast.mkdir();self.cold.mkdir()
        self.cfg={k:{'path':str(p),'uuid':k,'mount':str(p),'reserve_bytes':100,'reserve_fraction':.1}
                  for k,p in [('fast',self.fast),('archive',self.cold)]}
        def volume(path):
            path=Path(path)
            tier='fast' if path==self.fast or self.fast in path.parents else 'archive'
            return {'mount':str(self.fast if tier=='fast' else self.cold),'uuid':tier,'pool':tier,
                    'total':10000,'free':9000,'backup_headroom':500 if tier=='archive' else 0}
        self.volume=patch.object(storage,'volume',side_effect=volume);self.volume.start()
        self.env=patch.dict(os.environ,{'SKYCOM_STORAGE_CONFIG':str(self.root/'config.json')});self.env.start()
        self.output=contextlib.redirect_stdout(io.StringIO());self.output.__enter__()
        self.source=self.fast/'model';self.source.mkdir()
        (self.source/'weights.bin').write_bytes(b'weights'*30)
        (self.source/'provenance.json').write_text('{"revision":"pinned"}')

    def tearDown(self):
        self.output.__exit__(None,None,None);self.env.stop();self.volume.stop();self.temp.cleanup()

    def test_archive_restore_verified_and_original_preserved(self):
        result=storage.archive(self.cfg,'model')
        self.assertTrue(result['source_preserved'])
        self.assertTrue((self.source/'weights.bin').exists())
        restored=storage.restore(self.cfg,result['asset_id'],'restored')
        self.assertEqual((Path(restored['path'])/'weights.bin').read_bytes(),(self.source/'weights.bin').read_bytes())
        again=storage.archive(self.cfg,'model')
        self.assertTrue(again['reused'])

    def test_reclaim_rechecks_actual_space_and_preserves_leased_copy(self):
        archived=storage.archive(self.cfg,'model')
        for asset in ('active','old','new'):
            storage.restore(self.cfg,archived['asset_id'],asset)
        os.utime(self.fast/'old'/storage.MARKER,(10,10))
        os.utime(self.fast/'new'/storage.MARKER,(20,20))
        os.utime(self.fast/'active'/storage.MARKER,(1,1))
        checked=storage.checked
        def capacity(config,tier):
            status=checked(config,tier)
            if tier=='fast':status['usable']=0 if (self.fast/'old').exists() else 1000
            return status
        with storage.asset_lease('active') as fd,patch.object(storage,'checked',side_effect=capacity):
            os.utime(fd,(1,1))
            result=storage.reclaim(self.cfg,500)
        self.assertTrue(result['admitted'])
        self.assertEqual([Path(r['removed']).name for r in result['removed']],['old'])
        self.assertTrue(any(r['name']=='active' and 'in use' in r['reason'] for r in result['skipped']))
        self.assertTrue((self.fast/'active').exists());self.assertTrue((self.fast/'new').exists())
        self.assertTrue(self.source.exists());self.assertTrue(Path(archived['path']).exists())

    def test_reclaim_does_not_count_removed_bytes_as_free_space(self):
        self.restored()
        checked=storage.checked
        def capacity(config,tier):
            status=checked(config,tier)
            if tier=='fast':status['usable']=0
            return status
        with patch.object(storage,'checked',side_effect=capacity):result=storage.reclaim(self.cfg,500)
        self.assertFalse(result['admitted'])
        self.assertEqual(len(result['removed']),1)
        self.assertTrue(self.source.exists())

    def test_impossible_capacity_request_removes_nothing(self):
        self.restored()
        result=storage.reclaim(self.cfg,100000)
        self.assertFalse(result['admitted']);self.assertEqual(result['removed'],[])
        self.assertTrue((self.fast/'working').exists())

    def test_reclaim_skips_corrupted_retained_archive(self):
        archived=self.restored();(Path(archived['path'])/'weights.bin').write_bytes(b'corrupt')
        checked=storage.checked
        def capacity(config,tier):
            status=checked(config,tier)
            if tier=='fast':status['usable']=0
            return status
        with patch.object(storage,'checked',side_effect=capacity):result=storage.reclaim(self.cfg,1)
        self.assertFalse(result['admitted']);self.assertEqual(result['removed'],[])
        self.assertTrue((self.fast/'working').exists())

    def test_inventory_does_not_claim_fresh_verification(self):
        storage.archive(self.cfg,'model')
        with patch.object(storage,'digest',side_effect=AssertionError('inventory must not rehash models')):
            listing=storage.inventory(self.cfg)
        self.assertEqual(listing['archive'][0]['state'],'manifest-recorded')
        self.assertEqual(listing['fast'][0]['state'],'existing-unmanaged')

    def restored(self):
        archived=storage.archive(self.cfg,'model')
        storage.restore(self.cfg,archived['asset_id'],'working')
        return archived

    def test_lease_prevents_prune_until_released(self):
        archived=self.restored()
        with storage.asset_lease('working'):
            with self.assertRaisesRegex(ValueError,'in use'): storage.prune(self.cfg,'working')
        result=storage.prune(self.cfg,'working')
        self.assertEqual(result['retained'],archived['path'])
        self.assertFalse((self.fast/'working').exists())
        self.assertTrue(self.source.exists())

    def test_prune_preserves_originals_changed_copies_and_last_copy(self):
        with self.assertRaisesRegex(ValueError,'existing originals'): storage.prune(self.cfg,'model')
        archived=self.restored()
        (self.fast/'working'/'extra').write_text('user data')
        with self.assertRaisesRegex(ValueError,'checksum'): storage.prune(self.cfg,'working')
        (self.fast/'working'/'extra').unlink()
        (Path(archived['path'])/'weights.bin').write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'no verified'): storage.prune(self.cfg,'working')
        self.assertTrue((self.fast/'working').exists())

    def test_unpublished_archive_is_not_a_cleanup_source(self):
        archived=self.restored()
        path=Path(archived['path'])
        path.rename(path.with_name('.incoming-'+path.name))
        with self.assertRaisesRegex(ValueError,'no verified'):storage.prune(self.cfg,'working')
        self.assertTrue((self.fast/'working').exists())

    def test_real_child_holds_inherited_lease(self):
        import subprocess,sys
        self.restored()
        with storage.asset_lease('working') as fd:
            child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'],pass_fds=(fd,))
        try:
            with self.assertRaisesRegex(ValueError,'in use'): storage.prune(self.cfg,'working')
        finally:
            child.terminate();child.wait(timeout=5)
        storage.prune(self.cfg,'working')

    def test_leased_command_receives_model_path_and_returns_its_status(self):
        import sys
        self.restored()
        command=[sys.executable,'-c','import os,sys; sys.exit(7 if os.path.isdir(os.environ["SKYCOM_MODEL_PATH"]) and os.environ.get("SKYCOM_MODEL_LEASE_FD") else 8)']
        with storage.locked():
            self.assertEqual(storage.leased_run(self.cfg,'working',command),7)
        storage.prune(self.cfg,'working')

    def test_corrupt_archive_cannot_restore(self):
        result=storage.archive(self.cfg,'model')
        (Path(result['path'])/'weights.bin').write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError,'checksum'):storage.restore(self.cfg,result['asset_id'],'restored')
        self.assertFalse((self.fast/'restored').exists())

    def test_shared_backup_growth_is_reserved(self):
        state=storage.checked(self.cfg,'archive')
        self.assertEqual(state['reserve'],1500)
        self.assertEqual(state['usable'],7500)
        with self.assertRaisesRegex(ValueError,'insufficient'):storage.admit(self.cfg,'archive',7501)

    def test_missing_or_changed_mount_never_makes_destination(self):
        self.cfg['archive']['uuid']='original-volume'
        with self.assertRaisesRegex(ValueError,'missing or changed'):storage.archive(self.cfg,'model')
        self.assertEqual(list(self.cold.iterdir()),[])

    def test_interruption_preserves_source_and_resumes_verified_files(self):
        original=storage.verify
        with patch.object(storage,'verify',side_effect=RuntimeError('interrupted during verification')):
            with self.assertRaises(RuntimeError):storage.archive(self.cfg,'model')
        self.assertTrue((self.source/'weights.bin').exists())
        self.assertEqual(len(list(self.cold.glob('.incoming-*'))),1)
        result=storage.archive(self.cfg,'model')
        self.assertTrue(Path(result['path']).is_dir())
        self.assertFalse(list(self.cold.glob('.incoming-*')))

    def test_source_change_during_transfer_never_publishes(self):
        expected=storage.manifest(self.source)
        (self.source/'weights.bin').write_bytes(b'different')
        with self.assertRaisesRegex(ValueError,'source bytes differ'):
            storage.copy_verified(self.cfg,'archive',self.source,self.cold/'changed',expected)
        self.assertFalse((self.cold/'changed').exists())

    def test_partial_or_symlink_source_is_not_an_archive(self):
        (self.source/'download.partial').write_bytes(b'partial')
        with self.assertRaisesRegex(ValueError,'unfinished'):storage.archive(self.cfg,'model')
        (self.source/'download.partial').unlink()
        (self.source/'linked').symlink_to(self.source/'weights.bin')
        with self.assertRaisesRegex(ValueError,'symlink'):storage.archive(self.cfg,'model')

    def test_extra_file_and_manifest_tampering_are_detected(self):
        expected=storage.manifest(self.source)
        (self.source/'extra').write_text('extra')
        with self.assertRaisesRegex(ValueError,'checksum'):storage.verify(self.source,expected)
        expected['files'][0]['path']='../escape'
        with self.assertRaisesRegex(ValueError,'manifest path'):storage.valid_manifest(expected)

    def test_storage_mutations_have_one_writer(self):
        with storage.locked():
            with self.assertRaisesRegex(ValueError,'another Skycom'):
                with storage.locked():pass

    def test_no_implicit_reconfiguration(self):
        config=storage.configure(self.fast,self.cold)
        self.assertEqual(config['archive']['uuid'],'archive')
        with self.assertRaisesRegex(ValueError,'already configured'):storage.configure(self.fast,self.cold)

    def test_external_use_between_volume_checks_stops_before_writing_chunk(self):
        from types import SimpleNamespace
        expected=storage.manifest(self.source)
        with patch.object(storage.shutil,'disk_usage',return_value=SimpleNamespace(free=100)):
            with self.assertRaisesRegex(ValueError,'consumed the destination reserve'):
                storage.copy_verified(self.cfg,'archive',self.source,self.cold/'full',expected)
        self.assertFalse((self.cold/'full').exists())
        self.assertEqual((self.source/'weights.bin').read_bytes(),b'weights'*30)

    def test_capacity_rechecked_during_copy(self):
        expected=storage.manifest(self.source)
        with patch.object(storage,'admit',side_effect=[{},ValueError('external use exhausted reserve')]):
            with self.assertRaisesRegex(ValueError,'external use'):
                storage.copy_verified(self.cfg,'archive',self.source,self.cold/'full',expected)
        self.assertFalse((self.cold/'full').exists())
        self.assertTrue((self.source/'weights.bin').exists())
