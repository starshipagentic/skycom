import unittest
from bench.login_cli_journey import rejection_verified


class RejectedLoginOracle(unittest.TestCase):
    def test_requires_one_rejected_preserved_submission_and_no_authenticated_session(self):
        rejection={'event':'submit','accepted':False,'fields_preserved':True}
        self.assertTrue(rejection_verified([rejection]))
        for events in ([],[rejection,rejection],
                       [dict(rejection,accepted=True)],
                       [dict(rejection,fields_preserved=False)],
                       [rejection,{'event':'account_read','authenticated':True}]):
            with self.subTest(events=events):self.assertFalse(rejection_verified(events))
