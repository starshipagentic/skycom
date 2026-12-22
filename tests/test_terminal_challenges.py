import unittest
from skycom.terminal_challenges import shell_cases,output_matches

class ShellChallengesTests(unittest.TestCase):
 def test_output_success_requires_observation_not_just_exit(self):
  self.assertFalse(output_matches({'exit_code':0},'right'))
  self.assertFalse(output_matches({'captured_output':'wrong','output_truncated':False},'right'))
  self.assertFalse(output_matches({'captured_output':'right','output_truncated':True},'right'))
  self.assertTrue(output_matches({'captured_output':'right\r\n','output_truncated':False},'right\n'))
 def test_heldout_content_is_distinct(self):
  dev,outputs=shell_cases('/tmp/path with spaces',['ghostty','terminal'])
  held,held_outputs=shell_cases('/tmp/path with spaces',['ghostty','terminal'],heldout=True)
  self.assertEqual(len(dev),4)
  self.assertFalse(set(outputs)&set(held_outputs))
  self.assertNotEqual(dev[0][2],held[0][2])
