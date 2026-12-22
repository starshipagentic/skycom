import contextlib
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from skycom import readiness, cli


class ReadinessTests(unittest.TestCase):
    def test_pdf_does_not_require_macos_or_services(self):
        with patch.object(readiness.tools, 'missing', return_value=[]), patch.object(readiness.sys, 'platform', 'linux'):
            self.assertEqual(readiness.check('pdffill'), [('Python dependencies', True, 'installed')])

    def test_native_rejects_other_platform_before_loading_frameworks(self):
        with patch.object(readiness.tools, 'missing', return_value=[]), patch.object(readiness.sys, 'platform', 'linux'), patch.object(readiness.ctypes, 'CDLL') as load:
            self.assertFalse(all(row[1] for row in readiness.check('dlaya')))
            load.assert_not_called()

    def test_browser_socket_failure_is_not_ready(self):
        with patch.object(readiness.importlib.util, 'find_spec', return_value=object()), patch('skycom.browser.request', side_effect=ConnectionRefusedError('closed')):
            rows = readiness.check('browser')
        self.assertFalse(rows[-1][1])
        self.assertIn('browser start', rows[-1][2])

    def test_browser_requires_success_reply(self):
        with patch.object(readiness.importlib.util, 'find_spec', return_value=object()), patch('skycom.browser.request', return_value={'ok': False}):
            self.assertFalse(readiness.check('browser')[-1][1])

    def test_healthy_controller_does_not_hide_failed_lane(self):
        with patch.object(cli, 'load_cfg', return_value=dict(cli.DEFAULTS, compute_model='test')), \
             patch.object(cli, 'ollama_info', return_value={'cli': True, 'up': True, 'models': ['test']}), \
             patch.object(cli, 'cloud_key_set', return_value=False), patch.object(cli, '_sys_stats', return_value={}), \
             patch.object(cli, 'model_route', return_value='local'), patch.object(cli, '_chat', return_value='ready'), \
             patch.object(readiness, 'check', return_value=[('service', False, 'offline')]), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.doctor('dlaya'), 1)

    def test_desktop_session_distinguishes_lock_from_permission(self):
        for state, expected in [(None, False), ({'CGSSessionScreenIsLocked': True}, False),
                                ({'kCGSSessionOnConsoleKey': False}, False),
                                ({'kCGSSessionOnConsoleKey': True}, True)]:
            with self.subTest(state=state):
                backend = SimpleNamespace(CGSessionCopyCurrentDictionary=lambda: state)
                self.assertEqual(readiness.desktop_session(backend)[0], expected)

    def test_unknown_lane_never_probes(self):
        with self.assertRaises(ValueError):
            readiness.check('invented')
