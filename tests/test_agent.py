import contextlib
import io
import unittest
from unittest.mock import patch
from skycom import cli


class AgentTests(unittest.TestCase):
    def test_explicit_local_thinking_setting_reaches_runtime(self):
        import json
        base = dict(cli.DEFAULTS, compute_provider='openai-local', compute_model='test')
        for setting in (False, True, None):
            cfg = dict(base)
            if setting is not None:
                cfg['enable_thinking'] = setting
            with patch.object(cli, 'http_json', return_value={'choices': [{'message': {'content': 'DONE: tested'}}]}) as request:
                self.assertEqual(cli._chat_once(cfg, []), 'DONE: tested')
            payload = json.loads(request.call_args.kwargs['data'])
            if setting is None:
                self.assertNotIn('chat_template_kwargs', payload)
            else:
                self.assertIs(payload['chat_template_kwargs']['enable_thinking'], setting)

    def setUp(self):
        self.cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test')

    def run_task(self, responses, steps=2, task='inspect a scratch file'):
        with patch.object(cli, 'load_cfg', return_value=self.cfg), \
             patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=responses), \
             patch.object(cli.subprocess, 'run') as run, \
             contextlib.redirect_stdout(io.StringIO()):
            result = cli.do_task(task, max_steps=steps)
            return result, run.call_count

    def test_browser_contract_supplies_bounded_initial_observation(self):
        from skycom import browser
        checks = {'checks': [dict(kind='browser', url='https://fixture.invalid/',
                                  selector='#saved', text='saved')]}
        for observation in ({'ok': True, 'result': {'url': 'https://fixture.invalid/',
                             'snapshot': 'x' * 20000 + 'FINAL'}}, OSError('offline')):
            captured = []
            def answer(cfg, messages):
                captured.extend(messages)
                return 'FAIL: test stops before action'
            with self.subTest(observation=type(observation).__name__), \
                 patch.object(cli, 'ollama_info', return_value={'up': True}), \
                 patch.object(browser, 'request', side_effect=[observation]) as read, \
                 patch.object(cli, '_chat', side_effect=answer), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.do_task('look up receipt', cfg=self.cfg, expectations=checks), 1)
                read.assert_called_once_with(['read'], timeout=3)
            self.assertEqual(captured[1]['content'], 'look up receipt')
            self.assertIn('Required outcome checks', captured[2]['content'])
            self.assertTrue(captured[3]['content'].startswith('OUTPUT:'))
            self.assertLess(len(captured[3]['content']), 16500)
            self.assertIn('offline' if isinstance(observation, Exception) else 'FINAL', captured[3]['content'])

    def test_undeclared_browser_is_not_read_for_other_tasks(self):
        from skycom import browser
        with patch.object(browser, 'request') as read:
            self.run_task(['FAIL: no action'])
            read.assert_not_called()

    def test_repeated_failure_stops_before_third_execution(self):
        from subprocess import CompletedProcess, TimeoutExpired
        for failure in (CompletedProcess([], 1, '', 'missing control'), TimeoutExpired('x', 1)):
            captured = []
            def answer(cfg, messages):
                captured.append([dict(m) for m in messages])
                return 'RUN: false'
            with self.subTest(failure=type(failure).__name__), \
                 patch.object(cli, 'ollama_info', return_value={'up': True}), \
                 patch.object(cli, '_chat', side_effect=answer), \
                 patch.object(cli, 'execute_command', side_effect=[failure, failure]) as execute, \
                 contextlib.redirect_stdout(io.StringIO()) as log:
                self.assertEqual(cli.do_task('test repeat', cfg=self.cfg, max_steps=12), 1)
                self.assertEqual(execute.call_count, 2)
                self.assertEqual(len(captured), 3)
                self.assertIn('failed twice', captured[-1][-1]['content'])
                self.assertIn('not executed', log.getvalue())

    def test_failed_repeat_can_recover_or_change_approach(self):
        from subprocess import CompletedProcess
        bad = CompletedProcess([], 1, '', 'not ready')
        good = CompletedProcess([], 0, 'ready', '')
        for replies, results in [(['RUN: inspect', 'RUN: inspect', 'DONE: ready'], [bad, good]),
                                 (['RUN: inspect', 'RUN: inspect', 'RUN: corrected', 'DONE: ready'],
                                  [bad, bad, good])]:
            with self.subTest(replies=replies), \
                 patch.object(cli, 'ollama_info', return_value={'up': True}), \
                 patch.object(cli, '_chat', side_effect=replies), \
                 patch.object(cli, 'execute_command', side_effect=results) as execute, \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.do_task('test recovery', cfg=self.cfg, max_steps=5), 0)
                self.assertEqual(execute.call_count, len(results))

    def test_routes_are_explicit(self):
        self.assertEqual(cli.model_route(self.cfg), 'local')
        self.assertEqual(cli.model_route(dict(self.cfg, judge='cloud')), 'cloud')
        self.assertEqual(cli.model_route(dict(self.cfg, use_local='off')), 'cloud')
        for cfg in [cli.DEFAULTS, dict(self.cfg, judge='off')]:
            with self.assertRaises(ValueError):
                cli.model_route(cfg)

    def test_malformed_responses_never_execute(self):
        for response in ['', 'all done', 'RUN: echo ok\nRUN: echo other', 'Here:\nRUN: echo ok']:
            with self.subTest(response=response):
                code, calls = self.run_task([response, response])
                self.assertEqual(code, 1)
                self.assertEqual(calls, 0)

    def test_transport_failure_is_failure(self):
        self.assertEqual(self.run_task([RuntimeError('offline')]), (1, 0))

    def test_valid_answer(self):
        self.assertEqual(self.run_task(['DONE: no action needed']), (0, 0))

    def test_empty_task(self):
        self.assertEqual(self.run_task([], task=''), (1, 0))

    def test_catastrophic_noninteractive_input_is_blocked(self):
        with patch.object(cli.sys.stdin, 'isatty', return_value=False):
            self.assertEqual(self.run_task(['RUN: rm -rf /tmp/example']), (1, 0))

    def test_local_transport_failure_does_not_switch_to_cloud(self):
        with patch.object(cli, 'http_json', return_value=None), \
             patch.object(cli.subprocess, 'run') as run:
            with self.assertRaises(RuntimeError):
                cli._chat(self.cfg, [])
            run.assert_not_called()

    def test_successful_command_is_not_task_completion(self):
        from subprocess import CompletedProcess
        with patch.object(cli, 'load_cfg', return_value=self.cfg), \
             patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', return_value='RUN: printf inspected'), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([], 0, 'inspected', '')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('inspect', max_steps=1), 1)

    def test_model_name_prefix_is_not_installed_model(self):
        live = {'ollama': {'cli': True, 'up': True, 'models': ['test-other:latest']}}
        with patch.object(cli, 'LIVE', live):
            self.assertFalse(cli.compute_health(self.cfg)[0])
        live['ollama']['models'] = ['test:latest']
        with patch.object(cli, 'LIVE', live):
            self.assertTrue(cli.compute_health(self.cfg)[0])

    def test_doctor_fails_when_installed_model_cannot_answer(self):
        with patch.object(cli, 'load_cfg', return_value=self.cfg), \
             patch.object(cli, 'ollama_info', return_value={'cli': True, 'up': True, 'models': ['test']}), \
             patch.object(cli, 'cloud_key_set', return_value=False), \
             patch.object(cli, '_sys_stats', return_value={}), \
             patch.object(cli, '_chat', side_effect=RuntimeError('inference failed')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.doctor(), 1)

    def test_local_generation_is_bounded_to_one_action(self):
        import json
        with patch.object(cli, 'http_json', return_value={'message': {'content': 'DONE: ready'}}) as call:
            self.assertEqual(cli._chat(self.cfg, []), 'DONE: ready')
            body = json.loads(call.call_args.kwargs['data'])
            self.assertEqual(body['options']['stop'], ['\n'])
            self.assertEqual(body['options']['temperature'], 0)
            self.assertEqual(body['options']['num_predict'], 512)
            self.assertFalse(body['think'])
            self.assertEqual(body['options']['num_ctx'], 8192)

    def test_administrator_timeout_cannot_be_reported_as_success(self):
        # Reproduce the reported legacy failure without opening an auth prompt.
        from subprocess import TimeoutExpired
        replies=['RUN: /usr/bin/osascript /tmp/owned-admin-test.applescript',
                 'DONE: The administrator operation succeeded']
        with patch.object(cli, 'ollama_info', return_value={'up':True}), \
             patch.object(cli, '_chat', side_effect=replies), \
             patch.object(cli, 'execute_command', side_effect=TimeoutExpired('osascript',120)) as execute, \
             contextlib.redirect_stdout(io.StringIO()) as log:
            result=cli.do_task('Run the authorized operation and verify its result',cfg=self.cfg,max_steps=2)
        self.assertEqual(result,1)
        self.assertEqual(execute.call_count,1)
        self.assertIn('Task ended after a failed command',log.getvalue())
        self.assertNotIn('✓ DONE',log.getvalue())

    def test_command_timeout_is_bounded(self):
        import subprocess
        import time
        started = time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            cli.execute_command("sleep 30", timeout=.1)
        self.assertLess(time.monotonic() - started, 2)

    def test_real_command_exit_and_output(self):
        result = cli.execute_command("printf observed; exit 7")
        self.assertEqual(result.returncode, 7)
        self.assertEqual(result.stdout, 'observed')

    def test_per_task_model_override_does_not_save_config(self):
        with patch.object(cli, 'load_cfg', return_value=dict(cli.DEFAULTS)), \
             patch.object(cli, 'save_cfg') as save, \
             patch.object(cli, 'do_task', return_value=0) as run:
            self.assertEqual(cli.task_main(['--model', 'gemma4:e4b', '--steps', '8', 'inspect page']), 0)
            self.assertEqual(run.call_args.kwargs['cfg']['compute_model'], 'gemma4:e4b')
            self.assertEqual(run.call_args.kwargs['cfg']['judge'], 'local')
            self.assertEqual(run.call_args.kwargs['max_steps'], 8)
            save.assert_not_called()

    def test_browser_action_requires_separate_read(self):
        from subprocess import CompletedProcess
        replies = ['RUN: skycom browser click Save', 'DONE: saved',
                   'RUN: skycom browser read', 'DONE: saved']
        with patch.object(cli, 'load_cfg', return_value=self.cfg), \
             patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=replies), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([], 0, 'observed', '')) as run, \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('save', max_steps=4), 0)
            self.assertEqual(run.call_count, 2)

    def test_negative_completion_check_prevents_success(self):
        from subprocess import CompletedProcess
        cfg = dict(self.cfg, decision_endpoint='http://localhost:1234')
        with patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=['RUN: skycom browser read', 'DONE: saved']), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([], 0, 'unsaved', '')), \
             patch('skycom.decision.completion', return_value={'choice':'incomplete', 'probabilities':{'complete':.01,'incomplete':.98,'uncertain':.01}}), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('save', max_steps=2, cfg=cfg), 1)

    def test_model_receives_controls_below_long_page_text(self):
        from subprocess import CompletedProcess
        output = 'Reference material. ' * 220 + '\nbutton "Store delivery"; status: Saved Jo'
        calls = []
        def answer(cfg, messages):
            calls.append(messages[-1]['content'])
            return 'RUN: skycom browser read' if len(calls) == 1 else 'DONE: Saved Jo'
        with patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=answer), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([], 0, output, '')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('inspect saved delivery', cfg=self.cfg), 0)
        self.assertIn('button "Store delivery"; status: Saved Jo', calls[-1])

    def test_explicit_failure_is_failure(self):
        self.assertEqual(self.run_task(['FAIL: Cannot reach the app']), (1, 0))

    def test_done_after_failed_command_is_not_success(self):
        from subprocess import CompletedProcess
        with patch.object(cli, 'ollama_info', return_value={'up': True}), \
             patch.object(cli, '_chat', side_effect=['RUN: pdffill fields missing.pdf', 'DONE: File not found']), \
             patch.object(cli, 'execute_command', return_value=CompletedProcess([], 1, '', 'File not found')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('inspect', cfg=self.cfg), 1)

    def test_openai_local_stays_local_and_uses_bounded_chat(self):
        import json
        cfg=dict(self.cfg, compute_provider='openai-local', compute_endpoint='http://localhost:18092')
        with patch.object(cli, 'http_json', return_value={'choices':[{'message':{'content':'DONE: ready'}}]}) as call, \
             patch.object(cli.subprocess, 'run') as shell:
            self.assertEqual(cli._chat(cfg, []), 'DONE: ready')
            self.assertEqual(call.call_args.args[0], 'http://localhost:18092/v1/chat/completions')
            self.assertEqual(json.loads(call.call_args.kwargs['data'])['max_tokens'], 512)
            shell.assert_not_called()

    def test_openai_health_requires_selected_model(self):
        with patch.object(cli, 'http_json', return_value={'data':[{'id':'other'}]}):
            self.assertFalse(cli.openai_model_available(self.cfg))
        with patch.object(cli, 'http_json', return_value={'data':[{'id':'test'}]}):
            self.assertTrue(cli.openai_model_available(self.cfg))

    def test_schema_requests_do_not_truncate_multiline_json(self):
        import json
        schema={'type':'object','properties':{'field':{'enum':['text']}}}
        for provider in ('openai-local','ollama'):
            cfg=dict(self.cfg,compute_provider=provider,response_schema=schema)
            reply='{\n"field":"text"\n}'
            response={'choices':[{'message':{'content':reply}}]} if provider=='openai-local' else {'message':{'content':reply}}
            with patch.object(cli,'http_json',return_value=response) as call:
                self.assertEqual(cli._chat_once(cfg,[]),reply)
                payload=json.loads(call.call_args.kwargs['data'])
                if provider=='openai-local':
                    self.assertEqual(payload['response_format']['json_schema']['schema'],schema)
                    self.assertNotIn('stop',payload)
                else:
                    self.assertEqual(payload['format'],schema)
                    self.assertNotIn('stop',payload['options'])


if __name__ == '__main__':
    unittest.main()
