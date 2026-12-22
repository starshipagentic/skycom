import json
import unittest
from unittest.mock import patch
from skycom.browser_handoff import prepare, requested


class BrowserHandoff(unittest.TestCase):
    def test_uses_observed_target_not_model_command(self):
        self.assertTrue(requested('skycom do --browser-tab 999 --password-prompt "click Login"'))
        observations=[{'command':'skycom browser read','exit_code':0,'output':json.dumps({'ok':True,'result':{'tab_id':7,'url':'https://example.test/login'}})}]
        with patch('skycom.private_fill.prepare_browser',return_value={'handoff':{'next_command':'fixed fill-only command'}}) as check:
            self.assertEqual(prepare(observations)['next_command'],'fixed fill-only command')
            check.assert_called_once_with(7,'https://example.test')

    def test_no_guess_from_absent_failed_or_non_browser_observations(self):
        for rows in ([],[{'command':'skycom browser read','exit_code':1,'output':'failure'}],
                     [{'command':'echo text','exit_code':0,'output':'{}'}]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):prepare(rows)
