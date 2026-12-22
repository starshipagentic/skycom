import contextlib
import json
import io
import os
import tempfile
import unittest
from unittest.mock import patch
from test_structured import CFG, SPEC, Bridge, chat
from skycom import routing, structured, tasks

ALT=dict(CFG,compute_model='alternate',chrome_tab=999,secret_path='/wrong')

class CloudPromptTests(unittest.TestCase):
    """Ollama's cloud proxy answers an empty string to a prompt with no user turn."""

    def send(self, model, messages):
        from skycom import cli
        sent = {}
        def fake(url, timeout, strict=False, data=None):
            sent.update(json.loads(data)); return {'message': {'content': 'DONE: ready'}}
        cfg = dict(CFG, compute_model=model, compute_provider='ollama', compute_endpoint='http://127.0.0.1:11434',
                   judge='local', use_local='on')
        with patch.object(cli, 'http_json', fake):
            self.assertEqual(cli._chat_once(cfg, messages), 'DONE: ready')
        return sent

    def test_cloud_model_gets_a_user_turn_when_the_prompt_has_none(self):
        sent = self.send('deepseek-v4.1-flash:cloud', [{'role': 'system', 'content': 'x'}])
        self.assertEqual([m['role'] for m in sent['messages']], ['system', 'user'])

    def test_local_model_prompt_is_left_alone(self):
        sent = self.send('fixture', [{'role': 'system', 'content': 'x'}])
        self.assertEqual([m['role'] for m in sent['messages']], ['system'])


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'SKYCOM_STATE_DIR':self.temp.name});self.env.start()
        self.output=contextlib.redirect_stdout(io.StringIO());self.output.__enter__()
        self.cfg=dict(CFG,controller_fallback=ALT)
    def tearDown(self):
        self.output.__exit__(None,None,None);self.env.stop();self.temp.cleanup()
    def ident(self):return next(tasks.root().iterdir()).name
    def invalid_primary(self,cfg,messages):
        if cfg['compute_model']=='fixture' and len(messages)>1:return 'not an action'
        return chat(cfg,messages)

    def test_one_handoff_preserves_authority_and_finishes(self):
        seen=[]
        def model(cfg,messages):
            seen.append(cfg.copy());return self.invalid_primary(cfg,messages)
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',self.cfg,6,SPEC,bridge,model),0)
        events=tasks.read(self.ident())
        self.assertEqual(sum(e['kind']=='model_handoff' for e in events),1)
        self.assertEqual(bridge.writes,1)
        self.assertTrue(all(c['chrome_tab']==42 for c in seen))
        self.assertTrue(all(c.get('secret_path')!='/wrong' for c in seen))
        self.assertTrue(all(c.get('judge')!='cloud' for c in seen))

    def test_missing_primary_can_handoff_during_checklist(self):
        def model(cfg,messages):
            if cfg['compute_model']=='fixture':raise RuntimeError('offline')
            return chat(cfg,messages)
        self.assertEqual(structured.start('Save details',self.cfg,4,SPEC,Bridge(),model),0)
        self.assertEqual(sum(e['kind']=='model_handoff' for e in tasks.read(self.ident())),1)

    def test_resume_keeps_selected_alternate_and_does_not_escalate_again(self):
        def broken(cfg,messages):
            if cfg['compute_model']=='alternate':raise RuntimeError('alternate offline')
            return self.invalid_primary(cfg,messages)
        bridge=Bridge()
        self.assertEqual(structured.start('Save details',self.cfg,6,SPEC,bridge,broken),1)
        selected=[]
        def resumed(cfg,messages):selected.append(cfg['compute_model']);return chat(cfg,messages)
        self.assertEqual(structured.resume(self.ident(),6,bridge,resumed),0)
        self.assertEqual(set(selected),{'alternate'})
        self.assertEqual(sum(e['kind']=='model_handoff_attempt' for e in tasks.read(self.ident())),1)

    def test_handoff_never_repeats_uncertain_submission(self):
        bridge=Bridge();bridge.crash='before'
        with self.assertRaises(SystemExit):structured.start('Save details',self.cfg,4,SPEC,bridge,chat)
        bridge.crash=None
        self.assertEqual(structured.resume(self.ident(),7,bridge,self.invalid_primary),1)
        self.assertEqual(bridge.writes,0)
        self.assertTrue(structured.pending(type('J',(),{'events':tasks.read(self.ident())})()))

    def test_cloud_external_and_unconfigured_candidates_are_rejected(self):
        for cfg in [dict(ALT,judge='cloud'),dict(ALT,use_local='off'),dict(ALT,compute_endpoint='https://api.example.org'),dict(ALT,compute_provider='none')]:
            with self.assertRaises(ValueError):routing.candidate(cfg)
        selected=routing.candidate(ALT)
        self.assertNotIn('chrome_tab',selected)
        self.assertNotIn('secret_path',selected)

    def test_assessor_is_independent_of_controller_handoff(self):
        seen=[]
        cfg=dict(self.cfg,completion_assessor=dict(ALT,compute_model='reviewer'))
        def model(config,messages):
            seen.append(config.copy())
            return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}]})
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'page','text':'Saved','actions':[]})
            switched=routing.handoff(journal,cfg,'test failure')
            structured.assess(journal,switched,model,['Save details'])
            self.assertEqual(seen[0]['compute_model'],'reviewer')
            self.assertEqual(seen[0]['chrome_tab'],42)
            self.assertEqual(next(e for e in reversed(journal.events) if e['kind']=='assessment')['model'],'reviewer')
            self.assertEqual(switched['compute_model'],'alternate')

    def test_alternate_omissions_do_not_inherit_primary_inference_limits(self):
        cfg=dict(self.cfg,model_timeout='3',context_tokens='256',response_tokens='1024')
        with tasks.Journal() as journal:
            switched=routing.handoff(journal,cfg,'primary offline')
            self.assertEqual(switched['model_timeout'],90)
            self.assertEqual(switched['context_tokens'],8192)
            self.assertEqual(switched['response_tokens'],512)
            restored=routing.restored_config(journal,cfg)
            self.assertEqual(restored['model_timeout'],90)
            self.assertEqual(restored['context_tokens'],8192)
            self.assertEqual(restored['response_tokens'],512)
        explicit=routing.candidate(dict(ALT,model_timeout='120',context_tokens='32768',response_tokens='2048'))
        self.assertEqual(explicit['model_timeout'],'120')
        self.assertEqual(explicit['context_tokens'],'32768')
        self.assertEqual(explicit['response_tokens'],'2048')

    def test_assessor_omissions_do_not_inherit_controller_inference_limits(self):
        seen=[]
        cfg=dict(self.cfg,model_timeout='3',context_tokens='256',completion_assessor=ALT)
        def model(config,messages):
            seen.append(config)
            return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}]})
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'page','text':'Saved','actions':[]})
            structured.assess(journal,cfg,model,['Save'])
        self.assertEqual(seen[0]['model_timeout'],90)
        self.assertEqual(seen[0]['context_tokens'],8192)

    def test_unavailable_assessor_stops_and_resume_retains_role(self):
        bridge=Bridge();models=[]
        cfg=dict(self.cfg,completion_assessor=dict(ALT,compute_model='reviewer'))
        def model(config,messages):
            if config['compute_model']=='reviewer':
                models.append(config['compute_model'])
                raise RuntimeError('reviewer offline')
            return chat(config,messages)
        self.assertEqual(structured.start('Save details',cfg,4,None,bridge,model),1)
        self.assertEqual(structured.resume(self.ident(),4,bridge,model),1)
        self.assertEqual(models,['reviewer','reviewer'])
        self.assertEqual(bridge.writes,1)
        self.assertFalse(any(e['kind']=='model_handoff' for e in tasks.read(self.ident())))

    def test_assessor_action_response_cannot_execute(self):
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'page','text':'Not saved','actions':[]})
            with self.assertRaisesRegex(ValueError,'only a progress list'):
                structured.assess(journal,dict(self.cfg,completion_assessor=ALT),
                                  lambda *args:'{"op":"click","ref":"r0"}',['Save details'])
            self.assertFalse(any(e['kind'] in ('dispatch','finding') for e in journal.events))

    def test_assessor_cannot_omit_or_duplicate_requirements(self):
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'page','text':'Saved','actions':[]})
            finding={'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}
            for entries in [[],[finding],[finding,finding]]:
                with self.assertRaisesRegex(ValueError,'every requirement exactly once'):
                    structured.assess(journal,self.cfg,lambda *args:json.dumps({'progress':entries}),['Save','Confirm'])
            self.assertFalse(any(e['kind']=='finding' for e in journal.events))

    def test_assessor_aliases_are_exact_and_restore_original_identity(self):
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'long-original-identity','text':'Saved','actions':[]})
            def model(cfg,messages):
                state=json.loads(messages[-1]['content'])
                self.assertEqual(state['observations'][0]['id'],'e0')
                return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'e0','evidence':'Saved'}]})
            structured.assess(journal,self.cfg,model,['Save'])
            self.assertEqual(next(e for e in reversed(journal.events) if e['kind']=='finding')['finding']['observation_id'],'long-original-identity')
            bad=lambda *args:json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'e99','evidence':'Saved'}]})
            with self.assertRaisesRegex(ValueError,'retained observation'):
                structured.assess(journal,self.cfg,bad,['Save'])

    def test_uncertain_visual_click_cannot_be_retried_by_paraphrase_or_named_action(self):
        class VisualBridge(Bridge):
            grounding={'model':'visual-fixture','x':10,'y':10}
            def prepare(self,proposal):pass
            def execute(self,proposal):raise SystemExit('interrupted after dispatch intent')
        cfg=dict(CFG,browser_tab=1,visual_endpoint='http://localhost:1')
        def model(config,messages):
            if len(messages)==1:return chat(config,messages)
            return '{"op":"visual_click","value":"search icon"}'
        bridge=VisualBridge()
        with self.assertRaises(SystemExit):structured.start('Open search',cfg,3,None,bridge,model)
        for reply in ['{"op":"visual_click","value":"magnifying glass"}','{"op":"click","ref":"r0"}']:
            self.assertEqual(structured.resume(self.ident(),1,bridge,lambda *args:reply),1)
        events=tasks.read(self.ident())
        self.assertEqual(sum(e['kind']=='dispatch' for e in events),1)
        self.assertEqual(sum(e['kind']=='refused' for e in events),2)

    def test_visual_success_is_reviewed_before_controller_can_click_again(self):
        class VisualBridge(Bridge):
            grounding={'model':'visual-fixture','x':10,'y':10}
            def prepare(self,proposal):pass
            def execute(self,proposal):
                self.saved=True;self.writes+=1;return {'dispatched':True}
        cfg=dict(CFG,browser_tab=1,visual_endpoint='http://localhost:1')
        def model(config,messages):
            if len(messages)==1:return chat(config,messages)
            if messages[0]['content'].startswith('Compare every'):
                return '{"progress":[{"requirement":0,"state":"supported","observation_id":"current","evidence":"Saved"}]}'
            return '{"op":"visual_click","value":"search icon"}'
        bridge=VisualBridge()
        self.assertEqual(structured.start('Save details',cfg,5,None,bridge,model),0)
        self.assertEqual(bridge.writes,1)

    def test_repeated_visual_absence_stops_without_dispatch(self):
        from skycom.visual import TargetNotFound
        class MissingBridge(Bridge):
            attempts=0
            def prepare(self,proposal):
                self.attempts+=1;raise TargetNotFound('target absent')
        cfg=dict(CFG,browser_tab=1,visual_endpoint='http://localhost:1')
        def model(config,messages):
            if len(messages)==1:return chat(config,messages)
            return '{"op":"visual_click","value":"absent trash icon"}'
        bridge=MissingBridge()
        self.assertEqual(structured.start('Open trash',cfg,12,None,bridge,model),1)
        self.assertEqual(bridge.attempts,2)
        self.assertFalse(any(e['kind']=='dispatch' for e in tasks.read(self.ident())))

    def test_known_visual_non_dispatch_is_settled_before_readback_interruption(self):
        class StaleBridge(Bridge):
            grounding={'model':'visual-fixture'}
            attempted=False
            def prepare(self,proposal):pass
            def execute(self,proposal):
                self.attempted=True
                return {'dispatched':False,'effect':'none','reason':'page changed'}
            def observe(self):
                if self.attempted:raise SystemExit('interrupted before new observation')
                return super().observe()
        cfg=dict(CFG,browser_tab=1,visual_endpoint='http://localhost:1')
        def model(config,messages):
            if len(messages)==1:return chat(config,messages)
            return '{"op":"visual_click","value":"search icon"}'
        with self.assertRaises(SystemExit):structured.start('Open search',cfg,3,None,StaleBridge(),model)
        journal=type('J',(),{'events':tasks.read(self.ident())})()
        self.assertFalse(structured.pending(journal))
        settled=next(e for e in journal.events if e['kind']=='settled')
        self.assertEqual(settled['method'],'confirmed-not-dispatched')

    def test_handoff_and_resume_keep_alternate_thinking_not_primary(self):
        for setting in ('off', False, 'on', True, None):
            with self.subTest(setting=setting), tasks.Journal() as journal:
                alternate=dict(ALT)
                if setting is not None:alternate['enable_thinking']=setting
                cfg=dict(self.cfg,enable_thinking='on',controller_fallback=alternate)
                switched=routing.handoff(journal,cfg,'fixture')
                self.assertEqual(switched['enable_thinking'],setting)
                cfg['controller_fallback']=dict(ALT,enable_thinking='on')
                restored=routing.restored_config(journal,cfg)
                self.assertEqual(restored['enable_thinking'],setting)

    def test_assessor_owns_thinking_override_or_runtime_default(self):
        for setting in ('off',None):
            seen=[];alternate=dict(ALT)
            if setting is not None:alternate['enable_thinking']=setting
            cfg=dict(self.cfg,enable_thinking='on',completion_assessor=alternate)
            def model(config,messages):
                seen.append(config)
                return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}]})
            with tasks.Journal() as journal:
                journal.append('observation',observation={'id':'page','text':'Saved','actions':[]})
                structured.assess(journal,cfg,model,['Save'])
            self.assertEqual(seen[0]['enable_thinking'],setting)

    def test_invalid_thinking_override_does_not_silently_change_mode(self):
        for setting in (1,0,'false','yes',[],{}):
            with self.subTest(setting=setting),self.assertRaises(ValueError):
                routing.candidate(dict(ALT,enable_thinking=setting))

    def test_resumed_alternate_thinking_reaches_http_payload(self):
        from skycom import cli
        for setting in ('off',None):
            alternate=dict(ALT)
            if setting is not None:alternate['enable_thinking']=setting
            cfg=dict(self.cfg,enable_thinking='on',controller_fallback=alternate)
            with tasks.Journal() as journal:
                routing.handoff(journal,cfg,'fixture')
                restored=routing.restored_config(journal,cfg)
                with patch.object(cli,'http_json',return_value={'choices':[{'message':{'content':'DONE: tested'}}]}) as request:
                    cli._chat_once(restored,[])
                payload=json.loads(request.call_args.kwargs['data'])
                self.assertEqual(payload['model'],'alternate')
                if setting is None:self.assertNotIn('chat_template_kwargs',payload)
                else:self.assertIs(payload['chat_template_kwargs']['enable_thinking'],False)
