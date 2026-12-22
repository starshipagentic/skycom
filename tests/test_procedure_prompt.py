import contextlib
import io
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from skycom import cli, procedures
from skycom.procedure_prompt import planner_instructions, learning_summary


class ProcedurePromptTests(unittest.TestCase):
    def test_ordinary_controller_receives_full_executable_catalog(self):
        captured = []
        def answer(cfg, messages):
            captured.extend(messages)
            return 'FAIL: no desktop actions in this test'
        cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test')
        with patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=answer), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('inspect available capabilities', cfg=cfg), 1)
        system = captured[0]['content']
        for ident in procedures.EXECUTABLE:
            self.assertIn('skycom procedure run ' + ident, system)
            for limit in procedures.CATALOG[ident].get('scope_limits', []):
                self.assertIn(limit, system)
        self.assertNotIn('skycom procedure run chrome-macos-password-unlock-v1', system)

    def test_memory_uses_current_source_and_preserves_quarantine_without_secrets(self):
        from skycom.procedure_history import fingerprint
        item = procedures.CATALOG['gmail-unsent-draft-v1']
        current = fingerprint(item)
        with tempfile.TemporaryDirectory() as directory:
            for i in range(4):
                row = {'procedure': item['id'], 'version': item['version'],
                       'source_fingerprint': current if i == 3 else 'old-source',
                       'started_at_ns': i, 'status': 'passed' if i == 3 else 'executor_error',
                       'verified': i == 3, 'failure_stage': 'fill_body',
                       'private_body': 'PRIVATE_CONTENT_SENTINEL',
                       'error': 'PRIVATE_ERROR_SENTINEL', 'account': 'PRIVATE_ACCOUNT_SENTINEL'}
                Path(directory, str(i)+'.json').write_text(json.dumps(row))
            text = learning_summary(item, directory)
        summary = json.loads(text)
        self.assertTrue(summary['quarantined'])  # A later pass cannot erase quarantine.
        self.assertEqual(summary['current_source_attempts'], 1)
        self.assertEqual(summary['current_source_passes'], 1)
        self.assertEqual(summary['historical_attempts'], 4)
        self.assertEqual(summary['failure_stages'], {})
        self.assertEqual(summary['historical_failure_stages'], {'fill_body': 3})
        self.assertNotIn('PRIVATE_', text)
        self.assertNotIn(current, text)

    def test_quarantined_recipe_is_not_offered_as_executable_command(self):
        with patch('skycom.procedure_prompt.learning_summary', return_value='{"quarantined":true}'):
            prompt = planner_instructions()
        self.assertNotIn('  skycom procedure run ', prompt)
        self.assertEqual(prompt.count('This version is quarantined'), len(procedures.EXECUTABLE))
        self.assertIn('needs repair before execution', prompt)

    def test_memory_read_error_does_not_expose_exception(self):
        with patch('skycom.procedure_history.health', side_effect=OSError('PRIVATE_ERROR')):
            summary = learning_summary(procedures.CATALOG['gmail-search-v1'])
        self.assertIn('unavailable', summary)
        self.assertNotIn('PRIVATE_ERROR', summary)

    def test_ordinary_model_receives_memory_with_catalog(self):
        captured = []
        def answer(cfg, messages):
            captured.extend(messages)
            return 'FAIL: no actions'
        with patch('skycom.procedure_prompt.learning_summary', return_value='TEST_HISTORY'), \
             patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=answer), \
             contextlib.redirect_stdout(io.StringIO()):
            cli.do_task('inspect capabilities', cfg=dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test'))
        system = captured[0]['content']
        self.assertEqual(system.count('Memory: TEST_HISTORY'), len(procedures.EXECUTABLE))
        self.assertIn('Do not select quarantined versions', system)
        self.assertIn('not proof for this account', system)

    def test_catalog_changes_are_visible_without_prompt_edits(self):
        entry = dict(id='future-test', task='New capability', scope_limits=['Bounded scope'])
        with patch.dict(procedures.CATALOG, {'future-test': entry}), \
             patch.object(procedures, 'EXECUTABLE', {'future-test'}):
            prompt = planner_instructions()
        self.assertIn('skycom procedure run future-test --durable', prompt)
        self.assertIn('Bounded scope', prompt)
        self.assertNotIn('gmail-search-v1', prompt)


if __name__ == '__main__':
    unittest.main()
