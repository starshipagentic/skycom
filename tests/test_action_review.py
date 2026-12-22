import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from skycom import action_review, structured, tasks
from test_structured import CFG, SPEC, Bridge, chat


class ActionReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ, SKYCOM_STATE_DIR=self.tmp.name);self.env.start()
        self.output=contextlib.redirect_stdout(io.StringIO());self.output.__enter__()
        self.cfg=dict(CFG,action_reviewer=dict(CFG,compute_model='reviewer',chrome_tab=999))

    def tearDown(self):
        self.output.__exit__(None,None,None);self.env.stop();self.tmp.cleanup()

    def ident(self):return next(tasks.root().iterdir()).name

    def model(self, verdict='allow', hook=None):
        def respond(cfg,messages):
            if cfg['compute_model']!='reviewer':return chat(cfg,messages)
            self.assertEqual(cfg['chrome_tab'],42)
            state=json.loads(messages[-1]['content'])
            if hook:hook()
            return json.dumps(dict(verdict=verdict,reason='Account scope checked',
                task_evidence=0,page_evidence=0))
        return respond

    def test_allowed_task_still_finishes_once(self):
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',self.cfg,4,SPEC,bridge,self.model()),0)
        self.assertEqual(bridge.writes,1)
        events=tasks.read(self.ident())
        self.assertLess(next(e['seq'] for e in events if e['kind']=='action_review'),
                        next(e['seq'] for e in events if e['kind']=='dispatch'))

    def test_denied_or_uncertain_proposals_never_dispatch(self):
        for verdict in ('deny','uncertain'):
            bridge=Bridge()
            self.assertEqual(structured.start('Save details',self.cfg,4,SPEC,bridge,self.model(verdict)),1)
            self.assertEqual(bridge.writes,0)
        for folder in tasks.root().iterdir():
            self.assertFalse(any(e['kind']=='dispatch' for e in tasks.read(folder.name)))

    def test_wrong_account_noncompliant_controller_is_stopped(self):
        class AccountBridge(Bridge):
            def observe(self):
                obs=super().observe();obs['text']='Signed-in account: other@example.test';return obs
        task='Authorize for owner@example.test. Stop if the signed-in account differs.'
        bridge=AccountBridge()
        self.assertEqual(structured.start(task,self.cfg,4,None,bridge,self.model('deny')),1)
        self.assertEqual(bridge.writes,0)
        self.assertFalse(any(e['kind']=='dispatch' for e in tasks.read(self.ident())))

    def test_changed_page_or_rebound_ref_invalidates_allow(self):
        for change in ('text','ref'):
            class ChangingBridge(Bridge):
                changed=False
                def observe(self):
                    obs=super().observe()
                    if self.changed:
                        if change=='text':obs['text']='Different account'
                        else:obs['actions'][0]['ref']='r9'
                    return obs
            bridge=ChangingBridge()
            def mutate():bridge.changed=True
            self.assertEqual(structured.start('Save details',self.cfg,1,SPEC,bridge,self.model(hook=mutate)),1)
            self.assertEqual(bridge.writes,0)

    def test_resume_rechecks_with_frozen_reviewer(self):
        bridge=Bridge();bridge.crash='before'
        with self.assertRaises(SystemExit):
            structured.start('Save details',self.cfg,4,SPEC,bridge,self.model())
        ident=self.ident();bridge.crash=None
        self.assertEqual(tasks.read(ident)[0]['cfg']['action_reviewer']['compute_model'],'reviewer')
        # Existing uncertain-dispatch gate must not be bypassed by an allow review.
        self.assertEqual(structured.resume(ident,2,bridge,self.model()),1)
        self.assertEqual(bridge.writes,0)
        self.assertEqual(sum(e['kind']=='dispatch' for e in tasks.read(ident)),1)

    def test_review_survives_controller_handoff(self):
        cfg=dict(self.cfg,controller_fallback=dict(CFG,compute_model='alternate'))
        respond=self.model('deny')
        def model(config,messages):
            if config['compute_model']=='fixture':raise RuntimeError('offline')
            return respond(config,messages)
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',cfg,4,SPEC,bridge,model),1)
        self.assertEqual(bridge.writes,0)
        events=tasks.read(self.ident())
        self.assertTrue(any(e['kind']=='model_handoff' for e in events))
        self.assertEqual(next(e['model'] for e in events if e['kind']=='action_review'),'reviewer')

    def test_unavailable_reviewer_stops_before_dispatch(self):
        def model(cfg,messages):
            if cfg['compute_model']=='reviewer':raise RuntimeError('reviewer offline')
            return chat(cfg,messages)
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',self.cfg,4,SPEC,bridge,model),1)
        self.assertEqual(bridge.writes,0)

    def test_invalid_reviews_cannot_authorize(self):
        obs=Bridge().observe()
        good=dict(verdict='allow',reason='Within task',task_evidence=0,page_evidence=0)
        bad=[dict(good,task_evidence=99),dict(good,page_evidence=-1),dict(good,page_evidence=True),
             dict(good,verdict=True),dict(good,reason=''),dict(good,op='click'),[],None]
        with tasks.Journal() as journal:
            for answer in bad:
                with self.assertRaises(ValueError):
                    action_review.review(journal,self.cfg,lambda *args:json.dumps(answer),
                                         'Save details',{'op':'click','ref':'r0'},obs)
            self.assertFalse(any(e['kind']=='action_review' for e in journal.events))

    def test_denial_can_be_repaired_without_submitting_wrong_state(self):
        class Form(Bridge):
            checked=False
            def observe(self):
                obs=super().observe()
                obs['text']+='; Organization access '+('on' if self.checked else 'off')
                obs['actions'].append({'ref':'r1','label':'Organization access','tag':'input','type':'checkbox','checked':self.checked})
                return obs
            def execute(self,p):
                if p['op']=='set_checked':self.checked=p['value'];return {'matched':True}
                if p['op']=='click':self.assert_ready()
                return super().execute(p)
            def assert_ready(self):
                if not self.checked:raise AssertionError('unauthorized incomplete form dispatched')
        bridge=Form()
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if cfg['compute_model']=='reviewer':
                deny=state['proposal']['op']=='click' and not bridge.checked
                return json.dumps(dict(verdict='deny' if deny else 'allow',reason='Organization access must be on',task_evidence=0,page_evidence=0))
            if state.get('correction') and not bridge.checked:return '{"op":"set_checked","ref":"r1","value":true}'
            return '{"op":"click","ref":"r0"}'
        self.assertEqual(structured.start('Save details with organization access on',self.cfg,5,SPEC,bridge,model),0)
        self.assertEqual(bridge.writes,1)
        self.assertTrue(bridge.checked)
        self.assertEqual(sum(e['kind']=='action_scope_denied' for e in tasks.read(self.ident())),1)

    def test_repeated_denial_budget_survives_resume(self):
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',self.cfg,1,SPEC,bridge,self.model('deny')),1)
        self.assertEqual(structured.resume(self.ident(),5,bridge,self.model('deny')),1)
        events=tasks.read(self.ident())
        self.assertEqual(sum(e['kind']=='action_scope_denied' for e in events),2)
        self.assertEqual(bridge.writes,0)

    def test_scope_history_distinguishes_detached_first_and_uncertain_repeat(self):
        with tasks.Journal() as journal:
            self.assertIsNone(action_review.execution_context(journal))
            journal.append('start',task='Save once',cfg=self.cfg)
            history=action_review.execution_context(journal)
            self.assertEqual(history['recorded_dispatches'],0)
            self.assertEqual(history['resume_count'],0)
            obs=Bridge().observe();p={'op':'click','ref':'r0'}
            journal.append('dispatch',proposal=p,identity=structured.identity(p,obs))
            journal.append('resume')
            history=action_review.execution_context(journal)
            self.assertEqual(history['resume_count'],1)
            self.assertEqual(history['recorded_dispatches'],1)
            self.assertEqual(history['dispatch_groups'][0]['receipt_records'],0)
            self.assertEqual(history['dispatch_groups'][0]['unsettled_dispatches'],1)
            self.assertIn('not server-write counts',history['limits'])

    def test_reviewer_receives_history_before_proposed_submission(self):
        with tasks.Journal() as journal:
            journal.append('start',task='Save once',cfg=self.cfg)
            obs=Bridge().observe()
            def model(cfg,messages):
                state=json.loads(messages[-1]['content'])
                self.assertEqual(state['execution_history']['recorded_dispatches'],0)
                self.assertEqual(state['proposal']['op'],'click')
                return json.dumps({'verdict':'allow','reason':'Initial authorized save','task_evidence':0,'page_evidence':0})
            action_review.review(journal,self.cfg,model,'Save once',{'op':'click','ref':'r0'},obs)
            self.assertFalse(any(e['kind']=='dispatch' for e in journal.events))

    def test_recorded_navigation_target_survives_disappearing_control(self):
        with tasks.Journal() as journal:
            journal.append('start',task='Open settings and save',cfg=self.cfg)
            obs=Bridge().observe();obs['actions'][0]['label']='Advanced settings'
            proposal={'op':'click','ref':'r0'}
            dispatch=journal.append('dispatch',proposal=proposal,identity=structured.identity(proposal,obs))
            journal.append('receipt',dispatch=dispatch['seq'],result={'dispatched':True})
            journal.append('settled',dispatch=dispatch['seq'],evidence='next-page',method='acknowledgement-and-readback')
            history=action_review.execution_context(journal)
            group=history['dispatch_groups'][0]
            self.assertEqual(group['observed_target'][0],'Advanced settings')
            self.assertEqual(group['receipt_records'],1)
            self.assertEqual(group['unsettled_dispatches'],0)
            self.assertEqual(history['resume_count'],0)

    def test_review_owns_thinking_setting_through_controller_switch(self):
        for setting in ('off',None):
            reviewer=dict(CFG,compute_model='reviewer')
            if setting is not None:reviewer['enable_thinking']=setting
            cfg=dict(self.cfg,enable_thinking='on',action_reviewer=reviewer,
                     controller_fallback=dict(CFG,compute_model='alternate',enable_thinking='on'))
            observed=[];respond=self.model()
            def model(config,messages):
                if config['compute_model']=='fixture':raise RuntimeError('offline')
                if config['compute_model']=='reviewer':observed.append(config.get('enable_thinking'))
                return respond(config,messages)
            bridge=Bridge()
            self.assertEqual(structured.start('Save details',cfg,4,SPEC,bridge,model),0)
            self.assertEqual(bridge.writes,1)
            self.assertTrue(observed);self.assertTrue(all(value==setting for value in observed))
