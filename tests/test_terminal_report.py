import json,tempfile,unittest
from pathlib import Path
from skycom.terminal_report import snapshot, everyday_results, gmail_results, install_results, cli_login_results, default_support

class TerminalReportTests(unittest.TestCase):
 def test_default_comparison_does_not_mix_login_variants(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory)
   for variant,complete in [('redirect-chain',True),('replace-username',False)]:
    run=root/'login-capability'/('cli-private-'+variant)
    journal=run/'state/tasks/task/events.jsonl';journal.parent.mkdir(parents=True)
    journal.write_text(json.dumps({'cfg':{'compute_model':'actual-model'}})+'\n')
    (run/'report.json').write_text(json.dumps({'variant':variant,'seconds':1,'model_decisions':2,'metrics':{'complete':complete}}))
   rows=cli_login_results(root/'login-capability')
   self.assertEqual({r['variant'] for r in rows},{'redirect-chain','replace-username'})
   group=default_support(root)['groups'][0]['models'][0]
   self.assertEqual((group['trials'],group['completed']),(1,1))
 def test_cli_login_uses_journal_identity_and_hides_private_details(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);run=root/'cli-private-1';journal=run/'state/tasks/task/events.jsonl';journal.parent.mkdir(parents=True)
   journal.write_text(json.dumps({'cfg':{'compute_model':'actual-model','secret':'PRIVATE'}})+'\n')
   (run/'report.json').write_text(json.dumps({'seconds':1,'model_decisions':2,'metrics':{'complete':True},'secret_found_in_artifacts':False,'task':'PRIVATE'}))
   row=cli_login_results(root)[0]
   self.assertEqual(row['model'],'actual-model');self.assertTrue(row['complete'])
   self.assertNotIn('PRIVATE',json.dumps(row))
 def test_install_projection_excludes_commands_and_requires_cleanup(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);path=root/'qwen-install-owned-1'/'report.json';path.parent.mkdir()
   path.write_text(json.dumps({'model':'test','seconds':4,'model_steps':2,'commands':[{'argv':['PRIVATE']}],'choose':True,'execute':True,'complete':False,'owned_copy_cleanup':['error']}))
   row=install_results(root)[0]
   self.assertTrue(row['execute']);self.assertFalse(row['complete']);self.assertFalse(row['cleanup_verified'])
   self.assertNotIn('PRIVATE',json.dumps(row))
 def test_gmail_projection_keeps_execution_and_controller_completion_separate(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);path=root/'qwen-gmail-test'/'report.json';path.parent.mkdir()
   path.write_text(json.dumps({'model':'test','passed':False,'draft_included':True,'single_sequence_selected':False,'private_diagnostics_directory':'SECRET','query':'SECRET',
                              'receipts':[{'procedure':'gmail-unsent-draft-v1','verified':True,'checks':dict.fromkeys(('saved_content_verified','recipient_empty','composer_closed','draft_left_unsent'),True)}]}))
   row=gmail_results(root)[0]
   self.assertTrue(row['execute']);self.assertTrue(row['draft_verified']);self.assertFalse(row['complete'])
   self.assertNotIn('SECRET',json.dumps(row))
 def test_matched_state_does_not_hide_method_failure(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory); path=root/'candidate'/'result.json';path.parent.mkdir()
   path.write_text(json.dumps({'case':'appearance-ui','model':'test','status':'failed','exit_code':0,'outcome_matches':True,'task':'PRIVATE','events':[{'kind':'command','command':'PRIVATE'}],'candidate':{'instruction':'PRIVATE'}}))
   rows=everyday_results(root)
   self.assertTrue(rows[0]['controller_completed'])
   self.assertTrue(rows[0]['outcome_matches'])
   self.assertEqual(rows[0]['status'],'failed')
   self.assertNotIn('PRIVATE',json.dumps(rows))
 def test_separates_stages_and_omits_commands(self):
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory)/'episodes'/'001'/'report.json';path.parent.mkdir(parents=True)
   path.write_text(json.dumps({'model':'tiny','status':'finished','trials':[{'stage':'baseline','expected':{'app':'ghostty'},'choose':True,'execute':False,'complete':False,'task':'SECRET','selection':{'plan':{'argv':['SECRET']}}},{'stage':'candidate','expected':{'app':'ghostty'},'choose':True,'execute':True,'complete':True}]}))
   result=snapshot(directory)
   self.assertNotIn('SECRET',json.dumps(result))
   self.assertEqual([r['complete'] for r in result['runs'][0]['stages']],[0,1])
