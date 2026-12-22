import contextlib
import io
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skycom.lanes import axmouse as mouse


class MouseTests(unittest.TestCase):
    def test_bad_arguments_never_post_events(self):
        for args in [['click', '1'], ['click', '1', '2', '--typo'], ['move', 'nan', '2'],
                     ['drag', '1', '2', '3', '4', '--steps', '0'],
                     ['drag', '1', '2', '3', '4', '--hold=-1'], ['pos', '1']]:
            with patch.object(mouse.sys, 'argv', ['axmouse'] + args), \
                 patch.object(mouse, 'require_backend') as backend, \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exit:
                mouse.main()
            self.assertEqual(exit.exception.code, 2)
            backend.assert_not_called()

    def test_drag_accepts_both_documented_option_forms(self):
        backend = SimpleNamespace(CGPreflightPostEventAccess=lambda: True,
                                  CGSessionCopyCurrentDictionary=lambda: {'kCGSSessionOnConsoleKey': True})
        for flags in [['--steps', '7', '--hold', '30'], ['--steps=7', '--hold=30']]:
            with patch.object(mouse, 'Q', backend), \
                 patch.object(mouse.sys, 'argv', ['axmouse', 'drag', '1', '2', '3', '4'] + flags), \
                 patch.object(mouse, 'drag') as drag:
                self.assertEqual(mouse.main(), 0)
                drag.assert_called_once_with(1, 2, 3, 4, steps=7, hold_ms=30)

    def test_locked_screen_never_posts_click(self):
        backend = SimpleNamespace(CGPreflightPostEventAccess=lambda: True,
                                  CGSessionCopyCurrentDictionary=lambda: {'CGSSessionScreenIsLocked': True})
        with patch.object(mouse, 'Q', backend), \
             patch.object(mouse.sys, 'argv', ['axmouse', 'click', '1', '2']), \
             patch.object(mouse, 'click') as click, self.assertRaisesRegex(RuntimeError, 'locked'):
            mouse.main()
        click.assert_not_called()

    def test_permission_failure_cannot_claim_a_posted_click(self):
        with patch.object(mouse, 'Q', SimpleNamespace(CGPreflightPostEventAccess=lambda: False)), \
             patch.object(mouse.sys, 'argv', ['axmouse', 'click', '1', '2']), \
             patch.object(mouse, 'click') as click, self.assertRaisesRegex(RuntimeError, 'permission'):
            mouse.main()
        click.assert_not_called()

    def test_drag_releases_button_after_python_failure(self):
        backend = SimpleNamespace(kCGEventMouseMoved=1, kCGEventLeftMouseDown=2,
                                  kCGEventLeftMouseDragged=3, kCGEventLeftMouseUp=4)
        events = []
        def post(kind, x, y):
            events.append((kind, x, y))
            if kind == 3:
                raise RuntimeError('injected posting failure')
        with patch.object(mouse, 'Q', backend), patch.object(mouse, 'post', side_effect=post), \
             patch.object(mouse.time, 'sleep'), self.assertRaises(RuntimeError):
            mouse.drag(10, 20, 30, 40, steps=2)
        self.assertEqual(events[-1], (4, 20, 30))

    def test_click_releases_on_interruption_after_down(self):
        backend = SimpleNamespace(kCGEventMouseMoved=1, kCGEventLeftMouseDown=2,
                                  kCGEventLeftMouseUp=4, kCGMouseButtonLeft=0)
        with patch.object(mouse, 'Q', backend), patch.object(mouse, 'post') as post, \
             patch.object(mouse.time, 'sleep', side_effect=[None, KeyboardInterrupt]), \
             self.assertRaises(KeyboardInterrupt):
            mouse.click(10, 20)
        self.assertEqual(post.call_args.args[:3], (4, 10, 20))
