import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from skycom import cli
from skycom.self_improve import cases,stats,system,correct,active_patch


class ImprovementTests(unittest.TestCase):
    def test_paired_evidence_distinguishes_improvement_from_ties(self):
        pairs=[{'baseline':{'passed':False},'candidate':{'passed':True}} for _ in range(5)]
        self.assertLess(stats(pairs)['paired_one_sided_p'],.05)
        self.assertGreater(stats(pairs[:4])['paired_one_sided_p'],.05)
        self.assertEqual(stats([{'baseline':{'passed':True},'candidate':{'passed':True}}])['paired_one_sided_p'],1)

    def test_sealed_numeric_instances_and_strict_commands(self):
        a,b=cases(417),cases(1000420)
        self.assertFalse({x['goal'] for x in a}&{x['goal'] for x in b})
        self.assertTrue(correct('RUN: ax key Calculator 53',a[0]))
        self.assertFalse(correct('RUN: ax keys Calculator 53',a[0]))
        self.assertFalse(correct('DONE: result '+a[5]['answer']+' is incorrect',a[5]))

    def test_experiment_prompt_matches_production(self):
        cfg={'judge':'local','use_local':'on','compute_provider':'openai-local','compute_model':'fixture','compute_endpoint':'http://127.0.0.1:1','improvement_patch':'Tested instruction fixture'}
        task='Calculator 2+3'
        expected=system(cfg,task,cfg['improvement_patch'])
        def chat(config,messages):
            self.assertEqual(messages[0]['content'],expected)
            return 'FAIL: fixture stop'
        with patch.object(cli,'_chat',side_effect=chat),patch.object(cli,'openai_model_available',return_value=True),redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task(task,cfg=cfg),1)

    def test_explicit_empty_baseline_does_not_load_champion(self):
        self.assertEqual(active_patch({'improvement_patch':''}),'')

    def test_sequential_holdout_threshold_ignores_unused_sets(self):
        import tempfile
        from pathlib import Path
        from skycom import self_improve as engine
        with tempfile.TemporaryDirectory() as tmp,patch.object(engine,'ROOT',Path(tmp)):
            self.assertEqual(engine.holdout_alpha(),.025)
            engine.write(Path(tmp)/'episodes/a/report.json',{'status':'rejected','development':{'n':12}})
            self.assertEqual(engine.holdout_alpha(),.025)
            engine.write(Path(tmp)/'episodes/b/report.json',{'holdout':{'n':12}})
            self.assertAlmostEqual(engine.holdout_alpha(),.05/6)

    def test_promotion_requires_holdout_and_live_gates(self):
        import tempfile
        from pathlib import Path
        from contextlib import nullcontext,ExitStack
        from skycom import self_improve as engine
        from skycom import calculator_bench
        cfg={'judge':'local','use_local':'on','compute_provider':'openai-local','compute_model':'fixture','compute_endpoint':'http://127.0.0.1:1'}
        pairs=[{'baseline':{'passed':i>=6},'candidate':{'passed':True}} for i in range(12)]
        proposal={'instruction':'Use documented named controls.','hypothesis':'Fixture test','prior_feedback_count':0,'abstain':False}
        for live,pass_live,expected in ((False,True,'pending_live'),(True,False,'rejected'),(True,True,'promoted'),(True,True,'error')):
            with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
                stack.enter_context(patch.object(engine,'ROOT',Path(tmp)))
                stack.enter_context(patch.object(engine,'fingerprint',return_value='fixed-source'))
                stack.enter_context(patch.object(cli,'load_cfg',return_value=cfg))
                stack.enter_context(patch('skycom.desktop_lease.acquire',return_value=nullcontext()))
                stack.enter_context(patch.object(engine,'decision',return_value={'passed':True,'response':'fixture'}))
                stack.enter_context(patch.object(engine,'propose',return_value=proposal))
                stack.enter_context(patch.object(engine,'paired',return_value=pairs))
                trial={'choose':pass_live,'execute':pass_live,'complete':pass_live,'passed':pass_live,'seconds':1}
                runner=stack.enter_context(patch.object(calculator_bench,'run',return_value=[trial]))
                if expected=='error':
                    original=engine.write
                    def failed_install(path,value):
                        if path.parent.name=='champions':raise OSError('fixture disk write failure')
                        return original(path,value)
                    stack.enter_context(patch.object(engine,'write',side_effect=failed_install))
                with redirect_stdout(io.StringIO()):report=engine.episode('fixture',417,live=live)
                self.assertEqual(report['status'],expected)
                self.assertEqual(bool(engine.active_patch(cfg)),expected=='promoted')
                if not live:runner.assert_not_called()
                if expected=='promoted':
                    with patch.object(engine,'fingerprint',return_value='changed-source'):
                        self.assertEqual(engine.active_patch(cfg),'')
