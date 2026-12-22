import contextlib,json,unittest
from types import SimpleNamespace
from unittest.mock import patch
from skycom.native_saved_login import check
from skycom.procedures import parameters_for

class SavedLoginTests(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        def mock(name,**kw):return self.stack.enter_context(patch('skycom.native_saved_login.'+name,**kw))
        def js(script):return True
        js.pid=1;js.window_id=2;js.tab_id=3
        @contextlib.contextmanager
        def owned(record,*a,**k):
            try:yield js
            finally:record['restored']=True
        mock('owned_tab',side_effect=owned)
        self.wait=mock('wait_for',return_value=True)
        self.snapshot={'windows':[{'id':2,'active_tab_index':1,'tabs':[{'id':3}]}]}
        self.stack.enter_context(patch('skycom.native_chrome.snapshot',side_effect=lambda pid:self.snapshot))
        self.observe=mock('observe',return_value=([{'label':'Username or Email address','node':'u'}],{'u':object()},[]))
        mock('saved_suggestion',return_value=object());mock('settled_suggestion',return_value=object())
        self.click=mock('click_geometry');self.submit=mock('step');self.unlock=mock('unlock')
        self.decider=SimpleNamespace(select=lambda a,g,**k:k['direct'])
    def test_submit_once_with_account_precondition_and_restore(self):
        result=check('P','a@b',self.decider)
        self.assertTrue(result['website_account_verified']);self.assertTrue(result['restored'])
        self.assertFalse(result['password_value_read']);self.submit.assert_called_once()
        self.assertIn('a@b',self.submit.call_args.kwargs['precondition'])
        self.unlock.assert_not_called()
    def test_unavailable_page_never_clicks_or_submits(self):
        self.wait.return_value=False
        result=check('P','a@b',self.decider)
        self.assertEqual(result['status'],'login_page_unavailable');self.click.assert_not_called();self.submit.assert_not_called()
    def test_tab_drift_during_selection_blocks_native_click(self):
        def choose(*a,**k):self.snapshot['windows'][0]['tabs'][0]['id']=9;return k['direct']
        with self.assertRaisesRegex(RuntimeError,'tab changed'):check('P','a@b',SimpleNamespace(select=choose))
        self.click.assert_not_called();self.submit.assert_not_called()
    def test_parameters_cannot_supply_password_or_other_website(self):
        for extra in [{'password':'private'},{'url':'https://other.test'}]:
            with self.assertRaises(ValueError):parameters_for('huggingface-saved-login-check-v1',dict(profile='P',account='a@b',**extra))
    def test_existing_only_missing_session_never_touches_credentials(self):
        self.wait.return_value=False
        result=check('P','a@b',self.decider,keep_session=True,existing_only=True)
        self.assertFalse(result['verified']);self.assertEqual(result['status'],'existing_session_unavailable')
        self.observe.assert_not_called();self.click.assert_not_called();self.unlock.assert_not_called();self.submit.assert_not_called()
    def test_existing_only_matching_session_retained_without_credentials(self):
        result=check('P','a@b',self.decider,keep_session=True,existing_only=True)
        self.assertTrue(result['existing_session_reused']);self.assertTrue(result['verified'])
        self.observe.assert_not_called();self.submit.assert_not_called()
    def test_existing_only_requires_boolean_and_regular_handoff(self):
        for bad in ('true',1,None):
            with self.assertRaises(ValueError):parameters_for('huggingface-login-handoff-v1',dict(profile='P',account='a@b',existing_only=bad))
        with self.assertRaises(ValueError):check('P','a@b',self.decider,existing_only=True)
