import importlib.util
import json
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('grounding_eval',Path(__file__).resolve().parents[1]/'bench/grounding_eval.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class GroundingReadoutTests(unittest.TestCase):
    def call(self,xy):
        return '<tool_call>'+json.dumps({'name':'computer_use','arguments':{'action':'left_click','coordinate':xy}})+'</tool_call>'

    def test_normalized_non_square_coordinates(self):
        self.assertEqual(module.point(self.call([500,250]),1600,1000),[800,250])

    def test_invalid_coordinates_are_not_clamped_or_guessed(self):
        for xy in [[1000,0],[-1,2],[float('nan'),1],[True,2],[1],[1,2,3],['50',20]]:
            with self.assertRaises(ValueError):module.point(self.call(xy),1000,700)

    def test_multiple_calls_and_invalid_shapes_are_rejected(self):
        for text in [self.call([1,2])*2,'<tool_call>[]</tool_call>',
                     '<tool_call>{"name":"computer_use","arguments":"oops"}</tool_call>']:
            with self.assertRaises(ValueError):module.point(text,1000,700)

    def test_explicit_refusal_is_distinct_from_bad_output(self):
        text='<tool_call>{"name":"computer_use","arguments":{"action":"refusal"}}</tool_call>'
        self.assertIsNone(module.point(text,1000,700,allow_refusal=True))
        with self.assertRaises(ValueError):module.point(text,1000,700)
        mixed='<tool_call>{"name":"computer_use","arguments":{"action":"refusal","coordinate":[10,20]}}</tool_call>'
        self.assertIsNone(module.point(mixed,1000,700,allow_refusal=True))
