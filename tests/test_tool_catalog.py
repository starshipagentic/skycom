import io
import re
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from skycom import cli
from skycom.tool_catalog import audit,reference


class ToolCatalogTests(unittest.TestCase):
    def test_omitted_typing_command_is_detected(self):
        text=reference()
        self.assertTrue(audit(text)['passed'])
        broken='\n'.join(line for line in text.splitlines() if not re.match(r'\s*ax keys\b',line))
        self.assertIn('ax keys',audit(broken)['missing'])

    def test_actual_model_prompt_contains_reference_for_local_and_cloud(self):
        for route in ('local','cloud'):
            cfg={'judge':route,'use_local':'on','compute_provider':'openai-local','compute_model':'fixture','compute_endpoint':'http://127.0.0.1:1'}
            def chat(config,messages):
                self.assertTrue(audit(messages[0]['content'])['passed'])
                return 'DONE: no action requested'
            with patch.object(cli,'_chat',side_effect=chat),patch.object(cli,'openai_model_available',return_value=True),patch.object(cli,'cloud_key_set',return_value=True),redirect_stdout(io.StringIO()):
                self.assertEqual(cli.do_task('No action requested',cfg=cfg),0)

    def test_dispatch_and_parser_flags_are_exposed(self):
        from skycom.tool_catalog import help_for
        self.assertIn('--decision-model',help_for('dlaya'))
        self.assertIn('save-token',help_for('realbrowse'))
        self.assertIn('image',audit()['dispatched_verbs_checked']['pdfstamp'])
        broken=reference().replace('realbrowse --tab-id ID save-token REF','removed-command')
        self.assertFalse(audit(broken)['passed'])

    def test_production_proposer_receives_tools_with_same_schema(self):
        from skycom import self_improve
        def chat(cfg,messages):
            self.assertTrue(audit(messages[0]['content'])['passed'])
            self.assertEqual(set(cfg['response_schema']['properties']),{'hypothesis','instruction','abstain'})
            self.assertIn('fixture history',messages[1]['content'])
            return '{"hypothesis":"No change","instruction":"","abstain":true}'
        with patch.object(cli,'_chat',side_effect=chat),patch.object(self_improve,'prior_feedback',return_value=[]):
            result=self_improve.propose({'compute_model':'fixture'},[],[],'',context='fixture history')
        self.assertTrue(result['abstain'])
