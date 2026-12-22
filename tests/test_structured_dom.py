"""Real DOM tests for the structured bridge, independent of model choice."""
import importlib.util
import json
import unittest
from unittest.mock import patch
from skycom.structured_chrome import Chrome, OBSERVE, ACTION, CHECK


@unittest.skipUnless(importlib.util.find_spec('playwright'), 'requires optional browser extra')
class StructuredDOMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.page.set_content('''<label>Name<input id="name"></label>
<label>Organization access<input id="org" type="checkbox"></label>
<label>Tier<select id="tier"><option value="basic">Basic</option><option value="pro">Pro</option></select></label>
<button id="save" onclick="window.writes=(window.writes||0)+1;document.querySelector('#status').textContent='Saved'">Save</button>
<p id="status">Not saved</p>''')

    def tearDown(self): self.page.close()

    def test_duplicate_links_have_record_context_and_rebinding_blocks_dispatch(self):
        self.page.set_content("""<table><tr><td>Jules Rowan</td><td><a href='#jules'>Field notes</a></td></tr>
<tr><td>Nora Finch</td><td><a href='#nora'>Field notes</a></td></tr></table>""")
        observed=self.page.evaluate(OBSERVE.replace('OBSERVATION_ID',json.dumps('row-test')))
        first,second=observed['actions']
        self.assertEqual(first['label'],second['label'])
        self.assertEqual(first['context'],'Jules Rowan Field notes')
        self.assertEqual(second['context'],'Nora Finch Field notes')
        proposal=dict(op='validate',ref=second['ref'],observation_id='row-test')
        self.assertTrue(self.page.evaluate(ACTION.replace('PROPOSAL',json.dumps(proposal)))['validated'])
        self.page.locator('tr').nth(1).locator('td').first.evaluate("e=>e.textContent='Different owner'")
        with self.assertRaisesRegex(Exception,'target changed'):
            self.page.evaluate(ACTION.replace('PROPOSAL',json.dumps(proposal)))

    def test_outcome_probe_is_prompt_but_final_verification_waits(self):
        from skycom.structured_browser import dispatch
        import time
        self.frame_fixture()
        check={'kind':'browser','url':'http://fixture.test/','selector':'#saved','text':'Saved'}
        began=time.monotonic()
        with self.assertRaises(AssertionError):
            dispatch(self.page,'http://fixture.test','probe',check)
        self.assertLess(time.monotonic()-began,1)
        self.page.evaluate("setTimeout(()=>document.body.insertAdjacentHTML('beforeend','<p id=saved>Saved</p>'),150)")
        self.assertTrue(dispatch(self.page,'http://fixture.test','verify',check)['passed'])
        self.assertTrue(dispatch(self.page,'http://fixture.test','probe',check)['passed'])

    def frame_fixture(self):
        def route(request):
            url=request.request.url
            html=('<h1>Profile editor</h1><iframe src="/form"></iframe><iframe src="http://other.test/form"></iframe>'
                  if url=='http://fixture.test/' else
                  '<label>Display name<input id="name"></label><button onclick="window.writes=(window.writes||0)+1;document.querySelector(\'#status\').textContent=\'Saved\'">Save profile</button><p id="status">Unsaved</p>')
            request.fulfill(status=200,content_type='text/html',body=html)
        self.page.route('http://**/*',route)
        self.page.goto('http://fixture.test/')

    def test_same_origin_frame_controls_are_bound_and_execute(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture();origin='http://fixture.test'
        obs=dispatch(self.page,origin,'observe',None)
        self.assertEqual(obs['included_frames'],1);self.assertEqual(obs['excluded_frames'],1)
        self.assertIn('Unsaved',obs['text'])
        name=next(a for a in obs['actions'] if a['label']=='Display name')
        save=next(a for a in obs['actions'] if a['label']=='Save profile')
        proposal={'op':'fill','ref':name['ref'],'observation_id':obs['id'],'value':'Mira'}
        dispatch(self.page,origin,'prepare',proposal);dispatch(self.page,origin,'execute',proposal)
        dispatch(self.page,origin,'execute',{'op':'click','ref':save['ref'],'observation_id':obs['id']})
        frame=self.page.frames[1]
        self.assertEqual(frame.locator('#name').input_value(),'Mira')
        self.assertEqual(frame.evaluate('window.writes'),1)
        self.assertIn('Saved',dispatch(self.page,origin,'observe',None)['text'])

    def test_visual_receipt_is_retrievable_and_same_identity_never_replays(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture();origin='http://fixture.test'
        request={'id':'a'*32,'click':{'capture_id':'capture','x':1,'y':2}}
        with patch('skycom.visual.click',return_value={'dispatched':True}) as click:
            self.assertFalse(dispatch(self.page,origin,'visual_receipt',{'id':request['id']})['known'])
            dispatch(self.page,origin,'visual_click_once',request)
            receipt=dispatch(self.page,origin,'visual_receipt',{'id':request['id']})
            self.assertTrue(receipt['known']);self.assertTrue(receipt['result']['dispatched'])
            dispatch(self.page,origin,'visual_click_once',request)
            self.assertEqual(click.call_count,1)
            with self.assertRaisesRegex(ValueError,'another action'):
                dispatch(self.page,origin,'visual_click_once',dict(request,click={'x':9}))

    def test_interrupted_browser_execution_has_no_completed_receipt_and_cannot_replay(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture();origin='http://fixture.test'
        request={'id':'b'*32,'click':{'capture_id':'capture','x':1,'y':2}}
        with patch('skycom.visual.click',side_effect=RuntimeError('input outcome unknown')) as click:
            with self.assertRaises(RuntimeError):dispatch(self.page,origin,'visual_click_once',request)
            self.assertFalse(dispatch(self.page,origin,'visual_receipt',{'id':request['id']})['known'])
            with self.assertRaisesRegex(ValueError,'uncertain'):
                dispatch(self.page,origin,'visual_click_once',request)
            self.assertEqual(click.call_count,1)

    def test_parent_dialog_and_replaced_frame_block_old_handles(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture();origin='http://fixture.test'
        obs=dispatch(self.page,origin,'observe',None)
        save=next(a for a in obs['actions'] if a['label']=='Save profile')
        proposal={'op':'click','ref':save['ref'],'observation_id':obs['id']}
        self.page.evaluate("document.body.insertAdjacentHTML('beforeend','<dialog>Hold</dialog>');document.querySelector('dialog').showModal()")
        with self.assertRaisesRegex(ValueError,'active dialog'):dispatch(self.page,origin,'execute',proposal)
        self.page.evaluate("document.querySelector('dialog').remove();document.querySelector('iframe').remove()")
        with self.assertRaisesRegex(ValueError,'detached'):dispatch(self.page,origin,'execute',proposal)

    def test_inline_and_nested_blank_frames_execute_but_opaque_inline_is_excluded(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture()
        self.page.evaluate('''()=>{
            document.querySelectorAll('iframe').forEach(e=>e.remove());
            const inline=document.createElement('iframe');inline.id='inline';
            inline.srcdoc='<label>Inline name<input></label><iframe></iframe>';
            const opaque=document.createElement('iframe');opaque.sandbox='allow-scripts';
            opaque.srcdoc='<button>Forbidden</button>';
            document.body.append(inline,opaque);
        }''')
        inline=self.page.frame_locator('#inline')
        inline.locator('input').wait_for()
        child=next(f for f in self.page.frames if f.url=='about:blank')
        child.evaluate("document.body.innerHTML='<button onclick=\"window.writes=(window.writes||0)+1\">Inline save</button>'")
        obs=dispatch(self.page,'http://fixture.test','observe',None)
        self.assertEqual(obs['included_frames'],2)
        self.assertEqual(obs['excluded_frames'],1)
        self.assertNotIn('Forbidden',[a['label'] for a in obs['actions']])
        for label,op,value in [('Inline name','fill','Mira'),('Inline save','click',None)]:
            action=next(a for a in obs['actions'] if a['label']==label)
            dispatch(self.page,'http://fixture.test','execute',dict(op=op,ref=action['ref'],observation_id=obs['id'],value=value))
        self.assertEqual(inline.locator('input').input_value(),'Mira')
        self.assertEqual(child.evaluate('window.writes'),1)

    def test_sandboxed_same_url_frame_is_not_exposed(self):
        from skycom.structured_browser import dispatch
        self.frame_fixture()
        self.page.evaluate("document.querySelector('iframe').setAttribute('sandbox','allow-scripts');document.querySelector('iframe').src='/form?reload=1'")
        self.page.wait_for_function("document.querySelector('iframe').contentWindow!==null")
        self.page.wait_for_load_state('load')
        obs=dispatch(self.page,'http://fixture.test','observe',None)
        self.assertEqual(obs['actions'],[])

    def observe(self, id='a'):
        return self.page.evaluate(OBSERVE.replace('OBSERVATION_ID', json.dumps(id)))

    def act(self, op, ref, value=None, id='a'):
        return self.page.evaluate(ACTION.replace('PROPOSAL', json.dumps(dict(op=op, ref=ref, value=value, observation_id=id))))

    def test_set_checked_is_idempotent(self):
        self.observe()
        self.act('set_checked','r1',True)
        self.act('set_checked','r1',True)
        self.assertTrue(self.page.locator('#org').is_checked())
        self.act('set_checked','r1',False)
        self.assertFalse(self.page.locator('#org').is_checked())

    def test_empty_aria_modal_root_does_not_hide_the_page(self):
        self.page.evaluate("document.body.insertAdjacentHTML('beforeend','<div aria-modal=\"true\" class=\"relative w-full h-full\" style=\"width:800px;height:600px\"></div>')")
        obs=self.observe('portal')
        self.assertFalse(obs['modal'])
        labels=[a['label'] for a in obs['actions']]
        self.assertEqual(len(labels),4)
        self.assertEqual((labels[0],labels[-1]),('Name','Save'))
        self.assertIn('Not saved',obs['text'])
        self.act('click','r3',id='portal')
        self.assertEqual(self.page.evaluate('window.writes'),1)

    def test_modal_hides_background_controls_and_blocks_old_refs(self):
        self.observe()
        self.page.evaluate("document.body.insertAdjacentHTML('beforeend','<dialog><input aria-label=Token><button>Done</button></dialog>');document.querySelector('dialog').showModal()")
        with self.assertRaisesRegex(Exception,'behind the active dialog'):
            self.act('click','r3')
        obs=self.observe('modal')
        self.assertTrue(obs['modal'])
        self.assertEqual([a['label'] for a in obs['actions']],['Token','Done'])
        self.assertNotIn('Not saved',obs['text'])
        self.assertIsNone(self.page.evaluate('window.writes'))

    def test_visible_label_exposes_hidden_radio_control(self):
        self.page.set_content('<input id="mode" type="radio" style="display:none"><label for="mode">Write</label>')
        obs=self.observe()
        self.assertEqual(obs['actions'][0]['label'],'Write')
        self.act('click','r0')
        self.assertTrue(self.page.locator('#mode').is_checked())

    def test_fill_and_select_then_submit_once(self):
        self.observe()
        self.act('fill','r0','Mira Vale')
        self.act('select','r2','pro')
        self.act('click','r3')
        self.assertEqual(self.page.locator('#name').input_value(),'Mira Vale')
        fresh=self.observe('fresh')
        self.assertEqual(fresh['actions'][0]['lastFill'],'Mira Vale')
        self.assertTrue(fresh['actions'][0]['matchesLastFill'])
        self.page.locator('#name').fill('changed externally')
        self.assertFalse(self.observe('newer')['actions'][0]['matchesLastFill'])
        self.assertEqual(self.page.locator('#tier').input_value(),'pro')
        self.assertEqual(self.page.evaluate('window.writes'),1)
        check={'url':'about:blank','selector':'#status','text':'Saved'}
        self.assertTrue(self.page.evaluate(CHECK.replace('CHECK_SPEC',json.dumps(check)))['passed'])

    def test_changed_node_and_stale_observation(self):
        self.observe()
        self.page.locator('#save').evaluate('(e)=>e.textContent="Different operation"')
        with self.assertRaisesRegex(Exception,'target changed'): self.act('click','r3')
        self.observe('b')
        with self.assertRaisesRegex(Exception,'stale observation'): self.act('fill','r0','x')

    def test_replacement_and_insertion_cannot_retarget(self):
        self.observe()
        self.page.evaluate("document.body.insertAdjacentHTML('afterbegin','<button>Other</button>')")
        self.act('fill','r0','original')
        self.assertEqual(self.page.locator('#name').input_value(),'original')
        self.page.locator('#name').evaluate('(e)=>e.outerHTML="<input id=name>"')
        with self.assertRaisesRegex(Exception,'target changed'): self.act('fill','r0','wrong')

    def test_disabled_select_and_wrong_control(self):
        self.observe()
        with self.assertRaisesRegex(Exception,'editable text'): self.act('fill','r1','yes')
        with self.assertRaisesRegex(Exception,'option missing'): self.act('select','r2','nonexistent')
        self.page.locator('#save').evaluate('(e)=>e.disabled=true')
        with self.assertRaisesRegex(Exception,'unavailable'): self.act('click','r3')

    def test_observations_omit_password_values(self):
        self.page.set_content('<input type=password value="never-print-me"><input value="private-value">')
        obs=self.observe()
        self.assertNotIn('never-print-me',json.dumps(obs))
        self.assertNotIn('private-value',json.dumps(obs))

    def test_find_filters_and_large_observation_is_explicit(self):
        chrome=Chrome({'chrome_tab':42,'chrome_origin':'https://fixture.test'})
        actions=[{'ref':'r'+str(i),'label':'Control '+str(i)} for i in range(100)]
        snapshot={'id':'a','text':'x'*12000,'actions':actions}
        with patch.object(chrome,'js',side_effect=lambda *args:dict(snapshot,actions=list(actions))):
            first=chrome.observe()
            self.assertEqual(len(first['actions']),60)
            self.assertEqual(first['omitted_actions'],40)
            chrome.execute({'op':'find','value':'Control 99'})
            found=chrome.observe()
            self.assertEqual([a['ref'] for a in found['actions']],['r99'])
            self.assertEqual(found['omitted_actions'],0)

    def test_native_label_can_name_an_empty_input_without_reading_its_value(self):
        from skycom.lanes.realbrowse import NATIVE_LABEL_JS
        self.page.set_content('<label for="login">Username or Email address</label><input id="login" data-rbref="r0"><label for="pw">Password</label><input id="pw" type="password" value="never-export-this" data-rbref="r1">')
        script=lambda ref:NATIVE_LABEL_JS.replace('SELECTOR',json.dumps('[data-rbref="'+ref+'"]'))
        self.assertEqual(self.page.evaluate(script('r0')),'Username or Email address')
        self.assertEqual(self.page.evaluate(script('r1')),'Password')
        self.page.eval_on_selector('#login','e=>e.style.display="none"')
        self.assertEqual(self.page.evaluate(script('r0')),'')
        self.page.set_content('<input aria-label="Invisible accessible name" data-rbref="r0"><input placeholder="Visible placeholder" data-rbref="r1">')
        self.assertEqual(self.page.evaluate(script('r0')),'')
        self.assertEqual(self.page.evaluate(script('r1')),'Visible placeholder')

    def test_native_click_receipt_uses_boolean_dispatch(self):
        chrome=Chrome({'chrome_tab':42,'chrome_origin':'https://fixture.test'})
        def click(tab,ref,before_click=None):before_click();return 'posted'
        with patch.object(chrome,'js',return_value={'validated':True}),patch('skycom.lanes.realbrowse.native_click',side_effect=click):
            result=chrome.execute({'op':'native_click','ref':'r0','observation_id':'a'})
        self.assertIs(result['dispatched'],True)
        self.assertEqual(result['message'],'posted')

    def test_native_click_validates_immediately_before_event(self):
        chrome=Chrome({'chrome_tab':42,'chrome_origin':'https://fixture.test'})
        def click(tab,ref,before_click=None):
            before_click()
            return 'posted'
        with patch.object(chrome,'js',side_effect=[{'validated':True},ValueError('target changed')]), \
             patch('skycom.lanes.realbrowse.native_click',side_effect=click):
            with self.assertRaisesRegex(ValueError,'target changed'):
                chrome.execute({'op':'native_click','ref':'r0','observation_id':'a'})
