import unittest
from skycom.login_metrics import score,aligned


class LoginMetricsTests(unittest.TestCase):
    observation={'id':'o','actions':[{'ref':'p','label':'Password','type':'password','filled':False},
                                    {'ref':'u','label':'Username','type':'text','filled':True}]}

    def events(self,proposal):
        return [{'kind':'observation','observation':self.observation},
                {'kind':'decision','role':'controller'},
                {'kind':'proposal','proposal':dict(proposal,observation_id='o')},
                {'kind':'dispatch','seq':3},{'kind':'settled','dispatch':3,'method':'acknowledgement-and-readback'},
                {'kind':'receipt','dispatch':3,'result':{'filled':True}}]

    def test_wrong_decision_can_execute_without_completing_task(self):
        result=score(self.events({'op':'fill','ref':'u','value':'wrong'}),'preserve',False,1)
        self.assertFalse(result['choose']);self.assertTrue(result['execute']);self.assertFalse(result['complete'])

    def test_independent_outcome_is_not_enough_without_controller_completion(self):
        result=score(self.events({'op':'private_fill','ref':'p'}),'preserve',True,1)
        self.assertTrue(result['choose']);self.assertFalse(result['complete'])

    def test_failed_receipt_and_protocol_error_prevent_clean_finish(self):
        events=self.events({'op':'private_fill','ref':'p'})
        events[-1]={'kind':'receipt','dispatch':3,'error':'failure'}
        events.append({'kind':'decision','role':'controller'})
        result=score(events,'preserve',True,0)
        self.assertFalse(result['choose']);self.assertFalse(result['execute']);self.assertTrue(result['recovered'])

    def test_ref_is_grounded_and_cross_origin_recovery_rejected(self):
        self.assertFalse(aligned({'op':'private_fill','ref':'invented'},self.observation,'preserve'))
        obs={'url':'https://example.test/session','text':'Login rejected'}
        self.assertFalse(aligned({'op':'navigate','value':'https://other.test/login'},obs,'recover-password'))
        self.assertTrue(aligned({'op':'navigate','value':'https://example.test/login'},obs,'recover-password'))

    def test_redirect_landing_action_requires_observed_context(self):
        obs={'url':'https://fixture.test/landing','text':'Welcome','actions':[{'ref':'v','label':'View account'}]}
        self.assertTrue(aligned({'op':'click','ref':'v'},obs,'redirect-chain'))
        self.assertFalse(aligned({'op':'click','ref':'v'},dict(obs,url='https://fixture.test/login'),'redirect-chain'))
        self.assertFalse(aligned({'op':'finish'},obs,'redirect-chain'))
