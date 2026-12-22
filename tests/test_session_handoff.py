import contextlib,copy,unittest
from unittest.mock import patch
from skycom.browser_journey import owned_tab

class SessionHandoffTests(unittest.TestCase):
 def exercise(self,verified=True,interrupt=False,changed=False):
  state={'windows':[{'id':10,'tabs':[{'id':1}],'active_tab_index':1}]};closed=[];record={}
  def create(*args):state['windows'][0]['tabs'].append({'id':2});state['windows'][0]['active_tab_index']=2;return 2
  def close(*args):closed.append(args[-1]);state['windows'][0]['tabs']=[{'id':1}];state['windows'][0]['active_tab_index']=1
  with contextlib.ExitStack() as stack:
   stack.enter_context(patch('skycom.native_app.ui_pid',return_value=42))
   stack.enter_context(patch('skycom.native_chrome_profile.selected',return_value='Travis'))
   stack.enter_context(patch('skycom.native_chrome_profile.select'))
   stack.enter_context(patch('skycom.browser_journey.chrome.snapshot',side_effect=lambda *a:copy.deepcopy(state)))
   stack.enter_context(patch('skycom.browser_journey.chrome.create_tab',side_effect=create))
   stack.enter_context(patch('skycom.browser_journey.chrome.close_tab',side_effect=close))
   stack.enter_context(patch('skycom.browser_journey.chrome.event'))
   stack.enter_context(patch('skycom.browser_journey.chrome.prop'))
   stack.enter_context(patch('skycom.browser_journey.chrome.by_id'))
   stack.enter_context(patch('skycom.browser_journey.chrome.D'))
   try:
    with owned_tab(record,'https://example.test','Travis',keep_verified=True):
     record.update(verified=verified,website_account_verified=verified)
     if changed:state['windows'][0]['active_tab_index']=1
     if interrupt:raise RuntimeError('caller interrupted')
   except RuntimeError:
    if not interrupt:raise
  return record,closed
 def test_only_successful_exact_active_tab_is_retained(self):
  record,closed=self.exercise();self.assertTrue(record['session_retained']);self.assertEqual(record['retained_tab_id'],2);self.assertEqual(closed,[])
 def test_mismatch_or_changed_active_tab_is_closed(self):
  for options in ({'verified':False},{'changed':True}):
   record,closed=self.exercise(**options);self.assertFalse(record['session_retained']);self.assertEqual(closed,[2]);self.assertTrue(record['restored'])
 def test_exception_cannot_retain_even_after_account_check(self):
  record,closed=self.exercise(interrupt=True);self.assertFalse(record['session_retained']);self.assertEqual(closed,[2])
