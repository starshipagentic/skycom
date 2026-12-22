import io
import json
import unittest
import urllib.error
from unittest.mock import patch
from skycom import cli


class ContextRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.cfg=dict(cli.DEFAULTS,compute_provider='openai-local',compute_model='test',compute_endpoint='http://localhost:1')

    def test_only_observations_shrink_and_keep_their_end(self):
        messages=[{'role':'system','content':'Never invent observations'},
                  {'role':'user','content':'Save every requested field'},
                  {'role':'user','content':'Required outcome checks: fixed'},
                  {'role':'assistant','content':'RUN: inspect'},
                  {'role':'user','content':'OUTPUT:\n'+'noise '*10000+'\nFINAL STATUS: NOT SAVED'}]
        anchors=[dict(m) for m in messages[:4]]
        with patch.object(cli,'_chat_once',side_effect=[cli.ContextWindowError('too large'),'RUN: inspect narrower']) as call:
            self.assertEqual(cli._chat(self.cfg,messages),'RUN: inspect narrower')
        self.assertEqual(call.call_count,2)
        self.assertEqual(messages[:4],anchors)
        self.assertLess(len(messages[-1]['content']),31000)
        self.assertTrue(messages[-1]['content'].endswith('FINAL STATUS: NOT SAVED'))
        self.assertIn('middle omitted',messages[-1]['content'])

    def test_large_task_is_not_silently_cut_to_fit(self):
        messages=[{'role':'system','content':'instructions'},{'role':'user','content':'long task '*10000}]
        original=[dict(m) for m in messages]
        with patch.object(cli,'_chat_once',side_effect=cli.ContextWindowError('too large')) as call:
            with self.assertRaisesRegex(RuntimeError,'cannot fit the task'):
                cli._chat(self.cfg,messages)
        self.assertEqual(call.call_count,1)
        self.assertEqual(messages,original)

    def test_repeated_context_rejections_have_a_retry_limit(self):
        messages=[{'role':'system','content':'instructions'},{'role':'user','content':'task'},
                  {'role':'user','content':'OUTPUT:\n'+'x'*100000}]
        with patch.object(cli,'_chat_once',side_effect=cli.ContextWindowError('too large')) as call:
            with self.assertRaisesRegex(RuntimeError,'still too small'):
                cli._chat(self.cfg,messages)
        self.assertEqual(call.call_count,4)

    def test_other_failures_never_retry_or_change_route(self):
        with patch.object(cli,'_chat_once',side_effect=RuntimeError('offline')) as call:
            with self.assertRaisesRegex(RuntimeError,'offline'):
                cli._chat(self.cfg,[])
        self.assertEqual(call.call_count,1)

    def test_structured_context_error_is_distinct_from_other_http_errors(self):
        for key, value in (('type','exceed_context_size_error'),('code','context_length_exceeded')):
            error=urllib.error.HTTPError('http://localhost:1',400,'Bad Request',{},io.BytesIO(json.dumps({'error':{key:value}}).encode()))
            with patch.object(cli.urllib.request,'urlopen',side_effect=error):
                with self.assertRaises(cli.ContextWindowError):cli.http_json('http://localhost:1',strict=True)
        error=urllib.error.HTTPError('http://localhost:1',503,'Unavailable',{},io.BytesIO(b'sensitive body must not be echoed'))
        with patch.object(cli.urllib.request,'urlopen',side_effect=error):
            with self.assertRaisesRegex(RuntimeError,'HTTP 503') as result:cli.http_json('http://localhost:1',strict=True)
        self.assertNotIn('sensitive',str(result.exception))

    def test_nonobject_http_error_body_still_reports_status(self):
        error=urllib.error.HTTPError('http://localhost:1',400,'Bad Request',{},io.BytesIO(b'[]'))
        with patch.object(cli.urllib.request,'urlopen',side_effect=error):
            with self.assertRaisesRegex(RuntimeError,'HTTP 400'):cli.http_json('http://localhost:1',strict=True)

    def test_structured_retry_preserves_task_and_retained_observations(self):
        observation={'id':'original','text':'start '+('noise '*1000)+' saved confirmation',
                     'actions':[{'ref':'r'+str(i),'label':'Control '+str(i)} for i in range(20)]}
        state={'task':'owner task '*1000,'requirements':['exact requested result'],
               'observation':observation,'outcome_checks':{'passed':False}}
        messages=[{'role':'system','content':'fixed instructions'},{'role':'user','content':json.dumps(state)}]
        with patch.object(cli,'_chat_once',side_effect=[cli.ContextWindowError('large'),'ok']) as call:
            self.assertEqual(cli._chat(dict(self.cfg,_structured_context=True),messages),'ok')
        shortened=json.loads(messages[-1]['content'])
        self.assertEqual(shortened['task'],state['task'])
        self.assertEqual(shortened['requirements'],state['requirements'])
        self.assertEqual(shortened['outcome_checks'],state['outcome_checks'])
        self.assertEqual(len(observation['actions']),20)
        self.assertTrue(shortened['observation']['text'].endswith('saved confirmation'))
        self.assertEqual(shortened['observation']['actions'],observation['actions'][:10])
        self.assertEqual(shortened['observation']['id'],'original')
        self.assertEqual(call.call_count,2)

    def test_structured_assessment_shortens_each_observation_not_checklist(self):
        state={'requirements':['requirement '*1000],'observations':[{'id':str(i),'text':'x'*4000,'actions':[]} for i in range(6)]}
        messages=[{'role':'user','content':json.dumps(state)}]
        with patch.object(cli,'_chat_once',side_effect=[cli.ContextWindowError('large'),'ok']):
            cli._chat(dict(self.cfg,_structured_context=True),messages)
        shortened=json.loads(messages[0]['content'])
        self.assertEqual(shortened['requirements'],state['requirements'])
        self.assertTrue(all(len(o['text'])<4000 for o in shortened['observations']))
        self.assertTrue(all(len(o['text'])==4000 for o in state['observations']))

    def test_unmarked_task_json_is_never_shortened(self):
        messages=[{'role':'user','content':json.dumps({'observation':{'text':'x'*10000}})}]
        original=messages[0]['content']
        with patch.object(cli,'_chat_once',side_effect=cli.ContextWindowError('large')):
            with self.assertRaisesRegex(RuntimeError,'cannot fit'):cli._chat(self.cfg,messages)
        self.assertEqual(messages[0]['content'],original)
