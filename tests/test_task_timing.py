import json
import unittest
from unittest.mock import patch
from skycom.tasks import timed_call, stats


class Journal:
    def __init__(self): self.events=[]
    def append(self,kind,**data): self.events.append(dict(data,kind=kind))


class TaskTimingTests(unittest.TestCase):
    def test_success_preserves_result_and_does_not_record_payloads(self):
        journal=Journal()
        with patch('skycom.tasks.time.monotonic',side_effect=[10,12.5]):
            result=timed_call(journal,'model','controller',lambda value:value,'private payload',model='fixture')
        self.assertEqual(result,'private payload')
        self.assertNotIn('private payload',json.dumps(journal.events))
        report=stats(journal.events)
        self.assertEqual(report['measured_seconds'],2.5)
        self.assertEqual(report['operations'][0]['completed'],1)
        self.assertEqual(report['operations'][0]['model'],'fixture')

    def test_errors_and_interruptions_remain_errors_not_success(self):
        for error,field in [(ValueError('private error'),'errors'),(SystemExit(73),'interrupted')]:
            journal=Journal()
            def fail():raise error
            with patch('skycom.tasks.time.monotonic',side_effect=[1,2]),self.assertRaises(type(error)):
                timed_call(journal,'browser','execute:click',fail)
            self.assertNotIn('private error',json.dumps(journal.events))
            self.assertEqual(stats(journal.events)['operations'][0][field],1)

    def test_hard_kill_gap_has_no_invented_time_and_resume_is_separate(self):
        events=[{'kind':'operation_started','operation_id':'lost','category':'model','operation':'controller'},
                {'kind':'resume'},
                {'kind':'operation_started','operation_id':'new','category':'model','operation':'controller'},
                {'kind':'operation_finished','operation_id':'new','seconds':.25,'status':'ok'},
                {'kind':'result','status':'observed'}]
        report=stats(events)
        self.assertEqual(report['unfinished_operations'],1)
        self.assertEqual(report['measured_seconds'],.25)
        self.assertEqual(report['operations'][0]['calls'],2)
        self.assertEqual(report['task_status'],'observed')

    def test_legacy_journal_is_not_reported_as_measured(self):
        report=stats([{'kind':'start','time':1},{'kind':'result','time':20,'status':'unfinished'}])
        self.assertFalse(report['instrumented'])
        self.assertEqual(report['operations'],[])
