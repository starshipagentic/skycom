import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import patch
from skycom.private_fill import read_private_input, main


class PrivateInputTests(unittest.TestCase):
    def test_pipe_preserves_exact_bytes_without_output(self):
        r,w = os.pipe()
        try:
            os.write(w,b'synthetic-special-!\n');os.close(w)
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(read_private_input(r),'synthetic-special-!\n')
            self.assertEqual(output.getvalue(),'')
        finally:
            os.close(r)

    def test_no_tty_does_not_fall_back_to_echoed_input(self):
        with patch('sys.stdin.isatty',return_value=False):
            with self.assertRaisesRegex(ValueError,'interactive terminal'):
                read_private_input()

    def test_regular_file_not_accepted_as_input_pipe(self):
        with tempfile.TemporaryFile() as f:
            with self.assertRaisesRegex(ValueError,'readable pipe'):
                read_private_input(f.fileno())

    def test_cli_never_outputs_credential(self):
        with patch('skycom.private_fill.read_private_input',return_value='PRIVATE_SENTINEL'), patch('skycom.private_fill.fill',return_value={'filled':True,'status':'filled','submitted':False}) as fill, contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(['--profile-label','Test','--tab-id','123','--origin','https://example.test','--ref','r3']),0)
        self.assertEqual(fill.call_args.args[-1],'PRIVATE_SENTINEL')
        self.assertNotIn('PRIVATE_SENTINEL',output.getvalue())
        self.assertIn('"submitted": false',output.getvalue())
