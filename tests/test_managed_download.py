import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('managed_download',Path(__file__).resolve().parents[1]/'bench/managed_download.py')
helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)

class ManagedDownloadTests(unittest.TestCase):
    def response(self,items,link=''):
        stream=io.BytesIO(json.dumps(items).encode());stream.headers={'Link':link};return stream

    def test_hub_pages_are_complete_and_pinned(self):
        rev='a'*40
        next_url=f'https://huggingface.co/api/models/org/repo/tree/{rev}?recursive=true&cursor=two'
        first={'type':'file','path':'config.json','size':2,'oid':'b'*40}
        second={'type':'file','path':'weights.bin','size':100,'oid':'c'*40,'lfs':{'oid':'d'*64}}
        with patch.object(helper.urllib.request,'urlopen',side_effect=[self.response([first],f'<{next_url}>; rel="next"'),self.response([second])]) as network:
            result=helper.hub_manifest('org/repo',rev)
        self.assertEqual(network.call_count,2)
        self.assertEqual([r['algorithm'] for r in result['files']],['git-blob-sha1','sha256'])
        self.assertTrue(all('/resolve/'+rev+'/' in r['url'] for r in result['files']))

    def test_unknown_pagination_is_not_silently_truncated(self):
        with patch.object(helper.urllib.request,'urlopen',return_value=self.response([], '<https://example.org>; rel="next"')):
            with self.assertRaisesRegex(ValueError,'pagination'):helper.hub_manifest('org/repo','a'*40)

    def test_wrong_legacy_store_does_not_download(self):
        with patch.object(helper.storage,'load',return_value={'fast':{'path':'/configured/fast'}}),patch.object(helper.acquisition,'fetch') as fetch:
            with self.assertRaisesRegex(ValueError,'configured fast'):helper.download('/other/path/model',{})
            fetch.assert_not_called()
