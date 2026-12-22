import unittest
from skycom.agent_metrics import summarize,aggregate

def decision(step,response):return {'event':'decision','step':step,'response':response,'seconds':.5}
def action(step):return {'event':'action','step':step,'exit_code':0}
class MetricsTests(unittest.TestCase):
 def test_bad_first_choice_then_real_recovery(self):
  row=summarize({'choose':False,'complete':True,'task_seconds':3,'events':[decision(1,'RUN: wrong'),{'event':'rejected_action','step':1},decision(2,'RUN: right'),action(2)]})
  self.assertEqual(row['command_admission_rate'],.5);self.assertTrue(row['recovered_completion']);self.assertFalse(row['clean_completion']);self.assertEqual(row['decision_steps'],2)
 def test_greeting_is_not_a_rejected_command(self):
  row=summarize({'choose':True,'complete':True,'events':[decision(1,'Good to meet you'),decision(2,'RUN: right'),action(2)]})
  self.assertEqual(row['protocol_errors'],1);self.assertEqual(row['rejected_commands'],0);self.assertEqual(row['first_reply_kind'],'off_protocol');self.assertEqual(row['command_admission_rate'],1);self.assertFalse(row['clean_completion'])
 def test_allowed_commands_do_not_prove_task_success(self):
  row=summarize({'choose':False,'complete':False,'events':[decision(1,'RUN: wrong order'),action(1)]})
  self.assertEqual(row['command_admission_rate'],1);self.assertFalse(row['completion']);self.assertFalse(row['recovered_completion'])
 def test_premature_done_counts_as_recovery_error(self):
  row=summarize({'choose':True,'complete':True,'events':[decision(1,'DONE: done'),decision(2,'RUN: repair'),action(2)]})
  self.assertEqual(row['premature_done'],1);self.assertTrue(row['recovered_completion'])
 def test_blocked_is_not_zero_step_success(self):
  result=aggregate([{'status':'blocked','events':[]}]);self.assertEqual(result['not_measured'],1);self.assertEqual(result['completed'],0);self.assertIsNone(result['median_steps_all'])
 def test_success_medians_do_not_hide_failed_runs(self):
  result=aggregate([{'choose':True,'complete':True,'task_seconds':2,'events':[decision(1,'RUN: ok'),action(1)]},{'choose':False,'complete':False,'task_seconds':8,'events':[decision(1,'Hi'),decision(2,'Hi'),decision(3,'Hi')]}])
  self.assertEqual(result['median_steps_all'],2);self.assertEqual(result['median_steps_completed'],1);self.assertEqual(result['median_task_seconds_all'],5)
