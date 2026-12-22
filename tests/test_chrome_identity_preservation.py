import unittest
from skycom.native_chrome import identities_preserved


class ChromeIdentityPreservationTests(unittest.TestCase):
    def test_same_count_replacement_is_not_preservation(self):
        self.assertFalse(identities_preserved({1:{10,11}},{1:{10,12}}))

    def test_missing_window_or_moved_tab_is_not_preservation(self):
        self.assertFalse(identities_preserved({1:{10}},{2:{10}}))

    def test_new_profile_window_can_be_added(self):
        self.assertTrue(identities_preserved({1:{10,11}},{1:{11,10},2:{12}}))
