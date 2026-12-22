#!/usr/bin/env python3
"""axmouse — real hardware-style mouse via CGEvent: the drag / double-click / coordinate-click
primitive the AX and vision lanes were missing. Screen coordinates, origin TOP-LEFT.

  axmouse pos                       # print current cursor x y
  axmouse move X Y
  axmouse click X Y [--right] [--double]
  axmouse doubleclick X Y
  axmouse drag X1 Y1 X2 Y2 [--steps N] [--hold MS]
  axmouse down X Y | axmouse up X Y     # manual press/release (advanced)

Get coordinates from the AX tree (element AXPosition/AXSize centre) or observe_ui rects.
Run `axmouse --help`.
"""
import argparse
import math
import sys
import time

# Optional dependency belongs to this interpreter, never a machine-specific venv.
try:
    import Quartz as Q
except ImportError:
    Q = None


def require_backend():
    if Q is None:
        raise RuntimeError('Install skycom[native] on macOS for Quartz mouse control')


def post(kind, x, y, button=None, clicks=1):
    button = Q.kCGMouseButtonLeft if button is None else button
    ev = Q.CGEventCreateMouseEvent(None, kind, (x, y), button)
    if ev is None:
        raise RuntimeError('macOS could not create a mouse event')
    Q.CGEventSetIntegerValueField(ev, Q.kCGMouseEventClickState, clicks)
    Q.CGEventPost(Q.kCGHIDEventTap, ev)


def pos():
    loc = Q.CGEventGetLocation(Q.CGEventCreate(None))
    return round(loc.x), round(loc.y)


def move(x, y):
    post(Q.kCGEventMouseMoved, x, y)


def click(x, y, right=False, double=False):
    btn = Q.kCGMouseButtonRight if right else Q.kCGMouseButtonLeft
    down = Q.kCGEventRightMouseDown if right else Q.kCGEventLeftMouseDown
    up = Q.kCGEventRightMouseUp if right else Q.kCGEventLeftMouseUp
    move(x, y); time.sleep(0.02)
    for n in (1, 2) if double else (1,):
        post(down, x, y, btn, clicks=n)
        try:
            time.sleep(0.02)
        finally:
            post(up, x, y, btn, clicks=n)
        time.sleep(0.03)


def drag(x1, y1, x2, y2, steps=25, hold_ms=60):
    move(x1, y1); time.sleep(0.03)
    x, y = x1, y1
    post(Q.kCGEventLeftMouseDown, x, y)
    try:
        time.sleep(hold_ms / 1000)
        for i in range(1, steps + 1):
            x = x1 + (x2 - x1) * i / steps
            y = y1 + (y2 - y1) * i / steps
            post(Q.kCGEventLeftMouseDragged, x, y); time.sleep(0.012)
        time.sleep(hold_ms / 1000)
    finally:
        post(Q.kCGEventLeftMouseUp, x, y)


def main():
    if not sys.argv[1:]:
        print(__doc__); return 0
    def coordinate(value):
        number = float(value)
        if not math.isfinite(number):
            raise argparse.ArgumentTypeError('coordinates must be finite')
        return number
    parser = argparse.ArgumentParser(prog='axmouse', description=__doc__)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('pos')
    for verb in ('move', 'click', 'doubleclick', 'down', 'up', 'drag'):
        command = sub.add_parser(verb)
        for name in (('x1', 'y1', 'x2', 'y2') if verb == 'drag' else ('x', 'y')):
            command.add_argument(name, type=coordinate)
        if verb == 'click':
            command.add_argument('--right', action='store_true')
            command.add_argument('--double', action='store_true')
        if verb == 'drag':
            command.add_argument('--steps', type=int, default=25)
            command.add_argument('--hold', type=int, default=60)
    args = parser.parse_args()
    if args.cmd == 'drag' and (not 1 <= args.steps <= 1000 or not 0 <= args.hold <= 10000):
        parser.error('drag requires 1..1000 steps and 0..10000 milliseconds hold')
    require_backend()
    cmd = args.cmd
    if cmd == "pos":
        print(*pos()); return 0
    if not Q.CGPreflightPostEventAccess():
        raise RuntimeError('Mouse event permission is missing. Enable Accessibility for the host terminal/app in macOS settings.')
    from skycom.readiness import desktop_session
    usable, detail = desktop_session(Q)
    if not usable:
        raise RuntimeError(detail)
    if cmd == "move":
        move(args.x, args.y); return 0
    if cmd == "click":
        click(args.x, args.y, right=args.right, double=args.double); return 0
    if cmd == "doubleclick":
        click(args.x, args.y, double=True); return 0
    if cmd in ("down", "up"):
        move(args.x, args.y); post(Q.kCGEventLeftMouseDown if cmd == "down" else Q.kCGEventLeftMouseUp, args.x, args.y); return 0
    if cmd == "drag":
        drag(args.x1, args.y1, args.x2, args.y2, steps=args.steps, hold_ms=args.hold); return 0


if __name__ == "__main__":
    sys.exit(main())
