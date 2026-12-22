import io
import unittest
from unittest.mock import patch
from skycom.lanes import ax


class ScriptInputTests(unittest.TestCase):
    def test_empty_stdin_never_executes_inline_argument(self):
        with patch('sys.argv',['ax','run','-','return 2']),patch('sys.stdin',io.StringIO('')),patch('subprocess.run') as run,patch('sys.stderr',io.StringIO()) as error:
            self.assertEqual(ax.main(),2)
        run.assert_not_called()
        self.assertIn('parameters, not source',error.getvalue())

    def test_source_and_parameters_remain_distinct(self):
        with patch('sys.argv',['ax','run','-','sample']),patch('sys.stdin',io.StringIO('on run argv\nreturn item 1 of argv\nend run')),patch('subprocess.run') as run:
            run.return_value.returncode=0
            self.assertEqual(ax.main(),0)
        self.assertEqual(run.call_args.args[0][-2:],['-','sample'])
        self.assertIn('on run argv',run.call_args.kwargs['input'])
