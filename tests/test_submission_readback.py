"""Regression coverage for bounded submission readback."""
import copy
import unittest
from skycom.structured import submission_readback


class Journal:
    def __init__(self): self.events = []
    def append(self, kind, **fields):
        event = dict(kind=kind, seq=len(self.events), **fields)
        self.events.append(event)
        return event


class SubmissionReadbackTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.pauses = []
        self.journal = Journal()
        self.before = {'id': 'before', 'text': 'Unsaved', 'actions': [
            {'ref': 'r0', 'tag': 'button', 'type': 'submit', 'label': 'Save'}]}
        self.proposal = {'op': 'click', 'ref': 'r0'}

    def pause(self, seconds):
        self.pauses.append(seconds)
        self.now += seconds

    def read(self, states, duration=0):
        owner = self
        class Bridge:
            calls = 0
            def observe(self):
                owner.now += duration
                state = copy.deepcopy(states[min(self.calls, len(states)-1)])
                self.calls += 1
                state['id'] = str(self.calls)
                return state
        self.bridge = Bridge()
        return submission_readback(self.journal, self.bridge, self.proposal, self.before,
                                   clock=lambda: self.now, pause=self.pause)

    def test_delayed_change_is_observed_and_both_states_are_retained(self):
        after = dict(self.before, text='Saved')
        self.assertEqual(self.read([self.before, after])['text'], 'Saved')
        self.assertEqual(self.pauses, [0.025, 0.025])
        self.assertEqual([e['observation']['text'] for e in self.journal.events if e['kind']=='observation'],
                         ['Unsaved', 'Saved', 'Saved'])

    def test_no_change_exhausts_budget_without_inventing_success(self):
        self.assertEqual(self.read([self.before])['text'], 'Unsaved')
        self.assertAlmostEqual(sum(self.pauses), 0.15)
        self.assertFalse(any(e['kind'] in ('result', 'settled', 'dispatch') for e in self.journal.events))

    def test_changed_failure_is_not_rewritten_as_success(self):
        self.assertEqual(self.read([dict(self.before, text='Rejected')])['text'], 'Rejected')
        self.assertEqual(self.pauses, [0.025])

    def test_transitional_state_can_change_again_before_stabilizing(self):
        self.assertEqual(self.read([dict(self.before, text='Committing'),
                                    dict(self.before, text='Saved')])['text'], 'Saved')
        self.assertEqual(self.pauses, [0.025, 0.025])

    def test_other_controls_and_operations_do_not_wait(self):
        self.before['actions'][0]['type'] = 'button'
        self.read([self.before]); self.assertEqual(self.pauses, [])
        self.before['actions'][0]['type'] = 'submit'
        self.proposal['op'] = 'read'
        self.read([self.before]); self.assertEqual(self.pauses, [])

    def test_slow_initial_read_already_consumed_grace(self):
        self.read([self.before], duration=0.2)
        self.assertEqual(self.pauses, [])
        self.assertEqual(self.bridge.calls, 1)


if __name__ == '__main__': unittest.main()
