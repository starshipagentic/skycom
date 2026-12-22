import contextlib
import io
from pathlib import Path
from types import SimpleNamespace as S
import unittest
from unittest.mock import patch
from skycom.lanes import axlocate as locate


def box(x, y, w, h):
    return S(origin=S(x=x, y=y), size=S(width=w, height=h))


class OCRTests(unittest.TestCase):
    def test_capture_file_removed_when_ocr_consumer_fails(self):
        quartz = S(CGSessionCopyCurrentDictionary=lambda: {'kCGSSessionOnConsoleKey': True},
                   CGPreflightScreenCaptureAccess=lambda: True, CGMainDisplayID=lambda: 1,
                   CGDisplayBounds=lambda _: box(0, 0, 1000, 500),
                   CGImageSourceCreateWithURL=lambda *a: object(),
                   CGImageSourceCreateImageAtIndex=lambda *a: object())
        foundation = S(NSURL=S(fileURLWithPath_=lambda path: path))
        paths = []
        def capture(args, **kwargs):
            path = Path(args[-1]); path.write_bytes(b'fixture'); paths.append(path)
            return S(returncode=0)
        with patch.dict(locate.sys.modules, {'Quartz': quartz, 'Foundation': foundation}), \
             patch.object(locate.subprocess, 'run', side_effect=capture), \
             self.assertRaisesRegex(RuntimeError, 'injected OCR failure'):
            with locate.capture_main():
                raise RuntimeError('injected OCR failure')
        self.assertTrue(paths)
        self.assertFalse(paths[0].parent.exists())

    def test_normalized_coordinates_use_region_points_and_offset(self):
        bounds = box(.1, .2, .4, .2)
        region = (100, 200, 1000, 500)
        for direction, expected in [(None, (400, 550)), ('left', (190, 550)),
                                    ('right', (610, 550)), ('above', (400, 490)),
                                    ('below', (400, 610))]:
            actual = locate.screen_point(bounds, region, direction)
            for a, e in zip(actual, expected):
                self.assertAlmostEqual(a, e)

    def call(self, args, rows):
        @contextlib.contextmanager
        def capture(region):
            yield object(), (0, 0, 1000, 500)
        output = io.StringIO()
        with patch.object(locate.sys, 'argv', ['axlocate'] + args), \
             patch.object(locate, 'capture_main', capture), patch.object(locate, 'ocr', return_value=rows), \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            result = locate.main()
        return result, output.getvalue()

    def test_ambiguous_text_does_not_emit_a_click_coordinate(self):
        rows = [('Date', box(.1, .2, .3, .1)), ('Date', box(.1, .6, .3, .1))]
        self.assertEqual(self.call(['Date'], rows), (2, ''))
        code, output = self.call(['--all', 'Date'], rows)
        self.assertEqual(code, 0)
        self.assertEqual(len(output.splitlines()), 2)

    def test_exact_match_and_missing_result(self):
        rows = [('Date', box(.1, .2, .3, .1)), ('Date of birth', box(.1, .6, .3, .1))]
        self.assertEqual(self.call(['--exact', 'Date'], rows)[0], 0)
        self.assertEqual(self.call(['missing'], rows), (1, ''))

    def test_invalid_options_never_capture_screen(self):
        for args in [['--typo', 'Date'], ['--left', '--right', 'Date'], ['--all'], ['--dump', 'Date']]:
            with patch.object(locate.sys, 'argv', ['axlocate'] + args), \
                 patch.object(locate, 'capture_main') as capture, contextlib.redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as result:
                locate.main()
            self.assertEqual(result.exception.code, 2)
            capture.assert_not_called()
