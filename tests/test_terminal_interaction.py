import unittest
from skycom.terminal_interaction import recent_view,finish_cmux

class RecentViewTests(unittest.TestCase):
 def test_current_view_has_list_structure(self):
  screen='  RECENT CONVERSATIONS  \nRecent families · 80 families · 80 visible\nh expand/collapse · f star\nesc back'
  self.assertEqual(recent_view(screen),'conversation-families')
  self.assertIsNone(recent_view(screen.replace('80 visible','80 visible · search: unrelated')))
  self.assertEqual(recent_view(screen.replace('h expand/collapse','h children')),'conversation-families')
  self.assertIsNone(recent_view(screen.replace('RECENT CONVERSATIONS','SEARCH')))
 def test_dashboard_label_is_not_a_list(self):
  self.assertIsNone(recent_view('SEARCH\nRECENT SESSIONS\nLEARN NAVCOM\nenter go'))
 def test_already_open_list_does_not_receive_navigation(self):
  class Fake:
   def call(self,method,params):
    if method!='surface.read_text':raise AssertionError('Unexpected navigation')
    return {'text':'RECENT CONVERSATIONS\nRecent families · 0 families · 0 visible\nh expand/collapse\nesc back'}
  result=finish_cmux(Fake(),{}, {'interaction':'navcom_recent'})
  self.assertEqual(result['view_contract'],'conversation-families')
