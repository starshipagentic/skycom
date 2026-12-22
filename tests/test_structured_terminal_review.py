import json
import unittest
from skycom import structured,tasks
import test_structured as support
from test_structured import Bridge,CFG,chat


class TerminalReviewTests(unittest.TestCase):
    setUp=support.StructuredTests.setUp
    tearDown=support.StructuredTests.tearDown
    task_id=support.StructuredTests.task_id
    def test_confirmed_save_finishes_before_controller_can_navigate_away(self):
        class Form(Bridge):
            def observe(self):
                obs=super().observe()
                if self.saved:obs['actions']=[]
                return obs
        def model(cfg,messages):
            if len(messages)>1:
                state=json.loads(messages[-1]['content'])
                if 'observation' in state and not state['observation']['actions']:
                    self.fail('controller must not receive another action turn before completion review')
            return chat(cfg,messages)
        form=Form()
        self.assertEqual(structured.start('Save details',CFG,bridge=form,chat=model),0)
        self.assertEqual(form.writes,1)
        self.assertEqual(sum(e['kind']=='control_free_assessment' for e in tasks.read(self.task_id())),1)

    def test_control_free_error_is_not_success_and_is_reviewed_once(self):
        class Form(Bridge):
            def observe(self):
                obs=super().observe()
                if self.saved:obs.update(actions=[],text='Save rejected: read-only account')
                return obs
        reviews=[]
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'observations' in state:
                reviews.append(state)
                return json.dumps({'progress':[{'requirement':0,'state':'unresolved','observation_id':'current','evidence_field':'text'}]})
            if not state['observation']['actions']:return json.dumps({'op':'blocked','reason':'Read-only account'})
            return chat(cfg,messages)
        form=Form()
        self.assertEqual(structured.start('Save details',CFG,max_steps=8,bridge=form,chat=model),1)
        self.assertEqual(len(reviews),1)
        self.assertEqual(form.writes,1)  # Fixture counter is attempts, not successful server writes.

    def test_completed_save_still_requires_every_requested_outcome(self):
        class Form(Bridge):
            def observe(self):
                obs=super().observe()
                if self.saved:obs['actions']=[]
                return obs
        def model(cfg,messages):
            if len(messages)==1:return json.dumps({'requirements':['Save details','Notify recipient']})
            state=json.loads(messages[-1]['content'])
            if 'observations' in state:
                return json.dumps({'progress':[{'requirement':i,'state':'supported' if i==0 else 'unresolved','observation_id':'current','evidence_field':'text'} for i in range(3)]})
            if not state['observation']['actions']:return json.dumps({'op':'blocked','reason':'No recipient notification evidence'})
            return json.dumps({'op':'click','ref':'r0'})
        self.assertEqual(structured.start('Save details and notify recipient',CFG,max_steps=8,bridge=Form(),chat=model),1)
