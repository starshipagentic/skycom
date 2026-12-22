import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.calculator_contract import contract_for,retain,memory_path


class CalculatorContractTests(unittest.TestCase):
    def test_scope_and_reject_global_clicks(self):
        c=contract_for('Calculator: 123 + 456')
        self.assertEqual(c.expected,'579')
        for cmd in ('axmouse click 400 300','axlocate 579','ax keys Terminal 123','ax keys Calculator "123"; echo hi','ax key Calculator 48'):
            self.assertFalse(c.allowed(cmd),cmd)
        for cmd in ('ax keys Calculator "123+456="','ax key Calculator 53','ax copy Calculator'):
            self.assertTrue(c.allowed(cmd),cmd)
        self.assertIsNone(contract_for('Open Calculator'))
        self.assertIsNone(contract_for('Calculator 1+2 and 3+4'))

    def test_false_success_not_accepted(self):
        c=contract_for('Calculator 123+456')
        with patch('skycom.calculator_contract.read_display',return_value='0'):
            self.assertFalse(c.verify()['passed'])
        with patch('skycom.calculator_contract.read_display',return_value='579'):
            self.assertTrue(c.verify()['passed'])
        with patch('skycom.calculator_contract.read_display',side_effect=ValueError('No app')):
            self.assertFalse(c.verify()['passed'])

    def test_retention_retrieval_and_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(Path,'home',return_value=Path(tmp)):
            cfg={'compute_model':'test'}
            c=contract_for('Calculator 2+3')
            retain(cfg,'one',True);c.instructions(cfg);self.assertFalse(c.memory_used)
            retain(cfg,'two',True);c.instructions(cfg);self.assertTrue(c.memory_used)
            retain(cfg,'three',False);retain(cfg,'four',False)
            c=contract_for('Calculator 4+5');c.instructions(cfg);self.assertFalse(c.memory_used)
            self.assertEqual(len(json.loads(memory_path(cfg).read_text())['history']),4)

    def test_completion_requires_clear_and_real_input(self):
        c=contract_for('Calculator 2+3')
        with patch('skycom.calculator_contract.read_display',return_value='5'):
            self.assertFalse(c.finished([]))
            base=[{'command':'ax key Calculator 53','exit_code':0,'output':'Calculator display (independent AX): 0.5'}, {'command':'ax keys Calculator "2+3="','exit_code':0,'output':'typed'}]
            self.assertFalse(c.finished(base))
            base[0]['output']='Calculator display (independent AX): 0'
            self.assertTrue(c.finished(base))
            base[1]['command']='ax keys Calculator "1+4="'
            self.assertFalse(c.finished(base))
        self.assertIsNone(contract_for('Calculator 2+3 then save a file'))

    def test_model_done_cannot_skip_actions_even_if_answer_already_visible(self):
        from skycom import cli
        from contextlib import redirect_stdout
        import io
        cfg={'compute_provider':'openai-local','compute_model':'test','compute_endpoint':'http://127.0.0.1:1','judge':'local','use_local':'on'}
        with patch.object(cli,'openai_model_available',return_value=True),patch.object(cli,'_chat',return_value='DONE: result 5'),patch('skycom.calculator_contract.read_display',return_value='5'),redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('Calculator 2+3',max_steps=1,cfg=cfg),1)

    def test_standard_benchmark_dispatch_retains_three_verdicts(self):
        from skycom.bench_cases import main
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'input.json'
            path.write_text(json.dumps({'case':'calculator','model':'fixture','endpoint':'http://127.0.0.1:1','directory':tmp}))
            trial={'passed':True,'choose':True,'execute':True,'complete':True,'events':[{'event':'decision','seconds':.1}]}
            with patch('skycom.calculator_bench.run',return_value=[trial]) as runner:
                main(str(path))
            result=json.loads((Path(tmp)/'result.json').read_text())
            self.assertTrue(all(result[k] for k in ('verified','choose','execute','complete')))
            self.assertEqual(result['controller'],'local-generative')
            self.assertEqual(runner.call_args.kwargs['cfg_override']['compute_model'],'fixture')
