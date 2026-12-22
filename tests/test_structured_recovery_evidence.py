import json
import os
import tempfile
import unittest
from unittest.mock import patch
from skycom import structured,tasks


class RecoveryEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.env=patch.dict(os.environ,SKYCOM_STATE_DIR=self.temp.name);self.env.start()
        self.obs={'id':'page','text':'Saved title','actions':[{'ref':'r0','label':'Commit','tag':'button','type':'submit'}]}
        self.proposal={'op':'click','ref':'r0'}

    def tearDown(self):self.env.stop();self.temp.cleanup()

    def dispatch(self,journal,proposal=None):
        p=proposal or self.proposal
        return journal.append('dispatch',proposal=p,identity=structured.identity(p,self.obs))

    def test_no_resume_does_not_invent_recovery_evidence(self):
        with tasks.Journal() as journal:
            self.dispatch(journal)
            self.assertIsNone(structured.capture_execution_evidence(journal))

    def test_missing_receipt_remains_unsettled_not_failed_or_unsent(self):
        with tasks.Journal() as journal:
            self.dispatch(journal);journal.append('resume')
            evidence=structured.capture_execution_evidence(journal)['tool_result']
            self.assertEqual(evidence['recorded_dispatches'],1)
            self.assertEqual(evidence['recorded_dispatches_after_latest_resume'],0)
            group=evidence['dispatch_groups'][0]
            self.assertEqual(group['receipt_records'],0);self.assertEqual(group['unsettled_dispatches'],1)
            self.assertNotIn('server_writes',evidence)

    def test_repeated_dispatch_after_resume_remains_visible(self):
        with tasks.Journal() as journal:
            self.dispatch(journal);journal.append('resume');self.dispatch(journal)
            evidence=structured.capture_execution_evidence(journal)['tool_result']
            self.assertEqual(evidence['recorded_dispatches'],2)
            self.assertEqual(evidence['recorded_dispatches_after_latest_resume'],1)
            self.assertEqual(evidence['dispatch_groups'][0]['recorded_dispatches'],2)

    def test_runtime_evidence_can_be_cited_without_changing_current_page_alias(self):
        with tasks.Journal() as journal:
            journal.append('observation',observation=self.obs);self.dispatch(journal);journal.append('resume')
            runtime=structured.capture_execution_evidence(journal)
            base={'requirement':0,'state':'supported'}
            page=structured.findings({'progress':[dict(base,observation_id='current',evidence_field='text')]},journal,['Saved'])
            self.assertEqual(page[0]['observation_id'],'page')
            result=structured.findings({'progress':[dict(base,observation_id=runtime['id'],evidence_field='tool_result')]},journal,['Resumed'])
            self.assertEqual(json.loads(result[0]['evidence'])['resume_count'],1)

    def test_entered_value_is_not_copied_into_runtime_summary(self):
        with tasks.Journal() as journal:
            self.dispatch(journal,{'op':'fill','ref':'r0','value':'private-test-value'})
            journal.append('resume')
            self.assertNotIn('private-test-value',json.dumps(structured.capture_execution_evidence(journal)))

    def test_assessor_receives_one_latest_runtime_snapshot_and_separate_saved_page(self):
        cfg={'compute_model':'fixture','compute_provider':'openai-local'}
        with tasks.Journal() as journal:
            journal.append('start',task='Save and resume',cfg=cfg)
            journal.append('observation',observation=self.obs);self.dispatch(journal);journal.append('resume')
            structured.capture_execution_evidence(journal)
            def model(cfg,messages):
                state=json.loads(messages[-1]['content'])
                summaries=[o for o in state['observations'] if o.get('source')=='skycom-runtime-execution']
                self.assertEqual(len(summaries),1)
                self.assertEqual(state['observations'][-1]['text'],'Saved title')
                self.assertIn('not server writes',messages[0]['content'])
                return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':summaries[0]['id'],'evidence_field':'tool_result'},
                    {'requirement':1,'state':'unresolved','observation_id':'current','evidence_field':'text'}]})
            with patch('skycom.cli.model_route',return_value='local'):
                structured.assess(journal,cfg,model,['Resumed'])


    def test_ordinary_history_preserves_attempt_without_inventing_resume_or_effect(self):
        with tasks.Journal() as journal:
            journal.append('start',task='Open settings and save',cfg={})
            self.dispatch(journal)
            journal.append('observation',observation=dict(self.obs,text='Settings could not be opened'))
            def model(cfg,messages):
                state=json.loads(messages[-1]['content'])
                runtime=next(o for o in state['observations'] if o.get('source')=='skycom-runtime-execution')
                data=runtime['tool_result']
                self.assertEqual(data['resume_count'],0)
                self.assertIsNone(data['latest_resume_sequence'])
                self.assertEqual(data['recorded_dispatches_after_latest_resume'],0)
                self.assertEqual(data['dispatch_groups'][0]['receipt_records'],0)
                self.assertEqual(data['dispatch_groups'][0]['unsettled_dispatches'],1)
                self.assertIn('not server-write counts',data['limits'])
                self.assertEqual(state['observations'][-1]['text'],'Settings could not be opened')
                return json.dumps({'progress':[{'requirement':0,'state':'unresolved','observation_id':'current','evidence_field':'text'}]})
            with patch('skycom.cli.model_route',return_value='local'):
                structured.assess(journal,{'compute_model':'fixture'},model,['Open settings and save'])
            self.assertEqual(structured.progress(journal,['Open settings and save'])[0]['state'],'unresolved')


if __name__=='__main__':unittest.main()
