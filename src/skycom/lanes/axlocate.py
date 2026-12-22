"""axlocate — on-device Apple Vision OCR to screen points for axmouse.

  axlocate "Proof of ID"       unique substring match, otherwise fails
  axlocate --exact "Date"      exact text match
  axlocate --all "Date"        every matching point and text
  axlocate --dump              all recognized text and points
  axlocate --left "Date"       10 points left (--right/--above/--below also)
  axlocate --region X Y W H "Text"   restrict capture to a main-display region

Coordinates are global screen points, origin at the main display's top-left.
Captures the main display only by default. Requires skycom[native] and Screen Recording
permission for the host app. No model/cloud calls; temporary screenshots are removed.
Exit: 0 match(es), 1 missing/capture failure, 2 usage or ambiguous match.
"""
import argparse
from contextlib import contextmanager
from pathlib import Path
import subprocess
import sys
import tempfile


@contextmanager
def capture_main(region=None):
    import Quartz
    from Foundation import NSURL
    if not Quartz.CGPreflightScreenCaptureAccess():
        raise RuntimeError('Screen Recording permission is missing for the host terminal/app')
    from skycom.readiness import desktop_session
    usable, detail = desktop_session(Quartz)
    if not usable:
        raise RuntimeError(detail)
    bounds = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
    box = (bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height)
    if region is not None:
        x, y, width, height = region
        if width <= 0 or height <= 0 or x < box[0] or y < box[1] or x + width > box[0] + box[2] or y + height > box[1] + box[3]:
            raise ValueError('region must be inside the main display, with positive width and height')
        box = tuple(region)
    with tempfile.TemporaryDirectory(prefix='skycom-ocr-') as root:
        path = Path(root) / 'screen.png'
        args = ['/usr/sbin/screencapture', '-x', '-m']
        if region is not None:
            args.append('-R' + ','.join(str(v) for v in region))
        try:
            result = subprocess.run(args + [str(path)], capture_output=True, timeout=15)
        except subprocess.TimeoutExpired:
            raise RuntimeError('Screen capture timed out') from None
        if result.returncode or not path.exists():
            raise RuntimeError('Screen capture failed; check Screen Recording permission')
        source = Quartz.CGImageSourceCreateWithURL(NSURL.fileURLWithPath_(str(path)), None)
        image = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None) if source else None
        if image is None:
            raise RuntimeError('Screen capture did not produce a readable image')
        # Vision coordinates are normalized regardless of Retina pixel dimensions.
        yield image, box


def ocr(image):
    import Vision
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(1)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(image, None)
    success, error = handler.performRequests_error_([request], None)
    if not success:
        raise RuntimeError('Apple Vision text recognition failed')
    rows = []
    for observation in request.results() or []:
        candidates = observation.topCandidates_(1)
        if candidates:
            rows.append((candidates[0].string(), observation.boundingBox()))
    return rows


def screen_point(bounds, region, direction=None):
    ox, oy, width, height = region
    x, y, w, h = bounds.origin.x, bounds.origin.y, bounds.size.width, bounds.size.height
    px, py = ox + (x + w / 2) * width, oy + (1 - y - h / 2) * height
    if direction == 'left':
        px = ox + x * width - 10
    elif direction == 'right':
        px = ox + (x + w) * width + 10
    elif direction == 'above':
        py = oy + (1 - y - h) * height - 10
    elif direction == 'below':
        py = oy + (1 - y) * height + 10
    return px, py


def main():
    parser = argparse.ArgumentParser(prog='axlocate', description=__doc__)
    parser.add_argument('text', nargs='*')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--all', action='store_true')
    mode.add_argument('--dump', action='store_true')
    parser.add_argument('--exact', action='store_true')
    direction = parser.add_mutually_exclusive_group()
    for name in ('left', 'right', 'above', 'below'):
        direction.add_argument('--' + name, dest='direction', action='store_const', const=name)
    parser.add_argument('--region', nargs=4, type=int, metavar=('X', 'Y', 'W', 'H'))
    if not sys.argv[1:]:
        print(__doc__)
        return 0
    args = parser.parse_args()
    needle = ' '.join(args.text).strip().casefold()
    if not args.dump and not needle:
        parser.error('provide nonempty text, or use --dump')
    if args.dump and (needle or args.exact or args.direction):
        parser.error('--dump cannot be combined with text, --exact, or direction')
    with capture_main(args.region) as (image, region):
        rows = ocr(image)
    matches = [(text, bounds) for text, bounds in rows if args.dump or
               (text.casefold() == needle if args.exact else needle in text.casefold())]
    if not matches:
        print('axlocate: text not found', file=sys.stderr)
        return 1
    if not args.all and not args.dump and len(matches) != 1:
        print(f'axlocate: {len(matches)} matches; use --all, --exact, or --region to disambiguate', file=sys.stderr)
        return 2
    for text, bounds in matches:
        x, y = screen_point(bounds, region, args.direction)
        print(f'{x:.0f} {y:.0f}' + ('\t' + text if args.all or args.dump else ''))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
