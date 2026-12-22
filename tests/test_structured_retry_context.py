import copy
import json
import os
import tempfile
import unittest
from unittest.mock import patch
from skycom import structured,tasks


class RetryContextTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,SKYCOM_STATE_DIR=self.temp.name);self.env.start()
        self.cfg={'compute_model':'fixture','compute_provider':'openai-local'}
        self.previous={'id':'previous','text':'Slug already used.','actions':[
            {'ref':'r0','label':'Slug','tag':'input','type':'text','lastFill':'taken-probe','matchesLastFill':True}]}
        self.current=copy.deepcopy(self.previous);self.current['id']='now'
        self.current['actions'][0]['lastFill']='replacement-probe'
        self.ack=[{'readback_id':'previous','dispatched':True,'target_description':'Commit'}]

    def tearDown(self):self.env.stop();self.temp.cleanup()

    def review(self,callback,current=None):
        with tasks.Journal() as journal:
            journal.append('observation',observation=self.previous)
            observation=current or self.current
            journal.append('observation',observation=observation)
            with patch('skycom.cli.model_route',return_value='local'):
                return structured.review_click_retry(journal,self.cfg,callback,'Save replacement after rejection',
                    'Commit',observation,self.ack,{'test':'key'},'named')

    def test_changed_input_and_prior_rejected_input_both_reach_review(self):
        def model(cfg,messages):
            state=json.loads(messages[-1]['content'])
            self.assertEqual(state['previous_readbacks'][0]['actions'][0]['lastFill'],'taken-probe')
            self.assertEqual(state['current_observation']['actions'][0]['lastFill'],'replacement-probe')
            self.assertTrue(state['current_observation']['actions'][0]['matchesLastFill'])
            self.assertIn('action:r0',state['current_observation']['evidence_fields'])
            return json.dumps({'repeat':True,'reason':'Corrected input after known rejection','evidence_field':'action:r0'})
        result=self.review(model)
        self.assertEqual(json.loads(result['evidence']),self.current['actions'][0])
        self.assertTrue(result['repeat'])

    def test_stale_control_quote_cannot_support_current_retry(self):
        evidence=json.dumps(self.previous['actions'][0])
        with self.assertRaisesRegex(ValueError,'exact current-page or control'):
            self.review(lambda *a:json.dumps({'repeat':True,'reason':'stale input','evidence':evidence}))

    def test_unknown_or_combined_evidence_fields_rejected(self):
        for answer in ({'repeat':True,'reason':'bad ref','evidence_field':'action:invented'},
                       {'repeat':True,'reason':'two sources','evidence_field':'text','evidence':'Slug already used.'}):
            with self.subTest(answer=answer),self.assertRaises(ValueError):
                self.review(lambda *a:json.dumps(answer))

    def test_persistent_error_can_still_be_denied_with_page_evidence(self):
        obs=dict(self.current,text='Read-only account')
        result=self.review(lambda *a:json.dumps({'repeat':False,'reason':'Permission unchanged','evidence_field':'text'}),obs)
        self.assertFalse(result['repeat']);self.assertEqual(result['evidence'],'Read-only account')

    def test_raw_exact_control_evidence_remains_supported(self):
        result=self.review(lambda *a:json.dumps({'repeat':True,'reason':'Corrected input',
                                               'evidence':json.dumps(self.current['actions'][0])}))
        self.assertTrue(result['repeat'])


if __name__=='__main__':unittest.main()
