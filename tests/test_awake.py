import unittest
from unittest.mock import patch, Mock
from skycom.awake import keep_awake


class AwakeTests(unittest.TestCase):
    @patch('skycom.awake.sys.platform', 'darwin')
    @patch.dict('os.environ', {}, clear=True)
    @patch('skycom.awake.subprocess.Popen')
    def test_nested_exception_releases_only_owned_process(self, popen):
        child = Mock(); child.poll.return_value = None; popen.return_value = child
        with self.assertRaises(ValueError):
            with keep_awake():
                with keep_awake():
                    raise ValueError('task failed')
        self.assertEqual(popen.call_count, 1)
        argv = popen.call_args.args[0]
        self.assertEqual(argv[:3], ['/usr/bin/caffeinate', '-i', '-w'])
        child.terminate.assert_called_once()
        child.wait.assert_called_once_with(timeout=2)

    @patch.dict('os.environ', {'SKYCOM_KEEP_AWAKE': '0'})
    @patch('skycom.awake.subprocess.Popen')
    def test_opt_out(self, popen):
        with keep_awake(): pass
        popen.assert_not_called()

    @patch('skycom.awake.sys.platform', 'darwin')
    @patch.dict('os.environ', {}, clear=True)
    @patch('skycom.awake.subprocess.Popen', side_effect=OSError('unavailable'))
    def test_failure_warns_but_task_runs(self, popen):
        with self.assertWarns(RuntimeWarning):
            with keep_awake():
                ran = True
        self.assertTrue(ran)
