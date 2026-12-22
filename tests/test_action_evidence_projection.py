import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
from action_evidence import project


class ActionEvidenceTests(unittest.TestCase):
    def dispatch(self, seq, op='click'):
        return {'seq': seq, 'kind': 'dispatch', 'identity': json.dumps([op, ['Save', 'button'], 'private-input']),
                'proposal': {'op': op, 'value': 'private-input'}}

    def observation(self, seq, text):
        return {'seq': seq, 'kind': 'observation', 'observation': {'id': str(seq), 'text': text,
                'actions': [{'lastFill': 'private-input'}]}}

    def test_rejection_and_later_success_stay_with_different_attempts(self):
        events = [self.dispatch(1), self.observation(2, 'Rejected'), self.dispatch(3),
                  self.observation(4, 'Committing'), self.observation(5, 'Saved')]
        result = project(events)['action_intervals']
        self.assertEqual([[o['text'] for o in a['observed_after']] for a in result],
                         [['Rejected'], ['Committing', 'Saved']])
        self.assertEqual(result[0]['next_dispatch_seq'], 3)
        self.assertEqual(result[1]['observed_after'][1]['seq'], 5)

    def test_missing_receipt_and_late_receipt_are_not_assigned_to_wrong_action(self):
        events = [self.dispatch(1), self.dispatch(2), {'seq': 3, 'kind': 'receipt', 'dispatch': 1},
                  self.observation(4, 'Result unclear')]
        result = project(events)['action_intervals']
        self.assertEqual(result[0]['receipt_sequences'], [3])
        self.assertEqual(result[1]['receipt_sequences'], [])
        self.assertEqual(result[0]['observed_after'], [])
        self.assertNotIn('success', json.dumps(result))

    def test_no_input_values_or_control_snapshots_are_copied(self):
        result = project([self.dispatch(1, 'fill'), self.observation(2, 'Editing')])
        self.assertNotIn('private-input', json.dumps(result))
        self.assertEqual(result['action_intervals'][0]['observed_target'], ['Save', 'button'])

    def test_invalid_event_order_is_rejected(self):
        for events in ([self.dispatch(2), self.dispatch(1)], [self.dispatch(1), self.dispatch(1)]):
            with self.assertRaises(ValueError): project(events)


if __name__ == '__main__': unittest.main()
