"""Non-mutating lane preflights. Passing prerequisites is not task verification."""
import ctypes
import importlib.util
import shutil
import sys

from skycom import tools

LANES = tuple(tools.REQUIREMENTS) + ('browser',)


def desktop_session(quartz):
    """Read console state without requesting a grant or trying to unlock it."""
    session = quartz.CGSessionCopyCurrentDictionary()
    if not session:
        return False, 'no active GUI session detected'
    if session.get('CGSSessionScreenIsLocked', False):
        return False, 'screen is locked; unlock the Mac before using the pixel lane'
    if not session.get('kCGSSessionOnConsoleKey', False):
        return False, 'GUI session is not on the console'
    return True, 'unlocked console session'


def check(lane):
    """Return (name, passed, detail) rows. Never request permissions or start services."""
    if lane not in LANES:
        raise ValueError('unknown lane: ' + lane)
    rows = []
    def record(name, passed, detail):
        rows.append((name, bool(passed), detail))
    if lane == 'browser':
        installed = importlib.util.find_spec('playwright') is not None
        record('Playwright', installed, 'installed' if installed else 'install skycom[browser] and run python -m playwright install chromium')
        if installed:
            from skycom.browser import request
            try:
                response = request(['status'], timeout=2)
                record('browser session', response.get('ok') is True,
                       'live isolated browser replied' if response.get('ok') else 'session returned an error; inspect skycom browser status')
            except (OSError, ValueError) as exc:
                record('browser session', False, 'not responding; run skycom browser start (' + str(exc) + ')')
        return rows
    needs = tools.missing(lane)
    record('Python dependencies', not needs,
           'installed' if not needs else 'install ' + tools.install_hint(lane) + ' (missing ' + ', '.join(needs) + ')')
    if lane in ('pdffill', 'pdfstamp', 'pdfclean'):
        return rows
    mac = sys.platform == 'darwin'
    record('platform', mac, 'macOS' if mac else 'this lane requires macOS')
    if not mac:
        return rows
    if lane in ('ax', 'dlaya'):
        try:
            library = ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
            library.AXIsProcessTrusted.restype = ctypes.c_bool
            trusted = library.AXIsProcessTrusted()
            record('Accessibility', trusted, 'granted to this host' if trusted else 'grant the host terminal/app Accessibility in System Settings')
        except (OSError, AttributeError) as exc:
            record('Accessibility', False, str(exc))
    if lane in ('axmouse', 'axlocate') and not needs:
        import Quartz
        probe = Quartz.CGPreflightPostEventAccess if lane == 'axmouse' else Quartz.CGPreflightScreenCaptureAccess
        allowed = probe()
        usable, detail = desktop_session(Quartz)
        record('desktop session', usable, detail)
        name = 'event posting' if lane == 'axmouse' else 'Screen Recording'
        record(name, allowed, 'granted to this host' if allowed else 'grant ' + name + ' to the host terminal/app in System Settings')
    if lane == 'dlaya' and not needs:
        # Exercise the same serializer, service URL and response validator as actions,
        # with synthetic controls only. No AX control is enumerated or activated.
        from skycom.lanes.dlaya import decide
        try:
            op, _, row, ms = decide([
                {'node': 'probe', 'kind': 'click', 'label': 'SKYCOM READY'},
                {'node': 'other', 'kind': 'click', 'label': 'OTHER'}],
                'Click the button labelled exactly SKYCOM READY.')
            passed = op == 'CLICK' and row is not None and row.handle == 'probe'
            record('Laya inference', passed, f'synthetic decision {op} in {ms:.0f} ms; no action executed')
        except Exception as exc:
            record('Laya inference', False, 'decision service unavailable or invalid: ' + str(exc))
    if lane in ('ax', 'realbrowse'):
        record('Apple Events', False, 'not verified without contacting the target app; run an authorized read-only lane command')
    if lane == 'websecret':
        found = shutil.which('security')
        record('Keychain CLI', bool(found), found or 'macOS security command missing')
    return rows
