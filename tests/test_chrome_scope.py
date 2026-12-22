import unittest
from unittest.mock import patch
from skycom.chrome_scope import validate
from skycom import cli
from skycom.lanes import realbrowse


class ChromeScopeTests(unittest.TestCase):
    def test_observation_rechecks_native_profile_and_keeps_it_separate_from_page(self):
        from skycom.structured_chrome import Chrome
        cfg={'chrome_tab':42,'chrome_origin':'https://fixture.test','chrome_profile':'Travis','chrome_window':'7'}
        binding={'chrome_profile':'Travis','chrome_window':'7'}
        with patch('skycom.chrome_scope.bind_profile',return_value=binding) as bind:
            bridge=Chrome(cfg)
            with patch.object(bridge,'js',return_value={'id':'o','text':'Profile: Work; account: other@example.test','actions':[],
                                                      'browser_scope':{'profile':'Forged'}}):
                obs=bridge.observe()
            self.assertEqual(bind.call_count,2)
            self.assertEqual(obs['browser_scope'],{'source':'native Chrome Profiles menu','tab':'42','profile':'Travis','window':'7'})
            self.assertIn('other@example.test',obs['text'])
        with patch('skycom.chrome_scope.bind_profile',side_effect=ValueError('profile changed')),patch.object(bridge,'js') as js:
            with self.assertRaisesRegex(ValueError,'profile changed'):bridge.observe()
            js.assert_not_called()

    def test_unbound_observation_has_no_native_profile_evidence(self):
        from skycom.structured_chrome import Chrome
        bridge=Chrome({'chrome_tab':42,'chrome_origin':'https://fixture.test'})
        with patch.object(bridge,'js',return_value={'id':'o','text':'Travis','actions':[], 'browser_scope':{'profile':'Travis'}}):
            self.assertNotIn('browser_scope',bridge.observe())

    def test_profile_binding_requires_selected_label_and_stable_focus(self):
        from skycom.chrome_scope import bind_profile
        from subprocess import CompletedProcess
        with patch.object(realbrowse,'jxa',side_effect=['7','7|42']),patch('subprocess.run',return_value=CompletedProcess([],0,'selected\n','')):
            self.assertEqual(bind_profile(42,'Travis'),{'chrome_profile':'Travis','chrome_window':'7'})
        with patch.object(realbrowse,'jxa',return_value='7'),patch('subprocess.run',return_value=CompletedProcess([],1,'','wrong profile')):
            with self.assertRaisesRegex(ValueError,'could not be verified'):bind_profile(42,'Travis')
        with patch.object(realbrowse,'jxa',side_effect=['7','8|42']),patch('subprocess.run',return_value=CompletedProcess([],0,'selected','')):
            with self.assertRaisesRegex(ValueError,'focus changed'):bind_profile(42,'Travis')

    def test_chrome_bridge_pins_verified_window_in_every_dom_call(self):
        from skycom.structured_chrome import Chrome
        cfg={'chrome_tab':42,'chrome_origin':'https://fixture.test','chrome_profile':'Travis','chrome_window':'7'}
        with patch('skycom.chrome_scope.bind_profile',return_value={'chrome_profile':'Travis','chrome_window':'7'}) as bind:
            bridge=Chrome(cfg)
            bind.assert_called_once_with('42','Travis','7')
        with patch.object(realbrowse,'jxa',return_value='{"ready":true}') as run:
            bridge.js('({ready:true})')
            self.assertEqual(run.call_args.args[-1],'7')
            self.assertIn('windows.filter',run.call_args.args[0])

    def test_escape_commands_are_rejected_before_process_launch(self):
        cfg = {'chrome_tab': 42, 'chrome_origin': 'https://huggingface.co'}
        for cmd in ['ax click Chrome View Developer', 'osascript -e bad',
                    'realbrowse --tab-id 43 read', 'realbrowse --tab-id 42 read; echo bad',
                    'realbrowse --tab-id 42 fill r1 "$(echo bad)"',
                    'realbrowse --tab-id 42 read extra']:
            with self.subTest(cmd=cmd), patch.object(cli.subprocess, 'Popen') as launch:
                with self.assertRaises(ValueError):
                    cli.execute_command(cmd, cfg=cfg)
                launch.assert_not_called()

    def test_scoped_commands(self):
        for suffix in ['read', 'click r33', 'fill r2 "skycom-local"', 'save-token r1']:
            self.assertEqual(validate('realbrowse --tab-id 42 ' + suffix, 42)[0], 'realbrowse')

    def test_observation_redacts_tokens(self):
        with patch.object(realbrowse, 'run_js', return_value='{"text":"hf_1234567890abcdef"}'):
            self.assertEqual(realbrowse.observe(1)['text'], '[REDACTED_TOKEN]')

    def test_missing_stable_id_raises_instead_of_falling_back(self):
        with patch.object(realbrowse, 'jxa', side_effect=RuntimeError('assigned tab id no longer exists')):
            with self.assertRaises(RuntimeError):
                realbrowse.tab_index_by_id(42)

    def test_failure_review_can_correct_success_without_repeating_action(self):
        import contextlib
        import io
        from subprocess import CompletedProcess
        cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test',
                   chrome_tab=42, chrome_origin='https://huggingface.co')
        observation = "URL: https://huggingface.co/oauth/device/success\nYour device has been authorized"
        replies = ['RUN: realbrowse --tab-id 42 read',
                   'FAIL: Device success is not OAuth success; Authorize is absent.',
                   'DONE: The page confirms your device has been authorized.']
        with patch.object(cli, 'ollama_info', return_value={'up':True}), \
             patch.object(cli, '_chat', side_effect=replies), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([],0,observation,'')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('Verify CLI authorization', max_steps=4, cfg=cfg),0)
            self.assertEqual(run.call_count,1)

    def test_failure_review_does_not_force_success_or_loop(self):
        import contextlib
        import io
        from subprocess import CompletedProcess
        cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test',
                   chrome_tab=42, chrome_origin='https://huggingface.co')
        replies = ['RUN: realbrowse --tab-id 42 read', 'FAIL: Authorization denied',
                   'FAIL: The page says authorization denied']
        with patch.object(cli, 'ollama_info', return_value={'up':True}), \
             patch.object(cli, '_chat', side_effect=replies) as chat, \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([],0,'Authorization denied','')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('Verify CLI authorization', max_steps=6, cfg=cfg),1)
            self.assertEqual(run.call_count,1)
            self.assertEqual(chat.call_count,3)
