import json
from pathlib import Path
import tempfile
import unittest
from skycom.foundation_progress import snapshot


class FoundationProgressTests(unittest.TestCase):
    def test_all_contracts_remain_visible_without_results(self):
        with tempfile.TemporaryDirectory() as directory:
            report=snapshot(directory)
            tasks=[task for area in report['areas'] for task in area['tasks']]
            self.assertEqual(len(report['areas']),9)
            self.assertEqual(len(tasks),20)
            self.assertTrue(all(task['qualified'] is None for task in tasks))
            self.assertTrue(all(task['status']=='not_run' for task in tasks))

    def test_supplied_login_does_not_fill_saved_autofill_and_block_is_unmeasured(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            p=root/'foundation-current/qwen-console-owned-preflight/report.json';p.parent.mkdir(parents=True)
            p.write_text(json.dumps({'model':'qwen','seconds':0.1,'model_steps':0,'choose':None,'execute':None,'complete':False,'blocker':'SECRET','restored':False}))
            report=snapshot(root)
            tasks={t['id']:t for a in report['areas'] for t in a['tasks']}
            self.assertEqual(tasks['devtools.console']['status'],'blocked')
            self.assertIsNone(tasks['devtools.console']['evidence'][0]['choose'])
            self.assertEqual(tasks['login.saved']['evidence'],[])
            self.assertNotIn('SECRET',json.dumps(report))
