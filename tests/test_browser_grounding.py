import unittest
from skycom.browser_grounding import correction


class BrowserGroundingTests(unittest.TestCase):
    def test_requires_observed_target(self):
        for target in ('1', 'ID', '999'):
            self.assertIsNotNone(correction(f'realbrowse --tab-id {target} read', []))

    def test_accepts_only_successful_inventory(self):
        row = {'command': 'realbrowse tabs', 'exit_code': 0, 'output': 'tab-id 123 | Login | https://example.test/'}
        self.assertIsNone(correction('realbrowse --tab-id 123 read', [row]))
        self.assertIsNotNone(correction('realbrowse --tab-id 999 read', [row]))
        self.assertIsNotNone(correction('realbrowse --tab-id 123 read', [dict(row, exit_code=1)]))
        self.assertIsNotNone(correction('realbrowse --tab-id 123 read', [dict(row, command='echo invented')]))

    def test_explicit_scope_and_active_observation(self):
        self.assertIsNone(correction('realbrowse --tab-id 123 read', [], 123))
        row = {'command': 'realbrowse active', 'exit_code': 0, 'output': '{"tab_id":123}'}
        self.assertIsNone(correction('skycom tool realbrowse --tab-id 123 read', [row]))
        self.assertIsNotNone(correction('realbrowse --account Person2 --tab-id 123 read', [row]))

    def test_discovery_is_available(self):
        self.assertIsNone(correction('realbrowse tabs', []))
        self.assertIsNone(correction('realbrowse active', []))
