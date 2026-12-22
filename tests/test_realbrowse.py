import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import threading
import unittest
from unittest.mock import patch

from skycom import cli
from skycom.lanes import realbrowse


class RealBrowseRoutingTests(unittest.TestCase):
    def test_click_does_not_renumber_observed_references(self):
        with patch.object(realbrowse.sys, 'argv', ['realbrowse', '--tab', '1', 'click', 'r7']), \
             patch.object(realbrowse, 'observe', side_effect=AssertionError('references changed')), \
             patch.object(realbrowse, 'run_js', return_value='GONE'), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as result:
            realbrowse.main()
        self.assertEqual(result.exception.code, 5)

    def test_invalid_reference_never_reaches_javascript(self):
        with patch.object(realbrowse.sys, 'argv', ['realbrowse', '--tab', '1', 'click', 'invented']), \
             patch.object(realbrowse, 'run_js') as js, self.assertRaises(ValueError):
            realbrowse.main()
        js.assert_not_called()

    def test_inherited_cloud_judge_does_not_override_skycom(self):
        cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='test-local')
        with patch.dict(os.environ, {'JUDGE': 'groq', 'SKYCOM_TOOL_CONFIG': json.dumps(cfg)}), \
             patch.object(cli, '_chat', return_value='local answer') as chat, \
             patch.object(cli, 'load_cfg', side_effect=AssertionError('wrong configuration')):
            self.assertEqual(realbrowse.flash('inspect'), 'local answer')
        self.assertEqual(chat.call_args.args[0]['compute_model'], 'test-local')
        self.assertEqual(cli.model_route(chat.call_args.args[0]), 'local')

    def test_judge_failure_never_changes_route(self):
        cfg = dict(cli.DEFAULTS, compute_provider='ollama', compute_model='offline')
        with patch.dict(os.environ, {'SKYCOM_TOOL_CONFIG': json.dumps(cfg)}), \
             patch.object(cli, '_chat', side_effect=RuntimeError('unavailable')) as chat:
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                realbrowse.flash('inspect')
        self.assertEqual(chat.call_count, 1)

    def test_real_subprocess_uses_selected_local_endpoint(self):
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'choices': [{'message': {'content': 'REALBROWSE_JUDGE_OK'}}]}).encode())
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            cfg = dict(cli.DEFAULTS, compute_provider='openai-local', compute_model='selected',
                       compute_endpoint=f'http://127.0.0.1:{server.server_port}')
            with patch.dict(os.environ, {'JUDGE': 'groq'}):
                result = cli.execute_command('realbrowse judge-health', cfg=cfg)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('configured Skycom route', result.stdout)
            self.assertEqual(len(requests), 1)
            self.assertEqual(requests[0]['model'], 'selected')
            self.assertEqual(result.args[2], 'skycom.tools')
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_deterministic_read_needs_no_model_or_registry(self):
        observation = {'url': 'https://example.test', 'title': 'Fixture', 'text': 'Saved', 'actions': []}
        with patch.object(realbrowse.sys, 'argv', ['realbrowse', '--tab', '1', 'read']), \
             patch.object(realbrowse, 'observe', return_value=observation), \
             patch.object(realbrowse, 'flash', side_effect=AssertionError('unexpected judge')), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as result:
            realbrowse.main()
        self.assertIsNone(result.exception.code)
