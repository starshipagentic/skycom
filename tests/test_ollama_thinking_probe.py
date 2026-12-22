import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
from ollama_thinking import chat


class ThinkingProbeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(compute_provider='ollama', compute_model='fixture',
                        compute_endpoint='http://127.0.0.1:1', judge='local', use_local='on',
                        response_schema={'type': 'object'})

    def test_only_final_answer_reaches_parser(self):
        records = []
        response = {'message': {'thinking': 'private reasoning', 'content': '{"ok":true}'},
                    'done': True, 'done_reason': 'stop', 'eval_count': 42}
        with patch('skycom.cli.http_json', return_value=response) as call:
            self.assertEqual(chat(self.cfg, [], records.append), '{"ok":true}')
        body = json.loads(call.call_args.kwargs['data'])
        self.assertIs(body['think'], True)
        self.assertEqual(body['format'], self.cfg['response_schema'])
        self.assertEqual(body['options']['num_predict'], 4096)
        self.assertEqual(records[0]['thinking_characters'], len('private reasoning'))
        self.assertNotIn('private reasoning', json.dumps(records))

    def test_partial_or_empty_final_answer_is_not_a_decision(self):
        for response in ({'message': {'content': '{"ok":true}'}, 'done_reason': 'length'},
                         {'message': {'thinking': 'still reasoning', 'content': ''}}):
            records = []
            with patch('skycom.cli.http_json', return_value=response), self.assertRaises(ValueError):
                chat(self.cfg, [], records.append)
            self.assertEqual(len(records), 1)

    def test_nonlocal_or_wrong_transport_never_sends(self):
        for changes in ({'compute_endpoint': 'https://example.com'},
                        {'compute_provider': 'openai-local'}):
            with patch('skycom.cli.http_json') as request, self.assertRaises(ValueError):
                chat(dict(self.cfg, **changes), [], lambda row: None)
            request.assert_not_called()
