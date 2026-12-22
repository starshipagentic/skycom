import contextlib,io,unittest
from unittest.mock import patch
from skycom.procedures import main

class AdministrativeBindingsTests(unittest.TestCase):
 def test_handoff_binding_preserved_by_every_administrative_entrypoint(self):
  key='huggingface-login-handoff-v1';params={'profile':'Travis','account':'owner@example.test','existing_only':True}
  flags=['--profile-label','Travis','--account','owner@example.test','--existing-only']
  for command,module,result,extra in (
   ('qualify','skycom.procedure_qualification.qualify',{'status':'qualified'},[]),
   ('status','skycom.procedure_qualification.status',{'qualified':True},[]),
   ('promote','skycom.procedure_promotion.promote',{'promoted':True},['--review-file','/private/review.json'])):
   with self.subTest(command=command),patch(module,return_value=result) as fn,contextlib.redirect_stdout(io.StringIO()):
    main([command,key]+flags+extra)
    self.assertEqual(fn.call_args.kwargs['parameters'],params)
  with patch('skycom.procedure_maintenance.maintain',return_value={'status':'healthy'}) as fn,contextlib.redirect_stdout(io.StringIO()):
   main(['maintain','--allow',key]+flags)
   self.assertEqual(fn.call_args.kwargs['parameters'],{key:params})
