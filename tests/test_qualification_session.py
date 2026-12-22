import unittest
from skycom.qualification_session import owned_target
from skycom.procedure_qualification import qualify
from unittest.mock import patch
from skycom.procedures import CATALOG

class SessionQualificationTests(unittest.TestCase):
 def test_cleanup_requires_exact_new_tab_and_preserved_original_tabs(self):
  before={'windows':[{'id':1,'tabs':[{'id':10}]}]};after={'windows':[{'id':1,'tabs':[{'id':10},{'id':11}]}]}
  receipt={'verified':True,'retained_window_id':1,'retained_tab_id':11}
  self.assertEqual(owned_target(before,after,receipt),(1,11))
  for bad in (dict(receipt,retained_tab_id=10),dict(receipt,verified=False),dict(receipt,retained_window_id=2)):
   with self.assertRaises(ValueError):owned_target(before,after,bad)
  after['windows'][0]['tabs'].append({'id':12})
  with self.assertRaises(ValueError):owned_target(before,after,receipt)
 def test_broad_saved_login_cannot_borrow_existing_session_admission(self):
  key='huggingface-login-handoff-v1'
  with patch('skycom.procedures.eligible',return_value=[CATALOG[key]]):
   with self.assertRaisesRegex(ValueError,'existing_only'):
    qualify(key,{},parameters={'profile':'P','account':'a@b'})
