"""ax — deterministic macOS UI control via AppleScript.
    Doctrine: if a control is ADDRESSABLE BY NAME, use this, not a vision model.
    Model-driven GUI control (pi-computer-use) is for pixel-only surfaces.

  ax menus   <app>                      list menu bar items
  ax menu    <app> "<menu>"             list items in one menu
  ax click   <app> "<menu>" "<item>"    click a menu item (toggles checkboxes)
  ax mark    <app> "<menu>" "<item>"    show the checkmark state of an item
  ax keys    <app> <text>               activate app, type text
  ax key     <app> <keycode> [mods]     raw key code, e.g. ax key Calculator 53
  ax copy    <app>                      send Cmd+C and print the clipboard
  ax windows <app>                      list window names
  ax front   <app>                      bring app forward (activate)
  ax run     [file|-] [args…]           run ARBITRARY AppleScript (file, or stdin with '-')
                                        the generic door — no new verb needed per task
  Inline script: osascript -e 'return 1 + 1'. Arguments after ax run - are script
  parameters, NOT script source. ax run - requires a nonempty script on stdin.

design rule: subcommands are GENERAL PRIMITIVES only — discovery (menus/menu/mark/windows),
  action (click/keys/key), read-back (copy), context (front), and the generic escape (run).
  A task-specific verb ("theme", "mute", "open-settings") does NOT belong here; use ax run.
  mark reports selected=true/false for the menu checkmark; enabled only means clickable.
  Some settings change their menu label instead of using a checkmark: discover with menu.
"""
from pathlib import Path
import subprocess
import sys
import re
import time


COUNTS = {'menus': (1,), 'menu': (2,), 'click': (3,), 'mark': (3,),
          'keys': (2,), 'key': (2, 3), 'copy': (1,), 'windows': (1,), 'front': (1,)}


def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0
    verb = args[0]
    if verb != 'run' and (verb not in COUNTS or len(args) - 1 not in COUNTS[verb]):
        print('Invalid ax arguments. See ax --help for exact syntax.', file=sys.stderr)
        # Supply the real command grammar at the point of failure, including
        # menus versus menu, rather than relying on another model/tool round trip.
        for line in __doc__.splitlines():
            if line.strip().startswith('ax '):
                print(line, file=sys.stderr)
        return 2
    command = ["/bin/bash", str(Path(__file__).with_suffix(".sh"))] + args
    if verb == 'run' and (len(args)==1 or args[1]=='-'):
        if sys.stdin.isatty():
            print('ax run - needs script source piped on stdin; use osascript -e for inline AppleScript.',file=sys.stderr)
            return 2
        script=sys.stdin.read()
        if not script.strip():
            print('No AppleScript source on stdin. Arguments after ax run - are parameters, not source. Use osascript -e with one quoted script argument.',file=sys.stderr)
            return 2
        return subprocess.run(command,input=script,text=True).returncode
    if verb in ('menus', 'menu', 'mark', 'windows'):
        # macOS briefly loses the menu bar while rebuilding a native view.
        # Retry observations only, never clicks/keys or arbitrary AppleScript.
        for attempt in range(4):
            result = subprocess.run(command, capture_output=True, text=True)
            if not result.returncode or '(-1719)' not in result.stderr or attempt == 3:
                break
            time.sleep(.1 * 2 ** attempt)
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        if verb == 'mark' and result.returncode == 0:
            match = re.search(r'mark=\[([^\]]*)\]', result.stdout)
            if match:
                checked = match.group(1).strip() not in ('', 'missing value')
                print('selected=' + str(checked).lower() +
                      ' (menu checkmark; enabled only means the item can be clicked)')
        return result.returncode
    return subprocess.run(command).returncode


if __name__ == "__main__":
    raise SystemExit(main())
