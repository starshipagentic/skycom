import unittest
from skycom.terminal_promotion import assess


class PromotionTests(unittest.TestCase):
    def pair(self):
        bad=dict(choose=False,execute=False,complete=False)
        good=dict(choose=True,execute=True,complete=True)
        return ([bad],[good],[good],[good])

    def test_single_lucky_result_cannot_promote(self):
        self.assertFalse(assess([self.pair()])['eligible'])

    def test_repeated_improvement_with_holdouts(self):
        self.assertTrue(assess([self.pair() for _ in range(3)])['eligible'])

    def test_late_regression_rejects(self):
        rounds=[self.pair() for _ in range(3)]
        rounds[-1][3][0]['complete']=False
        self.assertFalse(assess(rounds)['eligible'])

    def test_missing_holdout_rejects(self):
        b,c,_,_=self.pair()
        self.assertFalse(assess([(b,c,[],[]) for _ in range(3)])['eligible'])
