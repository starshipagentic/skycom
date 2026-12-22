import contextlib
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from skycom.gmail_draft import draft
from skycom.procedures import parameters_for

class DraftTests(unittest.TestCase):
    def test_recipient_parameter_is_not_supported(self):
        with self.assertRaises(ValueError):parameters_for('gmail-unsent-draft-v1',dict(profile='P',account='a@b',subject='s',body='b',to='recipient@example.com'))

    def test_wrong_account_never_opens_composer(self):
        with patch('skycom.gmail_draft.owned_tab',return_value=contextlib.nullcontext(lambda script:True)),patch('skycom.gmail_draft.wait_for',return_value=False),patch('skycom.gmail_draft.step') as step:
            with self.assertRaisesRegex(RuntimeError,'account'):draft('P','a@b','s','b',None)
            step.assert_not_called()

    def test_existing_composer_is_not_modified(self):
        with patch('skycom.gmail_draft.owned_tab',return_value=contextlib.nullcontext(lambda script:False)),patch('skycom.gmail_draft.wait_for',return_value=True),patch('skycom.gmail_draft.step') as step:
            with self.assertRaisesRegex(RuntimeError,'existing composer'):draft('P','a@b','s','b',None)
            step.assert_not_called()

    def test_only_recipient_guarded_draft_actions_are_dispatched(self):
        @contextlib.contextmanager
        def owned(record,*args):
            try:yield lambda script:True
            finally:record['restored']=True
        requests=[]
        def choose(rows,goal,**kw):requests.append((rows,goal));return kw['direct']
        with patch('skycom.gmail_draft.owned_tab',side_effect=owned),patch('skycom.gmail_draft.wait_for',return_value=True),patch('skycom.gmail_draft.step') as step:
            result=draft('P','a@b','private-subject','private-body',SimpleNamespace(select=choose))
            self.assertTrue(result['saved_content_verified']);self.assertTrue(result['restored'])
            labels=[call.args[3] for call in step.call_args_list]
            self.assertEqual(labels,['Compose','Subject','Message Body','Save & close','Save & close'])
            self.assertTrue(all('precondition' in call.kwargs for call in step.call_args_list))
            self.assertNotIn('private-body',repr(requests));self.assertNotIn('private-subject',repr(requests))

    def test_unready_recipient_controls_prevent_private_text_entry(self):
        with patch('skycom.gmail_draft.owned_tab',return_value=contextlib.nullcontext(lambda script:True)),patch('skycom.gmail_draft.wait_for',side_effect=[True,True,False]),patch('skycom.gmail_draft.step') as step:
            with self.assertRaisesRegex(RuntimeError,'Recipient controls'):
                draft('P','a@b','s','b',None)
            self.assertEqual([call.args[3] for call in step.call_args_list],['Compose'])

    def test_benchmark_delegates_to_registered_draft_executor(self):
        from skycom.bench_private import gmail
        checks=dict.fromkeys(['account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored'],True)
        with patch('skycom.bench_private.bindings',return_value={'gmail_account':'a@b','gmail_query':'q','chrome_profile':'P'}),patch('skycom.gmail_draft.draft',return_value=checks) as run:
            record={};gmail({'case':'gmail-draft','directory':'/tmp/run/model/trial','key':'one'},record,None)
            run.assert_called_once();self.assertTrue(record['verified'])
