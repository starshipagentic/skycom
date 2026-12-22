import importlib.util,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('terminal_loop',Path(__file__).parents[1]/'scripts/terminal_learning_loop.py')
loop=importlib.util.module_from_spec(spec);spec.loader.exec_module(loop)
class LearningTests(unittest.TestCase):
 def test_native_subset_never_creates_cmux_tasks(self):
  cases=loop.selected_cases('/tmp',['ghostty','terminal'])
  self.assertEqual(len(cases),6)
  self.assertEqual({case[0] for case in cases},{'ghostty','terminal'})
 def test_next_episode_reads_accepted_instruction(self):
  import hashlib
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);p=root/'prompt-patches'/(hashlib.sha256(b'test-model').hexdigest()[:16]+'.json');p.parent.mkdir();p.write_text(json.dumps({'instruction':'Keep exact quoted arguments'}))
   with patch.object(loop,'ROOT',root):
    self.assertEqual(loop.saved_instruction('test-model'),'Keep exact quoted arguments')
    self.assertEqual(loop.saved_instruction('other'),'')
 def test_rejected_development_survives_without_holdout_leak(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);report=root/'episodes'/'001'/'report.json';report.parent.mkdir(parents=True)
   report.write_text(json.dumps({'model':'tiny','status':'finished','promoted':False,'proposal':{'instruction':'try a different strategy'},'trials':[{'stage':'candidate','task':'development','choose':False,'reason':'bad argv'},{'stage':'holdout-candidate','task':'SECRET HOLDOUT','choose':False}]}))
   with patch.object(loop,'ROOT',root):feedback=loop.prior_rejections('tiny')
   self.assertEqual(feedback[0]['development_errors'][0]['task'],'development')
   self.assertNotIn('SECRET',json.dumps(feedback))
   with patch.object(loop,'ROOT',root):self.assertEqual(loop.prior_rejections('other'),[])
 def test_same_window_case_gets_owned_fixture(self):
  case=('ghostty','new_tab',['pwd'],'exit_zero','task')
  with patch.object(loop,'execute',return_value={'complete':True,'receipt':'owned'}) as run:
   self.assertEqual(loop.fixture_for(case,'/tmp')['receipt'],'owned')
   self.assertEqual(run.call_args.args[0]['scope'],'new_window')
 def test_no_cmux_fixture(self):
  with patch.object(loop,'execute') as run:
   self.assertIsNone(loop.fixture_for(('cmux','new_tab',[],'running','task'),'/tmp'))
   run.assert_not_called()
