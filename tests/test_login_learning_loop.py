import unittest
from bench.login_learning_loop import compare


class LearningComparisonTests(unittest.TestCase):
    def rows(self,variant,old,new):
        return [{'variant':variant,'arm':arm,'metrics':{'clean':passed}} for arm,values in [('incumbent',old),('candidate',new)] for passed in values]

    def test_partial_gain_can_be_retained_without_perfect_score(self):
        result=compare(self.rows('redirect',[False,False],[True,False]))
        self.assertTrue(result['retain_for_development'])
        self.assertFalse(result['promoted'])

    def test_moving_failure_to_another_task_is_not_retained(self):
        rows=self.rows('redirect',[False,False],[True,True])+self.rows('replace',[True,False],[False,False])
        self.assertFalse(compare(rows)['retain_for_development'])

    def test_missing_arm_or_tie_is_not_improvement(self):
        self.assertFalse(compare(self.rows('redirect',[],[True]))['retain_for_development'])
        self.assertFalse(compare(self.rows('redirect',[True],[True]))['retain_for_development'])
