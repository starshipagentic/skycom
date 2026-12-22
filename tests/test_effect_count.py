import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'bench'))
from effect_count import evaluate


class EffectCountTests(unittest.TestCase):
    def run_count(self, states, receipts=True, complete=True):
        records = [{'dispatch_seq': i, 'receipt_sequences': [i+20] if receipts else [],
                    'observed_after': [{'observation_id': str(i), 'text': 'result'}]} for i in range(len(states))]
        raw = json.dumps({'a'+str(i): {'effect': s, 'observation_id': None if s == 'unknown' else str(i),
                                    'quote': '' if s == 'unknown' else 'result'} for i,s in enumerate(states)})
        return evaluate(records, raw, 1, history_complete=complete)

    def test_rejected_attempt_then_one_success(self):
        self.assertEqual(self.run_count(['failure', 'success'])['state'], 'supported')

    def test_two_successes_contradict_once(self):
        self.assertEqual(self.run_count(['success', 'success'])['state'], 'contradicted')

    def test_unknown_attempt_cannot_disappear(self):
        self.assertEqual(self.run_count(['unknown', 'success'])['state'], 'unknown')

    def test_missing_receipt_or_incomplete_history_cannot_prove_once(self):
        self.assertEqual(self.run_count(['success'], receipts=False)['state'], 'unknown')
        self.assertEqual(self.run_count(['success'], complete=False)['state'], 'unknown')

    def test_failure_is_not_success(self):
        self.assertEqual(self.run_count(['failure'])['state'], 'contradicted')

    def test_cross_action_quote_is_rejected(self):
        records=[{'dispatch_seq': 1, 'receipt_sequences': [2], 'observed_after': [{'observation_id':'own','text':'Rejected'}]}]
        with self.assertRaises(ValueError):
            evaluate(records, json.dumps({'a0': {'effect':'success','observation_id':'other','quote':'Saved'}}), 1, history_complete=True)


if __name__ == '__main__': unittest.main()
