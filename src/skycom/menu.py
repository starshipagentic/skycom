"""Loopback-only interactive menu. Tasks run through the same CLI as the terminal."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import os
import secrets
import subprocess
import sys
import threading
import webbrowser


def serve(config_path, port=0, open_browser=True):
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    state = {'running': False, 'output': '', 'exit_code': None}
    child = [None]
    def execute(task):
        try:
            env = dict(os.environ, SKYCOM_CONFIG=str(config_path), PYTHONUNBUFFERED='1')
            process = subprocess.Popen([sys.executable, '-m', 'skycom', 'do', '--', task],
                                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       text=True, start_new_session=True)
            child[0] = process
            for line in process.stdout:
                with lock:
                    state['output'] = (state['output'] + line)[-100000:]
            with lock:
                state['exit_code'] = process.wait()
        except Exception as exc:
            with lock:
                state['output'] += str(exc)
                state['exit_code'] = 1
        finally:
            with lock:
                state['running'] = False
            child[0] = None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, data, mime='application/json'):
            body = data.encode() if isinstance(data, str) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header('Content-Type', mime + '; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            return self.headers.get('Host') == address and self.headers.get('Origin', origin) == origin

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {'error': 'Local menu only'})
            if self.path == '/':
                page = Path(__file__).with_name('menu.html').read_text()
                return self.reply(200, page, 'text/html')
            if self.path == '/state' and self.headers.get('X-Skycom-Token') == token:
                with lock:
                    snapshot = dict(state)
                snapshot['config'] = str(config_path)
                return self.reply(200, snapshot)
            self.reply(404, {})

        def do_POST(self):
            if not self.allowed() or self.headers.get('X-Skycom-Token') != token:
                return self.reply(403, {'error': 'Invalid menu session'})
            if self.path != '/run':
                return self.reply(404, {})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 16000:
                    raise ValueError('Task must be under 16 KB')
                data = json.loads(self.rfile.read(size))
                task = data.get('task')
                if not isinstance(task, str) or not task.strip():
                    raise ValueError('Enter a task')
            except (ValueError, AttributeError) as exc:
                return self.reply(400, {'error': str(exc)})
            with lock:
                if state['running']:
                    return self.reply(409, {'error': 'A task is already running'})
                state.update(running=True, output='', exit_code=None)
            threading.Thread(target=execute, args=(task,), daemon=True).start()
            self.reply(202, {'accepted': True})

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    address = '127.0.0.1:' + str(server.server_port)
    origin = 'http://' + address
    url = origin + '/#' + token
    print('SkyCom menu: ' + url, flush=True)
    print('Tasks use ' + str(config_path) + '. Ctrl+C closes the menu and stops its running task.', flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        import signal
        process = child[0]
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
        server.server_close()
    return 0


def main(argv, config_path):
    parser = argparse.ArgumentParser(prog='skycom --menu')
    parser.add_argument('--no-open', action='store_true', help='print the local URL without opening a browser')
    parser.add_argument('--port', type=int, default=0, help='local port; default chooses a free port')
    args = parser.parse_args(argv)
    return serve(config_path, args.port, not args.no_open)
