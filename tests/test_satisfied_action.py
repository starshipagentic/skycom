import unittest
from skycom.satisfied_action import satisfied

class SatisfiedActionTests(unittest.TestCase):
    def test_only_current_matching_value_qualifies(self):
        p={'op':'fill','ref':'r1','value':'new'}
        a={'ref':'r1','lastFill':'new','matchesLastFill':True}
        self.assertTrue(satisfied(p,{'actions':[a]}))
        for change in ({'matchesLastFill':False},{'lastFill':'old'},{'ref':'r2'}):
            self.assertFalse(satisfied(p,{'actions':[dict(a,**change)]}))
        self.assertFalse(satisfied(dict(p,op='click'),{'actions':[a]}))
        self.assertFalse(satisfied(p,{'actions':[a,a]}))
