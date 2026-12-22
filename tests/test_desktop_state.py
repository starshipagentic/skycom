import unittest
from skycom.desktop_state import classify


class DesktopStateTests(unittest.TestCase):
    def test_missing_flag_does_not_mean_unlocked(self):
        result = classify('cmux', True, None)
        self.assertEqual(result['lock_signal'], 'unknown')
        self.assertTrue(result['foreground_task_ready'])

    def test_loginwindow_is_not_itself_lock_proof(self):
        result = classify('loginwindow', True, None)
        self.assertEqual(result['lock_signal'], 'unknown')
        self.assertFalse(result['foreground_task_ready'])

    def test_positive_lock_signal_overrides_normal_frontmost(self):
        result = classify('Calculator', True, True)
        self.assertEqual(result['lock_signal'], 'reported_locked')
        self.assertFalse(result['foreground_task_ready'])

    def test_missing_session_is_not_lock_proof(self):
        result = classify(None, False, None)
        self.assertEqual(result['lock_signal'], 'unknown')
        self.assertFalse(result['foreground_task_ready'])
