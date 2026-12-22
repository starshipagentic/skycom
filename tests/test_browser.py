"""Integration tests with a real Chromium; requires the optional browser extra."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from skycom.browser import request, private_directory, start


@unittest.skipUnless(importlib.util.find_spec('playwright'), 'optional Playwright is not installed')
class BrowserIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='skycom-pw-', dir='/tmp')
        cls.root = Path(cls.tmp.name)
        cls.sock = cls.root / 's'
        cls.fixture = cls.root / 'form.html'
        cls.fixture.write_text('''<!doctype html><title>Skycom fixture</title>
<label>Name <input id="name"></label>
<label>Speed <select id="speed"><option>Slow</option><option>Fast</option></select></label>
<label><input id="agree" type="checkbox">Agree</label>
<button onclick="setTimeout(() => { document.querySelector('#result').textContent = 'Saved ' + document.querySelector('#name').value + ' ' + document.querySelector('#speed').value + ' ' + document.querySelector('#agree').checked }, 100)">Save</button>
<button>Duplicate</button><button>Duplicate</button><div id="result" role="status">Unsaved</div>''')
        env = dict(os.environ, SKYCOM_BROWSER_SOCKET=str(cls.sock))
        cls.proc = subprocess.Popen([sys.executable, '-m', 'skycom.browser', 'serve'], env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        # Ready is emitted only once launch and page creation finish.
        import select
        if not select.select([cls.proc.stdout], [], [], 30)[0]:
            cls.proc.kill()
            raise RuntimeError('browser did not start')
        line = cls.proc.stdout.readline()
        if not line.startswith('Browser ready:'):
            cls.proc.kill()
            raise RuntimeError(line)

    @classmethod
    def tearDownClass(cls):
        try:
            request(['stop'], cls.sock)
            cls.proc.wait(timeout=10)
        finally:
            if cls.proc.poll() is None:
                cls.proc.kill()
            cls.proc.stdout.close()
            cls.tmp.cleanup()

    def test_structured_session_tab_origin_and_stale_reference(self):
        from skycom.structured_browser import Playwright
        request(['tab','1'],self.sock)
        request(['navigate',self.fixture.as_uri()],self.sock)
        session=request(['status'],self.sock)['result']['session_id']
        cfg={'browser_tab':1,'browser_origin':'file://','browser_session':session,'browser_socket':str(self.sock)}
        bridge=Playwright(cfg)
        obs=bridge.observe()
        ref=next(a['ref'] for a in obs['actions'] if a['label']=='Name')
        proposal={'op':'fill','ref':ref,'observation_id':obs['id'],'value':'Structured'}
        bridge.prepare(proposal);bridge.execute(proposal)
        self.assertTrue(bridge.verify([dict(kind='browser',url=self.fixture.as_uri(),selector='#name',value='Structured')])['passed'])
        bridge.observe()
        with self.assertRaisesRegex(ValueError,'stale'):bridge.execute(proposal)
        for change,error in [({'browser_session':'replacement'},'session changed'),
                             ({'browser_tab':99999},'closed'),({'browser_origin':'https://elsewhere.test'},'changed origin')]:
            with self.assertRaisesRegex(ValueError,error):Playwright(dict(cfg,**change)).observe()
        with self.assertRaisesRegex(ValueError,'unavailable'):
            bridge.execute({'op':'save_token'})

    def test_real_form_and_separate_readback(self):
        for args in [ ['navigate', self.fixture.as_uri()], ['fill', 'Name', 'Ada'],
                      ['select', 'Speed', 'Fast'], ['check', 'Agree'], ['click', 'Save'] ]:
            result = request(args, self.sock)
            self.assertTrue(result['ok'], (args, result))
        deadline = time.monotonic() + 2
        while True:
            result = request(['read'], self.sock)
            if 'Saved Ada Fast true' in result['result']['snapshot']:
                break
            self.assertLess(time.monotonic(), deadline, result)
            time.sleep(.02)
        self.assertEqual(result['result']['url'], self.fixture.as_uri())
        active=next(tab for tab in request(['tabs'],self.sock)['result']['tabs'] if tab['active'])
        self.assertEqual(result['result']['tab_id'],active['id'])

    def test_checkbox_on_and_off_are_idempotent(self):
        request(['navigate', self.fixture.as_uri()], self.sock)
        for verb, expected in [('check', True), ('check', True), ('uncheck', False), ('uncheck', False)]:
            result = request([verb, 'Agree'], self.sock)
            self.assertTrue(result['ok'], result)
            check = dict(kind='browser', url=self.fixture.as_uri(), selector='#agree', checked=expected)
            verified = request(['verify', json.dumps(check)], self.sock)
            self.assertTrue(verified['ok'], (verb, verified))
        result = request(['uncheck', 'Name'], self.sock)
        self.assertFalse(result['ok'])
        self.assertTrue(request(['read'], self.sock)['ok'])

    def test_ambiguous_action_fails(self):
        request(['navigate', self.fixture.as_uri()], self.sock)
        result = request(['click', 'button', 'Duplicate'], self.sock)
        self.assertFalse(result['ok'])
        self.assertIn('strict mode violation', result['error'])

    def test_unknown_command_does_not_close_session(self):
        self.assertFalse(request(['invented'], self.sock)['ok'])
        self.assertTrue(request(['read'], self.sock)['ok'])

    def test_fixed_outcome_rejects_quote_wrong_page_and_ambiguity(self):
        request(['navigate', self.fixture.as_uri()], self.sock)
        check = dict(kind='browser',url=self.fixture.as_uri(),selector='#result',text='Saved Ada Fast true')
        self.assertFalse(request(['verify',json.dumps(check)],self.sock)['ok'])
        wrong = dict(check,url='https://wrong.invalid/')
        self.assertFalse(request(['verify',json.dumps(wrong)],self.sock)['ok'])
        ambiguous = dict(check,selector='button',text='Duplicate')
        self.assertFalse(request(['verify',json.dumps(ambiguous)],self.sock)['ok'])
        for args in [['fill','Name','Ada'],['select','Speed','Fast'],['check','Agree'],['click','Save']]:
            self.assertTrue(request(args,self.sock)['ok'])
        for predicate in [dict(selector='#name',value='Ada'),dict(selector='#agree',checked=True)]:
            item=dict(kind='browser',url=self.fixture.as_uri(),**predicate)
            self.assertTrue(request(['verify',json.dumps(item)],self.sock)['ok'])
        result=request(['verify',json.dumps(check)],self.sock)
        self.assertTrue(result['ok'],result)
        self.assertTrue(result['result']['passed'])

    def test_socket_is_private(self):
        self.assertEqual(self.sock.stat().st_mode & 0o777, 0o600)

    def test_start_reuses_live_session_without_losing_page(self):
        request(['navigate', self.fixture.as_uri()], self.sock)
        status = start(self.sock)
        self.assertEqual(status['result']['pid'], self.proc.pid)
        self.assertEqual(request(['read'], self.sock)['result']['url'], self.fixture.as_uri())
        with self.assertRaisesRegex(RuntimeError, 'headless'):
            start(self.sock, headed=True)
        self.assertEqual(request(['status'], self.sock)['result']['pid'], self.proc.pid)

    def test_popup_tabs_have_stable_ids_and_explicit_selection(self):
        with tempfile.TemporaryDirectory(prefix='skycom-tabs-', dir='/tmp') as folder:
            root = Path(folder); sock = root / 's'
            detail = root / 'detail.html'
            detail.write_text('<title>Detail</title><p>Receipt Z84</p><button onclick="window.close()">Close detail</button>')
            main = root / 'main.html'
            main.write_text('<title>Orders</title><a href="detail.html" target="_blank">View receipt</a>'
                            '<button>Shared</button><a href="detail.html">Shared</a>')
            start(sock)
            try:
                self.assertTrue(request(['navigate', main.as_uri()], sock)['ok'])
                ambiguous = request(['click', 'Shared'], sock)
                self.assertFalse(ambiguous['ok'])
                self.assertIn('ambiguous', ambiguous['error'])
                self.assertTrue(request(['click', 'View receipt'], sock)['ok'])
                deadline = time.monotonic() + 3
                while True:
                    tabs = request(['tabs'], sock)['result']['tabs']
                    if len(tabs) == 2: break
                    self.assertLess(time.monotonic(), deadline, tabs)
                    time.sleep(.02)
                main_id = next(t['id'] for t in tabs if t['active'])
                detail_id = next(t['id'] for t in tabs if not t['active'])
                self.assertEqual(request(['read'], sock)['result']['url'], main.as_uri())
                for invalid in ('9999', '-1', '1.0'):
                    self.assertFalse(request(['tab', invalid], sock)['ok'])
                selected = request(['tab', str(detail_id)], sock)
                self.assertTrue(selected['ok'], selected)
                self.assertIn('Receipt Z84', request(['read'], sock)['result']['snapshot'])
                request(['click', 'Close detail'], sock)  # Post-action read sees a closed page.
                self.assertFalse(request(['tab', str(detail_id)], sock)['ok'])
                self.assertTrue(request(['tab', str(main_id)], sock)['ok'])
                self.assertTrue(request(['click', 'View receipt'], sock)['ok'])
                deadline = time.monotonic() + 3
                while True:
                    tabs = request(['tabs'], sock)['result']['tabs']
                    if len(tabs) == 2: break
                    self.assertLess(time.monotonic(), deadline, tabs)
                    time.sleep(.02)
                self.assertGreater(max(t['id'] for t in tabs), detail_id)
                self.assertFalse(request(['tab', str(detail_id)], sock)['ok'])
            finally:
                request(['stop'], sock)

    def test_long_snapshot_can_be_read_without_silent_loss(self):
        with tempfile.TemporaryDirectory(prefix='skycom-long-', dir='/tmp') as folder:
            root = Path(folder); sock = root / 's'; page = root / 'long.html'
            page.write_text('<title>Long page</title>' + '<p>Long text for pagination.</p>' * 1400
                            + '<p>Final code Q73</p>')
            start(sock)
            try:
                first = request(['navigate', page.as_uri()], sock)['result']
                self.assertGreater(first['snapshot_chars'], 16000)
                self.assertNotIn('Q73', first['snapshot'])
                chunks = [first['snapshot']]; offset = first['next_offset']
                while offset is not None:
                    part = request(['read', str(offset)], sock)
                    self.assertTrue(part['ok'], part)
                    self.assertEqual(part['result']['snapshot_offset'], offset)
                    chunks.append(part['result']['snapshot']); offset = part['result']['next_offset']
                joined = ''.join(chunks)
                self.assertEqual(len(joined), first['snapshot_chars'])
                self.assertIn('Final code Q73', joined)
                for invalid in ('-1', 'x', str(first['snapshot_chars'] + 1)):
                    self.assertFalse(request(['read', invalid], sock)['ok'])
            finally: request(['stop'], sock)

    def test_managed_start_and_stop(self):
        with tempfile.TemporaryDirectory(prefix='skycom-managed-', dir='/tmp') as root:
            sock = Path(root) / 's'
            result = start(sock)
            try:
                self.assertTrue(result['result']['ready'])
                self.assertTrue(request(['navigate', self.fixture.as_uri()], sock)['ok'])
                self.assertEqual(request(['status'], sock)['result']['pid'], result['result']['pid'])
            finally:
                request(['stop'], sock)
            deadline = time.monotonic() + 5
            while sock.exists() and time.monotonic() < deadline:
                time.sleep(.02)
            self.assertFalse(sock.exists())


    def test_crashed_browser_is_unhealthy_and_explicit_restart_recovers(self):
        import signal
        with tempfile.TemporaryDirectory(prefix='skycom-crash-', dir='/tmp') as root:
            sock = Path(root) / 's'
            initial = start(sock)
            pid = initial['result']['pid']
            try:
                rows = [line.strip().split(None, 2) for line in subprocess.check_output(
                    ['ps', '-axo', 'pid=,ppid=,command='], text=True).splitlines()]
                owned = {pid}
                for _ in range(8):
                    owned.update(int(r[0]) for r in rows if len(r) == 3 and int(r[1]) in owned)
                targets = [int(r[0]) for r in rows if len(r) == 3 and int(r[0]) in owned
                           and '--remote-debugging-pipe' in r[2] and '--type=' not in r[2]]
                self.assertEqual(len(targets), 1, targets)
                os.kill(targets[0], signal.SIGKILL)
                deadline = time.monotonic() + 5
                while True:
                    status = request(['status'], sock)
                    if not status['ok']: break
                    self.assertLess(time.monotonic(), deadline, status)
                    time.sleep(.02)
                self.assertIn('session unavailable', status['error'])
                self.assertFalse(start(sock)['ok'])  # Never silently replace lost state.
                self.assertFalse(request(['read'], sock)['ok'])
            finally:
                request(['stop'], sock)
            deadline = time.monotonic() + 5
            while sock.exists() and time.monotonic() < deadline: time.sleep(.02)
            self.assertFalse(sock.exists())
            recovered = start(sock)
            try:
                self.assertTrue(recovered['ok'])
                self.assertNotEqual(recovered['result']['pid'], pid)
                self.assertTrue(request(['navigate', self.fixture.as_uri()], sock)['ok'])
                self.assertTrue(request(['fill', 'Name', 'Recovered'], sock)['ok'])
                self.assertIn('Recovered', request(['read'], sock)['result']['snapshot'])
            finally:
                request(['stop'], sock)


class BrowserSecurity(unittest.TestCase):
    def test_start_never_deletes_unresponsive_socket(self):
        import socket
        with tempfile.TemporaryDirectory(prefix='skycom-stale-', dir='/tmp') as root:
            path = Path(root) / 's'
            with socket.socket(socket.AF_UNIX) as old:
                old.bind(str(path))
            inode = path.stat().st_ino
            with self.assertRaisesRegex(RuntimeError, 'unresponsive'):
                start(path)
            self.assertEqual(path.stat().st_ino, inode)

    def test_rejects_shared_directory(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d, 0o755)
            with self.assertRaises(RuntimeError):
                private_directory(Path(d))


class BrowserSocketPaths(unittest.TestCase):
    def test_long_home_uses_stable_private_short_path_without_sharing_sessions(self):
        from unittest.mock import patch
        from skycom.browser import socket_path
        with patch('skycom.browser.private_directory') as private:
            with patch.dict(os.environ,HOME='/tmp/'+('a'*120),SKYCOM_BROWSER_SOCKET=''):
                first=socket_path()
                self.assertEqual(first,socket_path())
                self.assertLessEqual(len(os.fsencode(first)),100)
                private.assert_called_with(first.parent)
            with patch.dict(os.environ,HOME='/tmp/'+('b'*120),SKYCOM_BROWSER_SOCKET=''):
                self.assertNotEqual(first,socket_path())

    def test_explicit_long_socket_is_rejected_without_relocating_it(self):
        from unittest.mock import patch
        from skycom.browser import socket_path
        with patch.dict(os.environ,SKYCOM_BROWSER_SOCKET='/tmp/'+('x'*110)):
            with self.assertRaisesRegex(ValueError,'choose a shorter path'):socket_path()

    def test_limit_counts_encoded_bytes_not_characters(self):
        from unittest.mock import patch
        from skycom.browser import socket_path
        with patch('skycom.browser.private_directory') as private:
            with patch.dict(os.environ,HOME='/tmp/'+('界'*30),SKYCOM_BROWSER_SOCKET=''):
                path=socket_path()
                self.assertLessEqual(len(os.fsencode(path)),100)
                private.assert_called_once_with(path.parent)

    def test_fallback_refuses_insecure_parent_before_client_connects(self):
        from unittest.mock import patch
        from skycom.browser import socket_path
        with patch('skycom.browser.private_directory',side_effect=RuntimeError('unsafe parent')):
            with patch.dict(os.environ,HOME='/tmp/'+('a'*120),SKYCOM_BROWSER_SOCKET=''):
                with self.assertRaisesRegex(RuntimeError,'unsafe parent'):socket_path()
