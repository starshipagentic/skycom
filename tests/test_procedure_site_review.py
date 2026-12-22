import unittest
from unittest.mock import patch
from skycom.procedure_site_review import correction
from skycom import cli


class ProcedureSiteReviewTests(unittest.TestCase):
    argv=['skycom','procedure','run','huggingface-login-handoff-v1','--durable']
    def test_method_review_includes_actual_executor_limitation(self):
        def chat(cfg,messages):
            self.assertIn('does not click',messages[1]['content'])
            self.assertIn('prohibited method',messages[0]['content'])
            return '{"matches":false,"task_quote":"UI clicks"}'
        result=correction(['skycom','procedure','run','macos-appearance-light-v1'],'Use UI clicks',{},chat=chat)
        self.assertIn('No procedure executed',result)
    def test_requires_grounded_quote_and_match(self):
        for response in ('{"matches":false,"task_quote":"Payroll"}', '{"matches":true,"task_quote":"Hugging Face"}', 'invalid'):
            self.assertIsNotNone(correction(self.argv,'Open Payroll',{},chat=lambda *_:response))
        self.assertIsNone(correction(self.argv,'Open Hugging Face',{},chat=lambda *_:'{"matches":true,"task_quote":"Hugging Face"}'))

    def test_generic_discovery_needs_no_extra_model_call(self):
        self.assertIsNone(correction(['realbrowse','tabs'],'Open Payroll',{},chat=lambda *_:self.fail('unexpected model call')))

    def test_rejected_site_never_reaches_profile_or_execution(self):
        with patch('skycom.procedure_site_review.correction',return_value='wrong site'), patch('skycom.profile_binding.correction') as profile, patch('subprocess.Popen') as execute:
            result=cli.execute_command('skycom procedure run huggingface-login-handoff-v1 --durable',cfg={'_controller_task':'Open Payroll'},origin='controller')
        self.assertEqual(result.returncode,2)
        profile.assert_not_called();execute.assert_not_called()
