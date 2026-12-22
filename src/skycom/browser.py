"""Optional persistent Playwright lane. A private Unix socket owns an isolated browser session.

Start: skycom browser start [--headed] (or serve for foreground operation)
Then: skycom browser navigate URL | read [OFFSET] | click ROLE NAME | fill LABEL VALUE
      skycom browser select LABEL VALUE | check LABEL | uncheck LABEL | press KEY
      skycom browser tabs | tab ID | status | stop
The browser has its own temporary context, not the user's signed-in Chrome profile.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time


def socket_path():
    explicit = os.environ.get('SKYCOM_BROWSER_SOCKET')
    path = Path(explicit or str(Path.home() / '.cache/skycom/browser/control.sock'))
    if len(os.fsencode(path)) <= 100:
        return path
    if explicit:
        raise ValueError('SKYCOM_BROWSER_SOCKET exceeds the portable Unix socket path limit; choose a shorter path')
    # macOS limits AF_UNIX paths to 104 bytes. Keep long HOME directories usable
    # without merging their sessions or trusting a public writable socket parent.
    key = hashlib.sha256(os.fsencode(Path.home().resolve())).hexdigest()[:24]
    path = Path('/tmp') / ('skycom-browser-' + str(os.getuid()) + '-' + key) / 'control.sock'
    private_directory(path.parent)  # Also checked by clients before connecting.
    return path


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError(f'browser socket directory must be owned by you with mode 700: {path}')


def receive(conn):
    data = bytearray()
    while not data.endswith(b'\n'):
        chunk = conn.recv(65536)
        if not chunk:
            raise ValueError('connection closed before response')
        data.extend(chunk)
        if len(data) > 1024 * 1024:
            raise ValueError('request exceeds 1 MiB')
    return json.loads(data)


from skycom.desktop_lease import session as desktop_session


@desktop_session
def request(args, path=None, timeout=40):
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(timeout)
        conn.connect(str(path or socket_path()))
        conn.sendall(json.dumps({'args': args}).encode() + b'\n')
        return receive(conn)


@desktop_session
def request_private(args, secret, path, timeout=40):
    """Owner-only IPC envelope; secret is not part of command arguments or replies."""
    path=Path(path);private_directory(path.parent)
    st=path.lstat()
    if not stat.S_ISSOCK(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode & 0o077:
        raise ValueError('Private browser socket must be owner-only')
    if not isinstance(secret,str) or not secret or len(secret)>8192:
        raise ValueError('Invalid private input size')
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(timeout);conn.connect(str(path))
        conn.sendall(json.dumps({'args':args,'private_input':secret}).encode()+b'\n')
        return receive(conn)


def start(path=None, headed=False, timeout=30):
    """Start an owned detached server, returning only after a live status reply."""
    path = Path(path or socket_path())
    private_directory(path.parent)
    if path.exists() or path.is_symlink():
        try:
            reply = request(['status'], path, timeout=2)
        except (OSError, ValueError) as exc:
            raise RuntimeError(f'existing browser socket is unresponsive: {path}; '
                               'verify its owner process before removing it') from exc
        if headed and reply.get('ok') and not reply.get('result', {}).get('headed'):
            raise RuntimeError('existing session is headless; stop it before starting headed '
                               '(stopping discards its open page)')
        return reply
    env = dict(os.environ, SKYCOM_BROWSER_SOCKET=str(path))
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1]) + os.pathsep + env.get('PYTHONPATH', '')
    command = [sys.executable, '-m', 'skycom.browser', 'serve']
    if headed:
        command.append('--headed')
    with tempfile.NamedTemporaryFile(prefix='server-', suffix='.log', dir=path.parent,
                                     delete=False) as log:
        logfile = Path(log.name)
        proc = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError('browser startup failed: ' + logfile.read_text()[-4000:])
        try:
            reply = request(['status'], path, timeout=1)
            if reply.get('ok'):
                threading.Thread(target=proc.wait, daemon=True).start()
                reply['log'] = str(logfile)
                return reply
        except (OSError, ValueError):
            pass
        time.sleep(.05)
    # Only terminate the process created by this call; never an existing session.
    os.killpg(proc.pid, signal.SIGTERM)
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()
    raise RuntimeError(f'browser startup timed out; see {logfile}')


def dispatch(page, args):
    if not args:
        raise ValueError('missing browser command')
    verb, *values = args
    if verb == 'verify' and len(values) == 1:
        from skycom.outcomes import browser_check
        return browser_check(page, json.loads(values[0]))
    offset = 0
    if verb == 'read' and len(values) == 1 and values[0].isascii() and values[0].isdigit():
        offset = int(values.pop())
    counts = {'navigate': 1, 'read': 0, 'click': 2, 'fill': 2, 'select': 2,
              'check': 1, 'uncheck': 1, 'press': 1}
    if verb == 'click' and len(values) == 1:
        name = values[0]
        buttons = page.get_by_role('button', name=name, exact=True).count()
        links = page.get_by_role('link', name=name, exact=True).count()
        if buttons + links > 1:
            raise ValueError('ambiguous button/link name; specify click ROLE NAME')
        values.insert(0, 'link' if links == 1 else 'button')
    if verb not in counts or len(values) != counts[verb]:
        raise ValueError('usage: navigate URL | read [OFFSET] | click ROLE NAME | fill LABEL VALUE | '
                         'select LABEL VALUE | check LABEL | uncheck LABEL | press KEY')
    if verb == 'navigate':
        from urllib.parse import urlsplit
        if urlsplit(values[0]).scheme not in ('http', 'https', 'file'):
            raise ValueError('navigate expects an http, https or file URL')
        page.goto(values[0], wait_until='domcontentloaded')
    elif verb == 'click':
        page.get_by_role(values[0], name=values[1], exact=True).click()
    elif verb == 'fill':
        page.get_by_label(values[0], exact=True).fill(values[1])
    elif verb == 'select':
        page.get_by_role('combobox', name=values[0], exact=True).select_option(label=values[1])
    elif verb in ('check', 'uncheck'):
        page.get_by_label(values[0], exact=True).set_checked(verb == 'check')
    elif verb == 'press':
        page.keyboard.press(values[0])
    # Read after every action; caller still must verify the requested result.
    snapshot = page.locator('body').aria_snapshot()
    if offset > len(snapshot):
        raise ValueError('read offset is beyond the current snapshot; start with read again')
    end = min(offset + 16000, len(snapshot))
    return {'url': page.url, 'title': page.title(),
            'snapshot_offset': offset, 'snapshot_chars': len(snapshot),
            'next_offset': end if end < len(snapshot) else None,
            'snapshot': snapshot[offset:end]}


def serve(path=None, headed=False, *, context_options=None):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError('install the browser extra: pip install "skycom[browser]"; '
                           'then python -m playwright install chromium') from exc
    path = Path(path or socket_path())
    private_directory(path.parent)
    # Never delete an existing socket: it may belong to another live session.
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(str(path))
        os.chmod(path, 0o600)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=not headed)
                context = browser.new_context(**(context_options or {}))
                context.set_default_timeout(10000)
                context.set_default_navigation_timeout(30000)
                session_id = __import__("uuid").uuid4().hex
                tabs = {}
                def register(new_page):
                    # Session-local IDs never shift or get reused after a tab closes.
                    tabs[len(tabs) + 1] = new_page
                context.on('page', register)
                page = context.new_page()
                server.listen(4)
                print(f'Browser ready: {path} (isolated session)', flush=True)
                stopping = False
                while not stopping:
                    conn, _ = server.accept()
                    with conn:
                        conn.settimeout(40)
                        start = time.monotonic()
                        private_message=False;incoming=None
                        try:
                            incoming=receive(conn)
                            private_message='private_input' in incoming
                            args = incoming['args']
                            if private_message and (not args or args[0]!='private_fill'):
                                raise ValueError('Invalid private input operation')
                            if not isinstance(args, list) or not all(isinstance(x, str) for x in args):
                                raise ValueError('args must be a list of strings')
                            if args and args[0]=='private_fill':
                                if not private_message or len(args)!=5 or args[1]!=session_id:
                                    raise ValueError('Invalid private browser binding')
                                candidate=tabs.get(int(args[2]))
                                if candidate is None or candidate.is_closed():raise ValueError('Assigned browser tab is closed')
                                from skycom.structured_browser import private_dispatch
                                result=private_dispatch(candidate,args[3],json.loads(args[4]),incoming.pop('private_input'))
                            elif args == ['stop']:
                                stopping = True
                                result = {'stopped': True}
                            elif args and args[0] == 'structured':
                                if len(args) != 6 or args[1] != session_id:
                                    raise ValueError('structured browser session changed; cannot resume into a replacement')
                                candidate = tabs.get(int(args[2]))
                                if candidate is None or candidate.is_closed():
                                    raise ValueError('assigned browser tab is closed')
                                from skycom.structured_browser import dispatch as structured_dispatch
                                result = structured_dispatch(candidate, args[3], args[4], json.loads(args[5]))
                            elif args == ['tabs']:
                                # title() pumps Playwright events, including pending popups.
                                listing = []
                                for tab_id, candidate in list(tabs.items()):
                                    if candidate.is_closed(): continue
                                    try: title = candidate.title()
                                    except Exception:
                                        if candidate.is_closed(): continue
                                        raise
                                    listing.append({'id': tab_id, 'active': candidate is page,
                                                    'url': candidate.url, 'title': title})
                                # Include pages registered while the round trips above ran.
                                known = {item['id'] for item in listing}
                                for tab_id, candidate in list(tabs.items()):
                                    if tab_id not in known and not candidate.is_closed():
                                        listing.append({'id': tab_id, 'active': candidate is page,
                                                        'url': candidate.url, 'title': candidate.title()})
                                result = {'tabs': listing}
                            elif args and args[0] == 'tab':
                                if len(args) != 2 or not args[1].isascii() or not args[1].isdigit():
                                    raise ValueError('usage: tab ID (use tabs to list IDs)')
                                candidate = tabs.get(int(args[1]))
                                if candidate is None or candidate.is_closed():
                                    raise ValueError('tab ID is unknown or closed; use tabs')
                                candidate.wait_for_load_state('domcontentloaded')
                                result = dispatch(candidate, ['read'])
                                page = candidate
                                result['tab_id'] = int(args[1])
                            elif args == ['status']:
                                # A live socket alone does not prove Chromium is alive.
                                # A protocol round trip also pumps pending disconnect events.
                                try:
                                    page.title()
                                    if page.is_closed() or not browser.is_connected():
                                        raise RuntimeError('page or browser closed')
                                except Exception as exc:
                                    raise RuntimeError('browser session unavailable; run skycom browser stop, '
                                                       'then skycom browser start to open a new empty session') from exc
                                result = {'ready': True, 'pid': os.getpid(),
                                          'headed': headed, 'session': 'isolated', 'session_id': session_id, 'socket': str(path)}
                            else:
                                result = dispatch(page, args)
                                result['tab_id'] = next(ident for ident, candidate in tabs.items() if candidate is page)
                            reply = {'ok': True, 'result': result}
                        except Exception as exc:
                            reply = {'ok': False, 'error': 'Private browser operation failed; refresh the bound page and input' if private_message else str(exc)}
                        incoming=None
                        reply['seconds'] = round(time.monotonic() - start, 4)
                        try:
                            conn.sendall(json.dumps(reply).encode() + b'\n')
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                context.close()
                browser.close()
        finally:
            path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv).args
    try:
        if args and args[0] == 'serve':
            if args[1:] not in ([], ['--headed']):
                raise ValueError('usage: skycom browser serve [--headed]')
            serve(headed='--headed' in args)
            return 0
        if args and args[0] == 'start':
            if args[1:] not in ([], ['--headed']):
                raise ValueError('usage: skycom browser start [--headed]')
            result = start(headed='--headed' in args)
            print(json.dumps(result, ensure_ascii=False))
            return 0 if result['ok'] else 1
        result = request(args)
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result['ok'] else 1
    except Exception as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
