import unittest
from unittest.mock import patch
from skycom.profile_binding import correction

class BindingTests(unittest.TestCase):
    def test_returns_observed_choices_without_choosing(self):
        with patch('skycom.native_app.ui_pid',return_value=1),patch('skycom.native_chrome_profile.labels',return_value=['Travis (Person 2)']):
            argv=['skycom','procedure','run','chrome-outlook-calendar-v1','--profile-label','Travis Person 2 syra','--durable']
            self.assertIn('Travis (Person 2)',correction(argv))
            argv[5]='Travis (Person 2)';self.assertIsNone(correction(argv))
