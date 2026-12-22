import contextlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from skycom import procedure_trace as trace
from skycom.procedures import CATALOG,execute
from skycom.procedure_history import health

class TraceTests(unittest.TestCase):
    def test_fixed_stage_never_records_args_results_or_exception_text(self):
        events=[];token=trace.bind(events.append)
        try:
            self.assertEqual(trace.call('fill_body',lambda value:value,'private-input'),'private-input')
            with self.assertRaises(RuntimeError):trace.call('fill_body',lambda:(_ for _ in ()).throw(RuntimeError('private-exception')))
            with self.assertRaises(ValueError):trace.call('private-stage',lambda:None)
        finally:trace.reset(token)
        self.assertNotIn('private-',json.dumps(events))
        self.assertEqual([e['state'] for e in events],['entered','completed','entered','failed'])

    def test_failure_stage_is_persisted_and_available_to_history(self):
        key='gmail-unsent-draft-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        params=dict(profile='P',account='a@b',subject='private-subject',body='private-body')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch('skycom.gmail_draft.owned_tab',return_value=contextlib.nullcontext(lambda s:True)),patch('skycom.gmail_draft.wait_for',side_effect=[True,True,False]),patch('skycom.gmail_draft.step'):
                with self.assertRaisesRegex(RuntimeError,'Recipient controls'):
                    execute(CATALOG[key],facts,parameters=params,root=root)
            receipt=json.loads(next(root.glob('*.json')).read_text())
            self.assertEqual(receipt['failure_stage'],'recipient_ready')
            self.assertEqual(receipt['status'],'executor_error')
            self.assertNotIn('private-',json.dumps(receipt['stages']))
            self.assertEqual(health(CATALOG[key],root)['failure_stages'],{'recipient_ready':1})
            with patch('skycom.procedure_history.fingerprint',return_value='later-source'):
                changed=health(CATALOG[key],root)
                self.assertEqual(changed['failure_stages'],{})
                self.assertEqual(changed['historical_failure_stages'],{'recipient_ready':1})

    def test_stage_is_durable_before_operation_starts(self):
        key='gmail-unsent-draft-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        params=dict(profile='P',account='a@b',subject='s',body='b')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def wait(*args):
                saved=json.loads(next(root.glob('*.json')).read_text())
                self.assertEqual(saved['stages'][-1]['stage'],'verify_account')
                self.assertEqual(saved['stages'][-1]['state'],'entered')
                raise KeyboardInterrupt()
            with patch('skycom.gmail_draft.owned_tab',return_value=contextlib.nullcontext(lambda s:True)),patch('skycom.gmail_draft.wait_for',side_effect=wait):
                with self.assertRaises(KeyboardInterrupt):execute(CATALOG[key],facts,parameters=params,root=root)
            receipt=json.loads(next(root.glob('*.json')).read_text())
            self.assertEqual(receipt['status'],'started');self.assertFalse(receipt['verified'])
        events=[];token=trace.bind(events.append)
        try:trace.call('fill_body',lambda:None)
        finally:trace.reset(token)
        self.assertEqual(len(events),2)
