import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.benchmark import measurement_active

class MeasurementLeaseTests(unittest.TestCase):
    def check(self,payload,error=None):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'lock';path.write_text(json.dumps(payload))
            with patch('skycom.benchmark.os.kill',side_effect=error):
                return measurement_active(path)

    def test_missing_owner_does_not_block(self):
        self.assertFalse(self.check({'pid':123},ProcessLookupError()))

    def test_live_owner_blocks(self):
        self.assertTrue(self.check({'pid':123}))

    def test_uninspectable_owner_blocks(self):
        self.assertTrue(self.check({'pid':123},PermissionError()))

    def test_unknown_owner_blocks(self):
        for payload in ({},{'pid':True},{'pid':-1},[]):
            self.assertTrue(self.check(payload))
