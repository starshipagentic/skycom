import unittest
from skycom.bench_baseline import check


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.baseline={'version':'v1','model':'proven','mode':'jev-tree','weights_sha256':'abc','cases':['known'],'repeats':3}
        self.rows=[{'model':'proven','mode':'jev-tree','case':'known','status':'passed','verified':True,'restored':True,
                    'runtime':{'model_sha256':'abc'},'trial':i+1} for i in range(3)]

    def test_unproven_challenger_failures_do_not_fail_regression(self):
        rows=self.rows+[{'model':'challenger','case':'known','status':'failed'}]
        result=check(self.baseline,{'version':'v1'},rows)
        self.assertEqual(result['status'],'passed');self.assertEqual(result['ignored_challenger_attempts'],1)

    def test_established_capability_failure_is_a_regression(self):
        self.rows[1].update(status='failed',verified=False)
        self.assertEqual(check(self.baseline,{'version':'v1'},self.rows)['status'],'failed')

    def test_missing_repetitions_or_different_weights_are_not_passing(self):
        self.assertEqual(check(self.baseline,{'version':'v1'},self.rows[:1])['status'],'blocked')
        self.rows[0]['runtime']={'model_sha256':'different'}
        self.assertEqual(check(self.baseline,{'version':'v1'},self.rows)['status'],'blocked')

    def test_previously_unproven_case_is_not_a_regression(self):
        rows=self.rows+[{'model':'proven','case':'new-challenge','status':'failed'}]
        self.assertEqual(check(self.baseline,{'version':'v1'},rows)['status'],'passed')

    def test_unrelated_catalog_expansion_does_not_redefine_proven_contract(self):
        self.baseline.update(catalog_sha256='old',case_contracts={'known':['selection',True,'exact check']})
        manifest={'version':'v1','catalog_hash':'new','catalog':{'known':['selection',True,'exact check'],'future':['vision',False,'new']}}
        self.assertEqual(check(self.baseline,manifest,self.rows)['status'],'passed')
        manifest['catalog']['known'][2]='weaker check'
        self.assertEqual(check(self.baseline,manifest,self.rows)['status'],'blocked')

    def test_model_blocked_is_failure_but_infrastructure_block_is_unscored(self):
        self.rows[0].update(status='blocked',verified=False)
        self.assertEqual(check(self.baseline,{'version':'v1'},self.rows)['status'],'blocked')
        self.rows[0]['events']=[{'kind':'decision','choice':'BLOCKED'}]
        self.assertEqual(check(self.baseline,{'version':'v1'},self.rows)['status'],'failed')


if __name__=='__main__':unittest.main()
