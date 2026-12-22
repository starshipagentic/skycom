from pathlib import Path
import tempfile
import unittest
from skycom.bench_snapshot import capture,verify


class SourceSnapshotTests(unittest.TestCase):
    def test_snapshot_survives_checkout_edits_but_rejects_evidence_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);package=root/'pkg';package.mkdir();(package/'__init__.py').write_text('original')
            (package/'secret.env').write_text('must not copy')
            output=root/'source';hashes=capture(package,output)
            (package/'__init__.py').write_text('changed checkout')
            verify(output,hashes)
            self.assertFalse((output/'secret.env').exists())
            (output/'__init__.py').write_text('tampered')
            with self.assertRaises(ValueError):verify(output,hashes)

    def test_extra_python_file_invalidates_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);package=root/'pkg';package.mkdir();(package/'__init__.py').write_text('')
            output=root/'source';hashes=capture(package,output)
            (output/'surprise.py').write_text('')
            with self.assertRaises(ValueError):verify(output,hashes)
            with self.assertRaises(ValueError):capture(package,output)
