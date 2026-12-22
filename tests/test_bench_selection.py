import tempfile,unittest
from pathlib import Path
from skycom.bench_selection import resolve_models,duration_summary
from skycom.benchmark import write_json
class SelectionTimingTests(unittest.TestCase):
 def test_exact_alias_resolution_and_deduplication(self):
  self.assertEqual(resolve_models(['winnow,gemma-e4b','winnow']),['Winnow-12B-Q8_0','gemma-4-E4B-it-Q4_K_M'])
  self.assertEqual(resolve_models(['custom-model']),['custom-model'])
  for values in (['all','winnow'],['direct','gemma-e4b'],[' , ']):
   with self.assertRaises(ValueError):resolve_models(values)
 def test_partial_counts_startup_once_and_unknown_wall(self):
  with tempfile.TemporaryDirectory() as tmp:
   rows=[{'model':'a','status':'passed','total_seconds':2,'runtime':{'token':'same','load_seconds':5}}, {'model':'a','status':'failed','total_seconds':3,'runtime':{'token':'same','load_seconds':5}}, {'model':'a','status':'not_run'}]
   result=duration_summary(Path(tmp),{},rows)[0]
   self.assertEqual(result['trial_seconds'],5);self.assertEqual(result['startup_seconds'],5)
   self.assertFalse(result['finished']);self.assertIsNone(result['model_elapsed_seconds'])
   write_json(Path(tmp)/'timings/one.json',{'model':'a','seconds':11})
   write_json(Path(tmp)/'timings/two.json',{'model':'other','seconds':100})
   self.assertEqual(duration_summary(Path(tmp),{},rows)[0]['model_elapsed_seconds'],11)
