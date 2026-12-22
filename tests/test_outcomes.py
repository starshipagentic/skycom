import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import cli, outcomes


class OutcomeTests(unittest.TestCase):
    def test_invalid_or_empty_contract_is_rejected(self):
        for spec in [{'checks':[]}, {'checks':[{'kind':'shell','command':'true'}]},
                     {'checks':[{'kind':'browser','url':'x','selector':'#x','text':'x','value':'x'}]},
                     {'checks':[{'kind':'pdf','path':'x','fields':{}}]}]:
            with self.assertRaises(ValueError):outcomes.validate(spec)

    def test_pdf_path_is_relative_to_contract(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'expected.json'
            path.write_text(json.dumps({'checks':[{'kind':'pdf','path':'result.pdf','fields':{'name':'Ada'}}]}))
            self.assertEqual(outcomes.load(path)['checks'][0]['path'],str((Path(folder)/'result.pdf').resolve()))

    def test_done_cannot_bypass_failed_check_and_expectations_are_frozen(self):
        spec={'checks':[{'kind':'pdf','path':'result.pdf','fields':{'name':'Ada'}}]}
        def answer(*args):
            spec['checks'][0]['fields']['name']='Other'
            return 'DONE: filled'
        with patch.object(cli,'model_route',return_value='local'), patch.object(cli,'ollama_info',return_value={'up':True}), \
             patch.object(cli,'_chat',side_effect=answer), patch.object(outcomes,'verify',return_value={'passed':False}) as verify, \
             contextlib.redirect_stdout(io.StringIO()):
            code=cli.do_task('fill',max_steps=2,cfg=cli.DEFAULTS,expectations=spec)
        self.assertEqual(code,1)
        self.assertEqual(verify.call_count,2)
        self.assertEqual(verify.call_args.args[0]['checks'][0]['fields']['name'],'Ada')

    def test_failed_worker_cannot_report_success(self):
        import subprocess
        with patch.object(outcomes.subprocess,'run',side_effect=subprocess.TimeoutExpired('worker',30)):
            self.assertFalse(outcomes.verify({'checks':[]})['passed'])

    def test_cli_parses_contract_before_model(self):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/'empty.json';path.write_text('{"checks":[]}')
            with patch.object(cli,'load_cfg',return_value={}),patch.object(cli,'do_task') as run,contextlib.redirect_stderr(io.StringIO()),self.assertRaises(SystemExit):
                cli.task_main(['--expect',str(path),'fill'])
            run.assert_not_called()
