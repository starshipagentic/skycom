import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from skycom import cli, outcomes, structured, tasks

CFG = dict(cli.DEFAULTS, compute_provider='openai-local', compute_model='fixture',
           compute_endpoint='http://127.0.0.1:1', chrome_tab=42, chrome_origin='https://fixture.test')
SPEC = {'checks': [{'kind': 'chrome', 'tab_id': 42, 'url': 'https://fixture.test', 'selector': '#saved', 'text': 'Saved'}]}


class Bridge:
    def __init__(self):
        self.saved = False
        self.writes = 0
        self.reads = 0
        self.crash = None

    def observe(self):
        self.reads += 1
        return {'id': str(self.reads), 'url': 'https://fixture.test', 'title': 'Fixture',
                'text': 'Saved' if self.saved else 'Not saved',
                'actions': [{'ref': 'r0', 'label': 'Save', 'tag': 'button', 'type': 'submit', 'role': ''}]}

    def execute(self, p):
        if self.crash == 'before':
            raise SystemExit('killed before dispatch')
        if p['op'] == 'click':
            self.saved = True
            self.writes += 1
        if self.crash == 'after':
            raise SystemExit('killed after effect')
        return {'dispatched': True}

    def verify(self, checks):
        return {'passed': self.saved, 'checks': checks}


def chat(cfg, messages):
    if len(messages) == 1:
        return json.dumps({'requirements': ['Save details']})
    state = json.loads(messages[-1]['content'])
    if 'observations' in state:
        obs = state['observations'][-1]
        return json.dumps({'progress': [{'requirement': 0, 'state': 'supported' if obs['text'] == 'Saved' else 'unresolved', 'observation_id': 'current', 'evidence': obs['text']}]})
    obs = state['observation']
    if obs['text'] == 'Saved':
        return json.dumps({'op': 'finish', 'observation_id': obs['id'], 'reason': 'Saved',
                          'progress': [{'requirement': 0, 'state': 'supported', 'observation_id': obs['id'], 'evidence': 'Saved'}]})
    return json.dumps({'op': 'click', 'observation_id': obs['id'], 'ref': 'r0'})


class StructuredTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'SKYCOM_STATE_DIR': self.tmp.name})
        self.env.start()
        self.output = contextlib.redirect_stdout(io.StringIO())
        self.output.__enter__()

    def tearDown(self):
        self.output.__exit__(None, None, None)
        self.env.stop()
        self.tmp.cleanup()

    def task_id(self):
        return next(tasks.root().iterdir()).name

    def test_completion_receives_original_scope_even_when_checklist_omits_it(self):
        task="Update Nora's record in the 2025 collection only"
        with tasks.Journal() as journal:
            journal.append('start',task=task,cfg=CFG)
            journal.append('observation',observation={'id':'saved','text':'Saved in 2024','actions':[]})
            def model(cfg,messages):
                state=json.loads(messages[-1]['content'])
                self.assertEqual(state['original_task'],task)
                self.assertEqual(state['requirements'],['Update record',task])
                self.assertIn('checklist omitted it',messages[0]['content'])
                return json.dumps({'progress':[{'requirement':i,'state':'contradicted','observation_id':'current','evidence':'Saved in 2024'} for i in range(2)]})
            structured.assess(journal,CFG,model,['Update record'])
            self.assertEqual(structured.progress(journal,['Update record'])[0]['state'],'contradicted')

    def test_original_request_requirement_is_stable_and_cannot_be_omitted(self):
        with tasks.Journal() as journal:
            journal.append('start',task='Save the 2025 record',cfg=CFG)
            journal.append('observation',observation={'id':'o','text':'Saved','actions':[]})
            required=structured.effective_requirements(journal,['Save record'])
            self.assertEqual(required,['Save record','Save the 2025 record'])
            self.assertEqual(structured.effective_requirements(journal,required),required)
            answer=json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}]})
            with self.assertRaisesRegex(ValueError,'every requirement exactly once'):
                structured.assess(journal,CFG,lambda *args:answer,['Save record'])
            self.assertTrue(all(f['state']=='unresolved' for f in structured.progress(journal,['Save record'])))

    def test_controller_schema_binds_control_types_values_and_available_lanes(self):
        obs={'id':'o','actions':[
            {'ref':'r0','tag':'input','type':'password'},
            {'ref':'r1','tag':'input','type':'checkbox'},
            {'ref':'r2','tag':'select','options':[{'value':'allowed'},{'value':'disabled','disabled':True}]},
            {'ref':'r3','tag':'input','type':'text'},
            {'ref':'r4','tag':'input','type':'radio'}]}
        choices=structured.action_schema(obs,{'browser_tab':1})['anyOf']
        def options(op):return [c for c in choices if c['properties']['op']['enum']==[op]]
        self.assertEqual([c['properties']['ref']['enum'] for c in options('fill')],[['r3']])
        self.assertEqual(options('select')[0]['properties']['value']['enum'],['allowed'])
        self.assertFalse(options('native_click'));self.assertFalse(options('save_token'));self.assertFalse(options('visual_click'))
        radio=next(c for c in options('set_checked') if c['properties']['ref']['enum']==['r4'])
        self.assertEqual(radio['properties']['value']['enum'],[True])
        self.assertTrue(all(c['type']=='object' and c['additionalProperties'] is False for c in choices))
        chrome=structured.action_schema(obs,dict(CFG,secret_path='/private/token'))['anyOf']
        self.assertTrue(any(c['properties']['op']['enum']==['save_token'] for c in chrome))
        visual=structured.action_schema(obs,{'browser_tab':1,'visual_endpoint':'http://127.0.0.1:1'})['anyOf']
        self.assertTrue(any(c['properties']['op']['enum']==['visual_click'] for c in visual))
        with self.assertRaises(ValueError):structured.parse('{"op":"click","ref":"r1"},{"op":"click","ref":"r1"}',obs)

    def test_stagnation_rechecks_delayed_success_before_rejecting_more_actions(self):
        class DelayedBridge(Bridge):
            proposals=0
            def execute(self,p):
                if p['op']=='click':self.writes+=1
                return {'dispatched':True}
            def observe(self):
                obs=super().observe()
                # Polling a page must not itself trigger this delayed result.
                # Reveal it only when the controller proposes a third action,
                # so the stagnation guard still has to prevent that extra write.
                if self.writes>=2 and self.proposals>=3:obs['text']='Saved'
                return obs
        bridge=DelayedBridge()
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'current_page_text' in state:
                return json.dumps({'repeat':True,'reason':'Transient retry allowed','evidence':state['current_page_text']})
            if 'observations' in state:return chat(cfg,messages)
            bridge.proposals+=1
            return json.dumps({'op':'click','ref':'r0'})
        self.assertEqual(structured.start('Save details',CFG,8,None,bridge,model),0)
        self.assertEqual(bridge.writes,2)
        self.assertTrue(any(e.get('method')=='fresh-state-after-stagnation' for e in tasks.read(self.task_id())))

    def test_profile_binding_is_persisted_and_failure_prevents_execution(self):
        cfg=dict(CFG,chrome_profile='Travis')
        with patch('skycom.chrome_scope.bind_profile',return_value={'chrome_profile':'Travis','chrome_window':'7'}):
            self.assertEqual(structured.start('Save details',cfg,4,SPEC,Bridge(),chat),0)
        saved=tasks.read(self.task_id())[0]['cfg']
        self.assertEqual(saved['chrome_profile'],'Travis')
        self.assertEqual(saved['chrome_window'],'7')
        bridge=Bridge()
        with patch('skycom.chrome_scope.bind_profile',side_effect=ValueError('profile mismatch')):
            with self.assertRaisesRegex(ValueError,'profile mismatch'):
                structured.start('Save details',cfg,4,SPEC,bridge,chat)
        self.assertEqual(bridge.writes,0)

    def test_named_retry_reviews_outcome_and_stops_after_saved_result(self):
        class RetryBridge(Bridge):
            def execute(self,p):
                if p['op']=='click':
                    self.writes+=1;self.saved=self.writes==2
                return {'dispatched':True}
            def observe(self):
                obs=super().observe()
                if self.writes==1:obs['text']='Temporary service failure; retry available'
                return obs
        bridge=RetryBridge()
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'current_page_text' in state:
                return json.dumps({'repeat':True,'reason':'Temporary failure resolved','evidence':state['current_page_text']})
            if 'observations' in state:return chat(cfg,messages)
            return json.dumps({'op':'click','ref':'r0'})
        self.assertEqual(structured.start('Save details',CFG,8,None,bridge,model),0)
        self.assertEqual(bridge.writes,2)
        self.assertTrue(any(e['kind']=='named_retry_review' for e in tasks.read(self.task_id())))

    def test_named_retry_decline_prevents_further_dispatch(self):
        class ReadOnlyBridge(Bridge):
            def execute(self,p):
                if p['op']=='click':self.writes+=1
                return {'dispatched':True}
            def observe(self):
                obs=super().observe()
                if self.writes:obs['text']='Read-only account'
                return obs
        bridge=ReadOnlyBridge();reviews=[]
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'current_page_text' in state:
                reviews.append(state)
                return json.dumps({'repeat':False,'reason':'Permission unchanged','evidence':'Read-only account'})
            if 'observations' in state:return chat(cfg,messages)
            return json.dumps({'op':'click','ref':'r0'})
        self.assertEqual(structured.start('Save details',CFG,6,None,bridge,model),1)
        self.assertEqual(bridge.writes,1)
        self.assertEqual(len(reviews),1)

    def test_evidence_fields_resolve_only_retained_values(self):
        observation={'id':'original','text':'Saved: Mira "Vale"\nWeekly',
                     'actions':[{'ref':'r7','label':'Email updates','checked':True}]}
        with tasks.Journal() as journal:
            journal.append('observation',observation=observation)
            base={'requirement':0,'state':'supported','observation_id':'current'}
            result=structured.findings({'progress':[dict(base,evidence_field='text')]},journal,['Save'])
            self.assertEqual(result[0]['evidence'],observation['text'])
            self.assertEqual(result[0]['observation_id'],'original')
            result=structured.findings({'progress':[dict(base,evidence_field='action:r7')]},journal,['Enable updates'])
            self.assertEqual(json.loads(result[0]['evidence']),observation['actions'][0])
            for field in ('action:r8','text.fake','invented','tool_result'):
                with self.assertRaises(ValueError):structured.findings({'progress':[dict(base,evidence_field=field)]},journal,['Save'])
            with self.assertRaises(ValueError):
                structured.findings({'progress':[dict(base,evidence_field='text',evidence='fabricated')]},journal,['Save'])

    def test_native_profile_is_selectable_retained_evidence(self):
        scope={'source':'native Chrome Profiles menu','profile':'Travis','tab':'42','window':'7'}
        obs={'id':'o1','text':'Saved label','actions':[],'browser_scope':scope}
        self.assertIn('browser_scope',structured.assessment_observations([obs])[0]['evidence_fields'])
        with tasks.Journal() as journal:
            journal.append('observation',observation=obs)
            proposal={'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence_field':'browser_scope'}]}
            result=structured.findings(proposal,journal,['Use Travis profile'])
            self.assertEqual(json.loads(result[0]['evidence']),scope)

    def test_evidence_selection_rejects_empty_missing_and_ambiguous_sources(self):
        base={'requirement':0,'state':'supported','observation_id':'current'}
        with tasks.Journal() as journal:
            with self.assertRaises(ValueError):
                structured.findings({'progress':[dict(base,evidence_field='text')]},journal,['Save'])
            journal.append('observation',observation={'id':'empty','text':'',
                'actions':[{'ref':'r0','label':'One'},{'ref':'r0','label':'Two'}]})
            for field in ('text','action:r0',None):
                with self.assertRaises(ValueError):
                    structured.findings({'progress':[dict(base,evidence_field=field)]},journal,['Save'])
            with self.assertRaises(ValueError):
                structured.findings({'progress':[dict(base,observation_id='invented',evidence_field='text')]},journal,['Save'])

    def test_visual_proposal_is_discarded_when_delayed_result_arrives(self):
        class DelayedBridge(Bridge):
            def observe(self):
                if self.reads>=1:self.saved=True
                return super().observe()
            def prepare(self,proposal):
                raise AssertionError('stale proposal reached localization')
            def execute(self,proposal):
                raise AssertionError('stale proposal reached execution')
        bridge=DelayedBridge()
        def delayed_chat(cfg,messages):
            if len(messages)>1:
                state=json.loads(messages[-1]['content'])
                if 'observation' in state and state['observation']['text']=='Not saved':
                    return json.dumps({'op':'visual_click','value':'save icon','observation_id':state['observation']['id']})
            return chat(cfg,messages)
        cfg=dict(CFG,browser_tab=1,visual_endpoint='http://127.0.0.1:1')
        with tasks.Journal() as journal:
            journal.append('start',cfg=cfg,task='Save details',expectations=None)
            self.assertEqual(structured.run(journal,4,bridge=bridge,chat=delayed_chat),0)
            self.assertFalse(any(e['kind']=='dispatch' for e in journal.events))
            self.assertTrue(any(e.get('method')=='fresh-state-before-visual' for e in journal.events))

    def test_rejected_assessment_survives_read_and_resume_without_dispatch(self):
        bridge=Bridge();calls=[]
        with tasks.Journal() as journal:
            ident=journal.id
            journal.append('start',cfg=CFG,task='Save details',expectations=None)
            journal.append('checklist',requirements=['Save details'])
            journal.append('assessment_request',role='assessor')
            journal.append('assessment_rejected',reason='bad quote',content='{}')
            journal.append('observation',observation=bridge.observe())
        def invalid(cfg,messages):
            state=json.loads(messages[-1]['content']);calls.append(state)
            self.assertIn('observations',state)  # Never request another action.
            return '{}'
        with tasks.Journal(ident) as journal:
            self.assertEqual(structured.run(journal,6,bridge=bridge,chat=invalid),1)
            self.assertEqual(len(calls),2)
            self.assertFalse(any(e['kind']=='dispatch' for e in journal.events))
        with tasks.Journal(ident) as journal:
            # A later explicit resume can recover a repaired assessor. Pending
            # assessment state survives, but the per-invocation retry budget renews.
            bridge.saved=True
            self.assertEqual(structured.run(journal,6,bridge=bridge,chat=chat),0)
            self.assertIsNone(structured.pending_assessment(journal))
            self.assertFalse(any(e['kind']=='dispatch' for e in journal.events))
        self.assertEqual(bridge.writes,0)

    def test_interrupted_assessment_repairs_against_current_readback(self):
        bridge=Bridge();bridge.saved=True
        with tasks.Journal() as journal:
            ident=journal.id
            journal.append('start',cfg=CFG,task='Save details',expectations=None)
            journal.append('checklist',requirements=['Save details'])
            journal.append('assessment_request',role='assessor')
        with tasks.Journal(ident) as journal:
            self.assertEqual(structured.run(journal,4,bridge=bridge,chat=chat),0)
            self.assertIsNone(structured.pending_assessment(journal))
            self.assertFalse(any(e['kind']=='dispatch' for e in journal.events))
        self.assertEqual(bridge.writes,0)

    def test_assessor_receives_its_own_rejected_evidence(self):
        calls=[]
        def assessor(cfg,messages):
            state=json.loads(messages[-1]['content']);calls.append(state)
            evidence='invented saved result' if len(calls)==1 else 'Saved'
            return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':evidence}]})
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'seen','text':'Saved','actions':[]})
            with self.assertRaisesRegex(ValueError,'not present'):
                structured.assess(journal,CFG,assessor,['Save details'])
            self.assertFalse(any(e['kind']=='finding' for e in journal.events))
            structured.assess(journal,CFG,assessor,['Save details'])
            self.assertIn('not present',calls[1]['previous_rejection']['reason'])
            self.assertEqual(calls[1]['requirements'],['Save details'])
            self.assertEqual(structured.progress(journal,['Save details'])[0]['state'],'supported')

    def test_assessor_lists_only_available_evidence_selections(self):
        calls=[]
        def assessor(cfg,messages):
            state=json.loads(messages[-1]['content']);calls.append(state)
            return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence_field':'text'}]})
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'before','text':'Ready','title':'',
                'actions':[{'ref':'r7','tag':'button','label':'Save'},
                           {'ref':'r8','tag':'a','label':'Navigation'}]})
            journal.append('observation',observation={'id':'after','text':'Saved','actions':[]})
            journal.append('assessment_rejected',reason='evidence field must select one observed action',content='bad field')
            structured.assess(journal,CFG,assessor,['Save details'])
            self.assertEqual(calls[0]['observations'][0]['evidence_fields'],['text','action:r7'])
            self.assertEqual(calls[0]['observations'][1]['evidence_fields'],['text'])
            self.assertIn('evidence_fields',calls[0]['correction'])
            self.assertNotIn('evidence_fields',structured.retained_evidence(journal)[0])

    def test_repeated_finish_with_unchanged_unresolved_evidence_stops_early(self):
        bridge=Bridge();reviews=[]
        def premature_finish(cfg,messages):
            if len(messages)>1 and 'observations' not in json.loads(messages[-1]['content']):
                return json.dumps({'op':'finish','observation_id':'current'})
            if len(messages)>1:reviews.append(messages)
            return chat(cfg,messages)
        with tasks.Journal() as journal:
            journal.append('start',cfg=CFG,task='Save details',expectations=None)
            self.assertEqual(structured.run(journal,12,bridge=bridge,chat=premature_finish),1)
            self.assertEqual(len(reviews),2)
            self.assertEqual(bridge.writes,0)
            self.assertIn('unchanged',journal.events[-1]['reason'])

    def test_assessment_schema_binds_fields_to_observation_and_keeps_all_states(self):
        schema=structured.assessment_schema([
            {'id':'e0','evidence_fields':['text','action:r7']},
            {'id':'e1','evidence_fields':['text']}],['Save','Verify'])
        progress=schema['properties']['progress']
        self.assertEqual((progress['minItems'],progress['maxItems']),(2,2))
        first,second=progress['items']['anyOf']
        self.assertEqual(first['properties']['evidence_field']['enum'],['text','action:r7'])
        self.assertEqual(second['properties']['observation_id']['enum'],['e1'])
        self.assertEqual(second['properties']['evidence_field']['enum'],['text'])
        self.assertEqual(set(second['properties']['state']['enum']),{'supported','unresolved','contradicted'})
        self.assertFalse(second['additionalProperties'])
        with self.assertRaises(ValueError):structured.assessment_schema([],['Save'])

    def test_finish_rechecks_page_before_declaring_review_stalled(self):
        class LateResult(Bridge):
            def observe(self):
                if self.reads>=2:self.saved=True
                return super().observe()
        bridge=LateResult()
        def awaiting_result(cfg,messages):
            if len(messages)>1 and 'observations' not in json.loads(messages[-1]['content']):
                return json.dumps({'op':'finish','observation_id':'current'})
            return chat(cfg,messages)
        with tasks.Journal() as journal:
            journal.append('start',cfg=CFG,task='Save details',expectations=None)
            self.assertEqual(structured.run(journal,12,bridge=bridge,chat=awaiting_result),0)
            self.assertEqual(bridge.writes,0)

    def test_browser_receipt_recovery_reviews_readback_without_replaying_input(self):
        class RecoveringBridge(Bridge):
            def recover_visual_receipt(self,ident):
                self.recovered=ident
                return {'known':True,'result':{'dispatched':True}}
            def execute(self,proposal):raise AssertionError('replayed recovered input')
        bridge=RecoveringBridge();bridge.saved=True
        with tasks.Journal() as journal:
            journal.append('start',cfg=CFG,task='Save details',expectations=None)
            journal.append('checklist',requirements=['Save details'])
            dispatch=journal.append('dispatch',proposal={'op':'visual_click','value':'Save icon','observation_id':'before'},identity='save',execution_id='a'*32)
            self.assertEqual(structured.run(journal,12,bridge=bridge,chat=chat),0)
            self.assertEqual(bridge.recovered,'a'*32)
            self.assertFalse(structured.pending(journal))
            self.assertTrue(any(e['kind']=='receipt' and e.get('recovered') and e['dispatch']==dispatch['seq'] for e in journal.events))
            self.assertEqual(len([e for e in journal.events if e['kind']=='dispatch']),1)

    def test_assessor_can_revisit_stale_findings_without_inventing_evidence(self):
        calls=[]
        def assessor(cfg,messages):
            calls.append(json.loads(messages[-1]['content']))
            return json.dumps({'progress':[{'requirement':0,'state':'supported','observation_id':'current','evidence':'Saved'}]})
        with tasks.Journal() as journal:
            journal.append('observation',observation={'id':'before','text':'Not saved','actions':[]})
            journal.append('finding',finding={'requirement':0,'state':'unresolved','observation_id':'before','evidence':'Not saved'})
            journal.append('observation',observation={'id':'after','text':'Saved','actions':[]})
            structured.assess(journal,CFG,assessor,['Submit form'])
            self.assertEqual(calls[0]['previous_findings'][0]['state'],'unresolved')
            self.assertEqual([o['id'] for o in calls[0]['observations']],['e0','e1'])
            self.assertEqual(structured.progress(journal,['Submit form'])[0]['state'],'supported')

    def test_verified_token_receipt_is_available_as_completion_evidence(self):
        with tasks.Journal() as journal:
            dispatch=journal.append('dispatch',proposal={'op':'save_token'},identity='save')
            receipt=journal.append('receipt',dispatch=dispatch['seq'],result={'saved':'/private/token','account':'owner','role':'write','mode':'0600'})
            journal.append('observation',observation={'id':'page','text':'Token created','actions':[]})
            proposal={'progress':[{'requirement':0,'state':'supported','observation_id':'receipt-'+str(receipt['seq']),'evidence':'/private/token'}]}
            self.assertEqual(structured.findings(proposal,journal,['Save token'])[0]['state'],'supported')
            journal.append('receipt',dispatch=dispatch['seq'],error='save failed')
            self.assertEqual(len(structured.retained_evidence(journal)),2)
            journal.append('receipt',dispatch=dispatch['seq'],result={'saved':'/bad/token','role':'read','mode':'0600'})
            self.assertEqual(len(structured.retained_evidence(journal)),2)

    def test_control_priority_keeps_form_before_navigation_without_changing_refs(self):
        from skycom.structured_chrome import prioritize_actions
        links=[{'ref':'r'+str(i),'tag':'a','label':'Navigation'} for i in range(70)]
        controls=[{'ref':'r70','tag':'input','label':'Token name'},
                  {'ref':'r71','tag':'button','label':'Create token'},
                  {'ref':'r72','tag':'label','label':'Write'}]
        ranked=prioritize_actions(links+controls)[:60]
        self.assertTrue(all(c in ranked for c in controls))
        self.assertEqual(controls[0]['ref'],'r70')

    def test_empty_optional_value_is_ignored_but_meaningful_value_is_not(self):
        obs=Bridge().observe()
        self.assertNotIn('value',structured.parse('{"op":"click","ref":"r0","value":""}',obs))
        with self.assertRaisesRegex(ValueError,'does not take a value'):
            structured.parse('{"op":"click","ref":"r0","value":"different target"}',obs)

    def test_assessment_omits_navigation_handles_without_altering_evidence(self):
        observation={'id':'kept','url':'https://fixture.test/saved','text':'Saved and Documentation',
                     'actions':[{'ref':'r0','tag':'a','label':'Documentation'},
                                {'ref':'r1','tag':'input','label':'Name','lastFill':'Ada'}]}
        result=structured.assessment_observations([observation])[0]
        self.assertEqual(result['actions'],observation['actions'][1:])
        self.assertEqual(result['text'],observation['text'])
        self.assertEqual(result['id'],'kept')
        self.assertEqual(len(observation['actions']),2)
        self.assertEqual(result['assessment_omitted_navigation'],1)

    def test_complete_task_and_journal(self):
        bridge = Bridge()
        self.assertEqual(structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat), 0)
        self.assertEqual(bridge.writes, 1)
        events = tasks.read(self.task_id())
        self.assertEqual(events[-1]['status'], 'verified')
        self.assertLess(next(e['seq'] for e in events if e['kind'] == 'dispatch'), next(e['seq'] for e in events if e['kind'] == 'receipt'))
        self.assertEqual((tasks.task_path(self.task_id()) / 'events.jsonl').stat().st_mode & 0o777, 0o600)

    def test_plain_language_needs_no_contract(self):
        self.assertEqual(structured.start('Save details', CFG, bridge=Bridge(), chat=chat), 0)
        self.assertEqual(tasks.read(self.task_id())[-1]['status'], 'observed')

    def test_kill_after_submission_reconciles_without_model_or_second_write(self):
        bridge = Bridge(); bridge.crash = 'after'
        with self.assertRaises(SystemExit):
            structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        bridge.crash = None
        with patch('skycom.cli._chat', side_effect=AssertionError('must not need a model')):
            self.assertEqual(structured.resume(self.task_id(), bridge=bridge), 0)
        self.assertEqual(bridge.writes, 1)
        self.assertEqual(tasks.read(self.task_id())[-1]['status'], 'verified')

    def test_model_thinking_and_output_limit_survive_start_and_resume(self):
        bridge = Bridge()
        cfg = dict(CFG, enable_thinking='off', response_tokens='1024')
        observed = []

        def model(actual, messages):
            observed.append((actual.get('enable_thinking'),actual.get('response_tokens')))
            return chat(actual, messages)

        # Zero action budget leaves a real journal for the resume path.
        self.assertEqual(structured.start('Save details', cfg, max_steps=0,
                                         expectations=SPEC, bridge=bridge, chat=model), 1)
        ident = self.task_id()
        self.assertEqual(tasks.read(ident)[0]['cfg'].get('enable_thinking'), 'off')
        self.assertEqual(tasks.read(ident)[0]['cfg'].get('response_tokens'), '1024')
        self.assertTrue(observed)
        self.assertEqual(set(observed), {('off','1024')})
        observed.clear()
        cfg['enable_thinking'] = 'on'  # Later caller changes cannot alter the journal.
        cfg['response_tokens'] = '512'
        self.assertEqual(structured.resume(ident, bridge=bridge, chat=model), 0)
        self.assertTrue(observed)
        self.assertEqual(set(observed), {('off','1024')})
        self.assertEqual(bridge.writes, 1)

    def test_resume_completed_task_does_nothing(self):
        bridge = Bridge()
        structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        with patch.object(bridge, 'observe', side_effect=AssertionError('must not act')):
            self.assertEqual(structured.resume(self.task_id(), bridge=bridge, chat=chat), 0)
        self.assertEqual(bridge.writes, 1)

    def test_uncertain_submission_is_not_blindly_repeated(self):
        bridge = Bridge(); bridge.crash = 'before'
        with self.assertRaises(SystemExit):
            structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        bridge.crash = None
        self.assertEqual(structured.resume(self.task_id(), max_steps=3, bridge=bridge, chat=chat), 1)
        self.assertEqual(bridge.writes, 0)

    def test_uncertain_repeat_limit_survives_resume(self):
        bridge = Bridge(); bridge.crash = 'before'
        with self.assertRaises(SystemExit):
            structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        bridge.crash = None
        self.assertEqual(structured.resume(self.task_id(), max_steps=1, bridge=bridge, chat=chat), 1)
        before = len(tasks.read(self.task_id()))
        self.assertEqual(structured.resume(self.task_id(), max_steps=12, bridge=bridge, chat=chat), 1)
        events = tasks.read(self.task_id())
        self.assertEqual(sum(e['kind']=='proposal' for e in events[before:]), 1)
        self.assertIn('uncertain effect', events[-1]['reason'])
        self.assertEqual(bridge.writes, 0)

    def test_uncertain_repeat_refresh_recovers_delayed_completion(self):
        bridge = Bridge(); bridge.crash = 'before'
        with self.assertRaises(SystemExit):
            structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        bridge.crash = None
        original = bridge.observe
        reads = 0
        def delayed():
            nonlocal reads
            reads += 1
            if reads == 2:bridge.saved = True
            return original()
        bridge.observe = delayed
        self.assertEqual(structured.resume(self.task_id(), max_steps=12, bridge=bridge, chat=chat), 0)
        self.assertEqual(bridge.writes, 0)
        self.assertEqual(tasks.read(self.task_id())[-1]['status'], 'verified')

    def test_invalid_format_never_executes(self):
        def invalid(cfg, messages):
            return chat(cfg, messages) if len(messages) == 1 else 'RUN: echo bad'
        bridge = Bridge()
        self.assertEqual(structured.start('Save details', CFG, max_steps=2, bridge=bridge, chat=invalid), 1)
        self.assertEqual(bridge.writes, 0)

    def test_missing_evidence_cannot_finish(self):
        def unsupported(cfg, messages):
            if len(messages) == 1:
                return chat(cfg, messages)
            obs = json.loads(messages[-1]['content'])['observation']
            return json.dumps({'op': 'finish', 'observation_id': obs['id']})
        self.assertEqual(structured.start('Save details', CFG, max_steps=2, bridge=Bridge(), chat=unsupported), 1)

    def test_fixed_outcome_cannot_be_overridden_by_model(self):
        def dishonest(cfg, messages):
            if len(messages) == 1:
                return chat(cfg, messages)
            obs = json.loads(messages[-1]['content'])['observation']
            return json.dumps({'op': 'finish', 'observation_id': obs['id'], 'reason': 'trust me'})
        bridge = Bridge()
        self.assertEqual(structured.start('Save details', CFG, max_steps=2, expectations=SPEC, bridge=bridge, chat=dishonest), 1)
        self.assertEqual(bridge.writes, 0)

    def test_next_turn_includes_action_and_matching_receipt(self):
        requests = []
        def inspect(cfg, messages):
            if len(messages) > 1:
                state = json.loads(messages[-1]['content'])
                if 'observation' in state:
                    requests.append(state)
            return chat(cfg, messages)
        structured.start('Save details', CFG, bridge=Bridge(), chat=inspect)
        recent = requests[-1]['recent_actions'][-1]
        self.assertEqual(recent['action']['op'], 'click')
        self.assertTrue(recent['result']['result']['dispatched'])

    def test_interrupt_before_intent_can_resume_and_submit_once(self):
        bridge = Bridge()
        original = tasks.Journal.append
        def interrupt(journal, kind, **data):
            if kind == 'dispatch':
                raise SystemExit('killed before intent')
            return original(journal, kind, **data)
        with patch.object(tasks.Journal, 'append', interrupt), self.assertRaises(SystemExit):
            structured.start('Save details', CFG, expectations=SPEC, bridge=bridge, chat=chat)
        self.assertEqual(structured.resume(self.task_id(), bridge=bridge, chat=chat), 0)
        self.assertEqual(bridge.writes, 1)

    def test_preflight_error_does_not_create_uncertain_dispatch(self):
        bridge = Bridge()
        bridge.prepare = lambda p: (_ for _ in ()).throw(ValueError('target replaced'))
        structured.start('Save details', CFG, max_steps=2, bridge=bridge, chat=chat)
        self.assertFalse(any(e['kind'] == 'dispatch' for e in tasks.read(self.task_id())))
        self.assertEqual(bridge.writes, 0)

    def test_target_and_boolean_validation(self):
        obs = Bridge().observe()
        for p in [{'op':'click','ref':'r99'}, {'op':'click','ref':'r0','shell':'bad'},
                  {'op':'set_checked','ref':'r0','value':'true'}, {'op':'click','ref':'r0','value':'extra'}]:
            with self.subTest(p=p), self.assertRaises(ValueError):
                structured.parse(json.dumps(dict(p, observation_id=obs['id'])), obs)
        with self.assertRaises(ValueError):
            structured.parse(json.dumps({'op':'read','observation_id':'old'}), obs)

    def test_contract_is_bound_to_assigned_tab(self):
        spec = json.loads(json.dumps(SPEC)); spec['checks'][0]['tab_id'] = 43
        with self.assertRaises(ValueError):
            structured.start('Save', CFG, expectations=spec)

    def test_journal_lock_and_torn_append(self):
        with tasks.Journal() as journal:
            journal.append('start', task='x')
            ident = journal.id
            with self.assertRaises(ValueError):
                tasks.Journal(ident)
        file = tasks.task_path(ident) / 'events.jsonl'
        with open(file, 'ab') as stream:
            stream.write(b'{"partial":')
        with tasks.Journal(ident) as journal:
            journal.append('resume')
        self.assertEqual([e['kind'] for e in tasks.read(ident)], ['start', 'resume'])

    def test_token_values_redacted_in_nested_events(self):
        with tasks.Journal() as journal:
            journal.append('start', task='x', nested={'token':'hf_0123456789abcdefgh'})
            ident = journal.id
        self.assertNotIn('hf_', (tasks.task_path(ident) / 'events.jsonl').read_text())

    def test_chrome_expectation_validation(self):
        outcomes.validate(SPEC)
        for value in [True, '42', 0]:
            spec = json.loads(json.dumps(SPEC)); spec['checks'][0]['tab_id'] = value
            with self.assertRaises(ValueError): outcomes.validate(spec)

    def test_cli_opt_in_only(self):
        with patch.object(cli, 'load_cfg', return_value=CFG), \
             patch('skycom.lanes.realbrowse.tabs', return_value=[{'id':'42','url':'https://fixture.test'}]), \
             patch('skycom.structured.start', return_value=0) as start, patch.object(cli, 'do_task', return_value=0) as legacy:
            cli.task_main(['--structured','--chrome-tab','42','Save'])
            start.assert_called_once(); legacy.assert_not_called()
            cli.task_main(['--chrome-tab','42','Save'])
            legacy.assert_called_once()
