import unittest
from skycom.agent_budget import Budget,tool_correction,command_key

class BudgetTests(unittest.TestCase):
    def test_progress_at_nine_allows_thirteen(self):
        b=Budget();b.observe(9,'ax click Chrome Profiles "Travis (Person 2)"',0,'clicked')
        self.assertTrue(b.allowed(13)[0]);self.assertEqual(b.limit,18)
    def test_repeated_observation_does_not_extend_forever(self):
        b=Budget();b.observe(1,'read',0,'unchanged');b.observe(12,'read',0,'unchanged')
        self.assertFalse(b.allowed(13)[0])
    def test_explicit_limit_is_respected(self):
        b=Budget(12);b.observe(12,'read',0,'new')
        self.assertFalse(b.allowed(13)[0])
    def test_alternating_failures_remembered(self):
        b=Budget()
        for i,c in enumerate(['a','b','a','b'],1):b.observe(i,c,1,'error')
        self.assertEqual(b.failures[command_key('a')],2)
    def test_shortcut_is_not_typed_and_menu_typo_corrected(self):
        self.assertIn('literal text',tool_correction('ax keys Chrome "Cmd+Shift+O"'))
        self.assertIn('singular',tool_correction('ax menus Chrome File'))
        self.assertIsNone(tool_correction('ax keys Chrome "Hello there"'))
