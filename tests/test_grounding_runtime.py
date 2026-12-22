import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import grounding_runtime as runtime


class GroundingRuntimeTests(unittest.TestCase):
    def test_launch_plan_verifies_files_and_keeps_storage_lease(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);files={}
            for name in runtime.FILES:
                (root/name).write_text('fixture');files[name]=hashlib.sha256(b'fixture').hexdigest()
            (root/'runtime-manifest.json').write_text(json.dumps({'model_revision':runtime.REVISION,'files':files}))
            args=SimpleNamespace(runtime=root,python=Path(sys.executable),manager=Path(sys.executable),asset='model',port=12345)
            command=runtime.plan(args)
            self.assertEqual(command[1:5],['storage','run','model','--'])
            launcher=root/'venv-python'
            launcher.symlink_to(sys.executable)
            args.python=launcher
            self.assertEqual(runtime.plan(args)[5],str(launcher))
            (root/'grounding_server.py').write_text('changed')
            with self.assertRaisesRegex(ValueError,'differs'):runtime.plan(args)

    def test_health_requires_expected_protocol_and_revision(self):
        good={'ready':True,'protocol':'skycom-grounding-v1','revision':runtime.REVISION,'executes_actions':False}
        for change in [{'protocol':'other'},{'revision':'bad'},{'executes_actions':True},{'ready':False}]:
            opener=Mock();opener.open.return_value=io.BytesIO(json.dumps(dict(good,**change)).encode())
            with patch.object(runtime.urllib.request,'build_opener',return_value=opener):
                with self.assertRaises(RuntimeError):runtime.ready(12345)
        opener=Mock();opener.open.return_value=io.BytesIO(json.dumps(good).encode())
        with patch.object(runtime.urllib.request,'build_opener',return_value=opener):
            self.assertTrue(runtime.ready(12345)['ready'])
