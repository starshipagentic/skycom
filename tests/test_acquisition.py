import hashlib
import io
import json
from pathlib import Path
from unittest.mock import patch
import unittest
import test_storage
from skycom import acquisition as acq


class AcquisitionTests(unittest.TestCase):
    tearDown = test_storage.StorageTests.tearDown

    def setUp(self):
        test_storage.StorageTests.setUp(self)
        self.volume.stop()
        from skycom import storage
        def volume(path):
            tier="fast" if Path(path)==self.fast else "archive"
            return {"mount":str(self.fast if tier=="fast" else self.cold),"uuid":tier,"pool":tier,
                    "total":1000000,"free":900000,"backup_headroom":0}
        self.volume=patch.object(storage,"volume",side_effect=volume);self.volume.start()

    def spec(self, payload=b'model-data'):
        return {'version':1,'revision':'a'*40,'files':[{'path':'nested/weights.bin',
            'bytes':len(payload),'digest':hashlib.sha256(payload).hexdigest(),
            'url':'https://example.org/repo/resolve/'+'a'*40+'/weights.bin'}]}

    def response(self, payload, status=200, headers=None):
        response=io.BytesIO(payload)
        response.geturl=lambda:'https://cdn.example.org/weights.bin'
        response.getcode=lambda:status
        response.headers=headers or {}
        return response

    def test_verified_download_archive_and_prune(self):
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            result=acq.fetch(self.cfg,'new-model',self.spec())
        root=Path(result['path'])
        self.assertEqual((root/'nested/weights.bin').read_bytes(),b'model-data')
        self.assertEqual(result['cache'],'none')
        from skycom import storage
        archived=storage.archive(self.cfg,'new-model')
        storage.prune(self.cfg,'new-model')
        self.assertTrue(Path(archived['path']).is_dir())

    def pressure_fixture(self):
        from skycom import storage
        archived=storage.archive(self.cfg,'model')
        storage.restore(self.cfg,archived['asset_id'],'old-working')
        checked=storage.checked
        def pressure(config,tier):
            result=checked(config,tier)
            if tier=='fast' and (self.fast/'old-working').exists():result['usable']=0
            return result
        return archived,patch.object(storage,'checked',side_effect=pressure)

    def test_opt_in_fetch_reclaims_then_downloads_and_preserves_archive(self):
        from skycom import storage
        archived,pressure=self.pressure_fixture()
        with pressure,storage.locked(),patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            result=acq.fetch(self.cfg,'new-model',self.spec(),reclaim=True)
        self.assertFalse((self.fast/'old-working').exists())
        self.assertTrue(self.source.exists())
        storage.verify(Path(archived['path']),json.loads((Path(archived['path'])/storage.MARKER).read_text()))
        self.assertEqual((Path(result['path'])/'nested/weights.bin').read_bytes(),b'model-data')
        receipt=json.loads(Path(result['reclamation']['receipt']).read_text())
        self.assertEqual(len(receipt['removed']),1)

    def test_failed_network_retains_reclamation_receipt_and_never_publishes(self):
        from skycom import storage
        archived,pressure=self.pressure_fixture()
        with pressure,storage.locked(),patch.object(acq.urllib.request,'urlopen',side_effect=OSError('offline')):
            with self.assertRaisesRegex(OSError,'offline'):acq.fetch(self.cfg,'failed',self.spec(),reclaim=True)
        self.assertFalse((self.fast/'failed').exists())
        receipts=list(storage.config_path().with_suffix('.reclamations').glob('*.json'))
        self.assertEqual(len(receipts),1)
        self.assertEqual(json.loads(receipts[0].read_text())['asset'],'failed')
        self.assertEqual(len(json.loads(receipts[0].read_text())['removed']),1)
        self.assertTrue(Path(archived['path']).exists())

    def test_default_fetch_never_reclaims(self):
        archived,pressure=self.pressure_fixture()
        with pressure,patch.object(acq.urllib.request,'urlopen') as network:
            with self.assertRaisesRegex(ValueError,'capacity'):acq.fetch(self.cfg,'new',self.spec())
            network.assert_not_called()
        self.assertTrue((self.fast/'old-working').exists())

    def test_fetch_archive_retains_matching_verified_bytes(self):
        from skycom import storage
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            result=acq.fetch(self.cfg,'retained-model',self.spec(),archive=True)
        self.assertEqual(result['identity'],result['archive']['identity'])
        self.assertEqual(json.loads(Path(result['receipt']).read_text())['state'],'retained')
        storage.verify(Path(result['archive']['path']),json.loads((Path(result['archive']['path'])/storage.MARKER).read_text()))
        self.assertTrue(Path(result['path']).exists())

    def test_archive_failure_preserves_download_and_recovery_receipt(self):
        from skycom import storage
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')),patch.object(storage,'archive',side_effect=OSError('drive disconnected')):
            with self.assertRaisesRegex(ValueError,'retry with skycom storage archive retained-model'):
                acq.fetch(self.cfg,'retained-model',self.spec(),archive=True)
        target=self.fast/'retained-model'
        self.assertEqual((target/'nested/weights.bin').read_bytes(),b'model-data')
        receipts=list(storage.config_path().with_suffix('.acquisitions').glob('*.json'))
        self.assertEqual(len(receipts),1)
        receipt=json.loads(receipts[0].read_text())
        self.assertEqual(receipt['state'],'downloaded-awaiting-archive')
        self.assertIn('disconnected',receipt['error'])
        recovered=storage.archive(self.cfg,'retained-model')
        self.assertEqual(recovered['identity'],receipt['download']['identity'])

    def test_archive_capacity_failure_precedes_network_and_cleanup(self):
        from skycom import storage
        checked=storage.checked
        def no_archive_space(config,tier):
            result=checked(config,tier)
            if tier=='archive':result['usable']=0
            return result
        with patch.object(storage,'checked',side_effect=no_archive_space),patch.object(storage,'reclaim') as cleanup,patch.object(acq.urllib.request,'urlopen') as network:
            with self.assertRaisesRegex(ValueError,'archive capacity'):
                acq.fetch(self.cfg,'new',self.spec(),archive=True,reclaim=True)
            cleanup.assert_not_called();network.assert_not_called()

    def test_overlong_and_corrupt_data_never_published(self):
        for payload in (b'model-data-extra',b'wrong-data'):
            with patch.object(acq.urllib.request,'urlopen',return_value=self.response(payload)):
                with self.assertRaises(ValueError):acq.fetch(self.cfg,'broken',self.spec())
            self.assertFalse((self.fast/'broken').exists())
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            acq.fetch(self.cfg,'broken',self.spec())
        self.assertTrue((self.fast/'broken').is_dir())

    def test_capacity_blocks_network_before_download(self):
        spec=self.spec();spec['files'][0]['bytes']=10000000
        with patch.object(acq.urllib.request,'urlopen') as network:
            with self.assertRaisesRegex(ValueError,'capacity'):acq.fetch(self.cfg,'large',spec)
            network.assert_not_called()

    def test_source_and_staging_validation(self):
        for path in ('../escape','nested/../escape','skycom-source.json','/tmp/escape','x.partial'):
            spec=self.spec();spec['files'][0]['path']=path
            with self.assertRaises(ValueError):acq.validate(spec)
        spec=self.spec();spec['files'][0]['url']='https://user:secret@example.org/a'
        with self.assertRaises(ValueError):acq.validate(spec)
        (self.fast/'.incoming-download-linked').symlink_to(self.source)
        with self.assertRaisesRegex(ValueError,'symlink'):acq.fetch(self.cfg,'linked',self.spec())

    def test_verified_file_reused_after_interruption(self):
        spec=self.spec();other=dict(spec['files'][0],path='second.bin');spec['files'].append(other)
        with patch.object(acq.urllib.request,'urlopen',side_effect=[self.response(b'model-data'),OSError('interrupted')]):
            with self.assertRaises(OSError):acq.fetch(self.cfg,'resume',spec)
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')) as network:
            acq.fetch(self.cfg,'resume',spec)
            self.assertEqual(network.call_count,1)

    def test_git_blob_hash(self):
        spec=self.spec();row=spec['files'][0]
        row.update(algorithm='git-blob-sha1',digest=hashlib.sha1(b'blob 10\0model-data').hexdigest())
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            acq.fetch(self.cfg,'git-object',spec)

    def stage_prefix(self,payload=b'model-'):
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(payload)):
            with self.assertRaisesRegex(ValueError,'checksum or size'):
                acq.fetch(self.cfg,'partial',self.spec())
        return self.fast/'.incoming-download-partial/nested/weights.bin'

    def test_partial_file_resumes_at_exact_offset_and_verifies(self):
        self.stage_prefix()
        response=self.response(b'data',206,{'Content-Range':'bytes 6-9/10'})
        with patch.object(acq.urllib.request,'urlopen',return_value=response) as network:
            result=acq.fetch(self.cfg,'partial',self.spec())
        self.assertEqual(network.call_args.args[0].get_header('Range'),'bytes=6-')
        self.assertEqual((Path(result['path'])/'nested/weights.bin').read_bytes(),b'model-data')

    def test_ignored_range_restarts_without_appending(self):
        self.stage_prefix()
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')):
            result=acq.fetch(self.cfg,'partial',self.spec())
        self.assertEqual((Path(result['path'])/'nested/weights.bin').read_bytes(),b'model-data')

    def test_invalid_range_or_encoding_preserves_partial(self):
        path=self.stage_prefix()
        for headers in [{'Content-Range':'bytes 0-3/10'},
                        {'Content-Range':'bytes 6-9/11'},
                        {'Content-Range':'bytes 6-9/10','Content-Encoding':'gzip'}]:
            with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'data',206,headers)):
                with self.assertRaises(ValueError):acq.fetch(self.cfg,'partial',self.spec())
            self.assertEqual(path.read_bytes(),b'model-')

    def test_corrupt_prefix_cannot_publish_and_next_attempt_restarts(self):
        self.stage_prefix(b'wrong-')
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'data',206,{'Content-Range':'bytes 6-9/10'})):
            with self.assertRaisesRegex(ValueError,'checksum'):acq.fetch(self.cfg,'partial',self.spec())
        self.assertFalse((self.fast/'partial').exists())
        with patch.object(acq.urllib.request,'urlopen',return_value=self.response(b'model-data')) as network:
            acq.fetch(self.cfg,'partial',self.spec())
        self.assertIsNone(network.call_args.args[0].get_header('Range'))

