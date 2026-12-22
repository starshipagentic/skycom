import io
import json
import unittest
from unittest.mock import patch
from skycom.decision import choose, completion, DecisionError


class DecisionTests(unittest.TestCase):
    def call(self, answer):
        result = {'model':'test', 'answers':{'decision':answer}}
        with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(result).encode())):
            return choose('http://localhost:1234', {}, 'choose', {'a':'A','b':'B'})

    def test_valid_typed_distribution(self):
        self.assertEqual(self.call({'choice':'a','probabilities':{'a':.9,'b':.1}})['choice'], 'a')

    def test_rejects_invalid_answers(self):
        answers = [
            {'choice':'invented','probabilities':{'a':.9,'b':.1}},
            {'choice':'a','probabilities':{'a':.9}},
            {'choice':'a','probabilities':{'a':.9,'b':.9}},
            {'choice':'a','probabilities':{'a':.1,'b':.9}},
            {'choice':'a','probabilities':{'a':float('nan'),'b':.1}},
            {'choice':'a','probabilities':{'a':True,'b':0}},
        ]
        for answer in answers:
            with self.subTest(answer=answer), self.assertRaises(DecisionError):
                self.call(answer)

    def test_transport_failure_is_not_a_verdict(self):
        with patch('urllib.request.urlopen', side_effect=TimeoutError('timeout')):
            with self.assertRaises(DecisionError):
                choose('http://localhost:1234', {}, 'choose', {'a':'A','b':'B'})

    def test_missing_and_failed_observations_cannot_pass(self):
        for observations in [[], [{'exit_code':1,'output':'looks successful'}]]:
            self.assertEqual(completion('http://unused', 'save', observations)['choice'], 'uncertain')

    def test_checker_separates_action_history_from_current_snapshot(self):
        observations=[{'command':'fill Name Jo','exit_code':0,'output':'old state'},
                      {'command':'read','exit_code':0,'output':json.dumps({'ok':True,'result':{'snapshot':'Saved Jo'}})}]
        with patch('skycom.decision.choose', return_value={}) as decide:
            completion('http://unused', 'save Jo', observations)
            state=decide.call_args.args[1]
            self.assertIn('fill Name Jo', state)
            self.assertIn('Saved Jo', state)
            self.assertNotIn('old state', state)
