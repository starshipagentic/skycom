import contextlib
import io
import subprocess
import unittest
from unittest.mock import patch

from skycom.lanes import ax


class NativeToolTests(unittest.TestCase):
    def invoke(self, args, results):
        output, error = io.StringIO(), io.StringIO()
        with patch.object(ax.sys, 'argv', ['ax'] + args), \
             patch.object(ax.subprocess, 'run', side_effect=results) as run, \
             patch.object(ax.time, 'sleep'), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            code = ax.main()
        return code, output.getvalue(), error.getvalue(), run.call_count

    def test_checkmark_is_not_enabled_state(self):
        for mark, selected in [('missing value', 'false'), ('', 'false'), ('✓', 'true')]:
            result = subprocess.CompletedProcess([], 0, f'mark=[{mark}] enabled=true\n', '')
            code, out, _, calls = self.invoke(['mark', 'Calculator', 'View', 'Scientific'], [result])
            self.assertEqual((code, calls), (0, 1))
            self.assertIn('selected=' + selected, out)

    def test_transient_read_retries_but_action_never_repeats(self):
        failed = subprocess.CompletedProcess([], 1, '', 'Invalid index. (-1719)')
        success = subprocess.CompletedProcess([], 0, 'mark=[✓] enabled=true\n', '')
        code, out, err, calls = self.invoke(['mark', 'Calculator', 'View', 'Scientific'], [failed, success])
        self.assertEqual((code, calls, err), (0, 2, ''))
        self.assertIn('selected=true', out)
        code, _, _, calls = self.invoke(['click', 'Calculator', 'View', 'Scientific'], [failed])
        self.assertEqual((code, calls), (1, 1))

    def test_persistent_read_failure_is_bounded_and_not_a_selection(self):
        failed = subprocess.CompletedProcess([], 1, '', 'Invalid index. (-1719)')
        code, out, err, calls = self.invoke(['mark', 'Calculator', 'View', 'Scientific'], [failed] * 4)
        self.assertEqual((code, calls), (1, 4))
        self.assertNotIn('selected=', out)
        self.assertIn('(-1719)', err)

    def test_permission_error_is_not_retried(self):
        failed = subprocess.CompletedProcess([], 1, '', 'Not authorized (-1743)')
        code, _, _, calls = self.invoke(['menu', 'Calculator', 'View'], [failed])
        self.assertEqual((code, calls), (1, 1))

    def test_invented_arguments_do_not_reach_applescript(self):
        for args in [['menus', 'Calculator', 'View'],
                     ['mark', 'Calculator', 'View', 'Scientific', 'selected=true'],
                     ['click', 'Calculator', 'View'], ['invented', 'Calculator']]:
            code, _, _, calls = self.invoke(args, [])
            self.assertEqual((code, calls), (2, 0))
