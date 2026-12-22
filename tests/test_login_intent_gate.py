import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from skycom.procedures import CATALOG,select

class LoginIntentGateTests(unittest.TestCase):
 def test_classified_outcome_cannot_cross_bound_credential_policy(self):
  test='huggingface-saved-login-check-v1';keep='huggingface-login-handoff-v1'
  for intent,existing,expected in [('existing-only',True,keep),('existing-only',False,None),('usable-session',False,keep),('usable-session',True,None),('test-restore',False,test),('fresh-retain',False,None),('unsupported',False,None),('none',False,None)]:
   with self.subTest(intent=intent,existing=existing),tempfile.TemporaryDirectory() as root:
    calls=[]
    def decide(rows,goal,**kw):
     calls.append(rows)
     return 'CLICK:'+intent if len(calls)==1 else 'CLICK:'+expected
    params={test:{'profile':'P','account':'a@b'},keep:{'profile':'P','account':'a@b','existing_only':existing}}
    result=select(dict.fromkeys(CATALOG[keep]['requires'],True),SimpleNamespace(select=decide),'Prepared request',allowed_ids=[test,keep],parameters=params,root=Path(root))
    self.assertEqual(result['id'] if result else None,expected)
    if expected is None:self.assertEqual(len(calls),1)
    else:self.assertEqual([r['node'] for r in calls[-1]],[expected,'none'])
