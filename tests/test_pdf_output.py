import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.lanes.pdfio import check_output, write_pdf


class PDFOutputTests(unittest.TestCase):
    def test_source_aliases_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'source.pdf';source.write_bytes(b'original')
            hard=root/'hard.pdf';os.link(source,hard)
            link=root/'link.pdf';link.symlink_to(source)
            for destination in (source, hard, link):
                with self.subTest(destination=destination.name), self.assertRaises(ValueError):
                    check_output(source,destination)
            self.assertEqual(source.read_bytes(),b'original')

    def test_failed_write_preserves_existing_output_and_cleans_temporary(self):
        class Writer:
            def write(self,stream):
                stream.write(b'partial')
                raise OSError('simulated disk full')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'source.pdf';out=root/'out.pdf'
            source.write_bytes(b'input');out.write_bytes(b'previous complete output')
            with self.assertRaisesRegex(OSError,'disk full'):write_pdf(Writer(),source,out)
            self.assertEqual(source.read_bytes(),b'input')
            self.assertEqual(out.read_bytes(),b'previous complete output')
            self.assertEqual(sorted(p.name for p in root.iterdir()),['out.pdf','source.pdf'])

    def test_replace_failure_and_success(self):
        class Writer:
            def write(self,stream):stream.write(b'completed output')
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'source.pdf';out=root/'out.pdf';source.write_bytes(b'input')
            with patch('skycom.lanes.pdfio.os.replace',side_effect=PermissionError('refused')):
                with self.assertRaises(PermissionError):write_pdf(Writer(),source,out)
            self.assertFalse(out.exists())
            self.assertEqual(list(root.iterdir()),[source])
            write_pdf(Writer(),source,out)
            self.assertEqual(out.read_bytes(),b'completed output')
            self.assertEqual(out.stat().st_mode & 0o777,0o600)
            self.assertEqual(source.read_bytes(),b'input')
