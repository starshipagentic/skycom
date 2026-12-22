import unittest
from skycom.terminal_scoring import equivalent_argv
class ScoringTests(unittest.TestCase):
 def test_newline_spellings_have_same_result(self):
  self.assertTrue(equivalent_argv(['printf','hello\n'],['printf','hello\\n']))
 def test_extra_literal_quotes_change_result(self):
  self.assertFalse(equivalent_argv(['printf','"hello\\n"'],['printf','hello\\n']))
 def test_other_commands_are_not_executed_as_probes(self):
  self.assertFalse(equivalent_argv(['bash','-lc','pwd'],['pwd']))
 def test_unbounded_format_not_probed(self):
  self.assertFalse(equivalent_argv(['printf','%999999999s'],['printf','hello']))
