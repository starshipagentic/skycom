import unittest
from unittest.mock import patch
from skycom.native_appearance import set_dark,read_dark

class AppearanceTests(unittest.TestCase):
    def test_already_correct_does_not_write(self):
        with patch('skycom.native_appearance.script',return_value='true') as call:
            result=set_dark(True)
            self.assertTrue(result['verified'])
            self.assertFalse(result['changed'])
            self.assertTrue(all('set dark mode' not in x.args[0] for x in call.call_args_list))

    def test_write_is_verified_separately(self):
        with patch('skycom.native_appearance.script',side_effect=['false','','true']) as call:
            self.assertTrue(set_dark(True)['verified'])
            self.assertIn('set dark mode to true',call.call_args_list[1].args[0])
            self.assertIn('get dark mode',call.call_args_list[2].args[0])

    def test_invalid_target_and_read_fail(self):
        with self.assertRaises(ValueError):set_dark('true')
        with patch('skycom.native_appearance.script',return_value='unknown'):
            with self.assertRaises(RuntimeError):read_dark()
