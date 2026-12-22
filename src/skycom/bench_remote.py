"""Stdlib-only Bertha worker; executed over SSH, never on the desktop host.

Owns only its dedicated server. Existing services and model files are read-only.
"""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import socket
import subprocess
import sys
import time

STATE = Path.home()/'.local/state/skycom/bench'
ROOTS = ['/Volumes/T7/Model-Library/GGUF', '/Volumes/T7/Model-Library/Skycom',
         '/Users/MacBook/dev/gguf']
BINARY = '/Users/MacBook/dev/llama.cpp-decision/build/bin/llama-server'


def memory():
    raw = subprocess.check_output(['vm_stat'], text=True)
    page = int(re.search(r'page size of (\d+)', raw)[1])
    values = {k: int(v) for k, v in re.findall(r'^([^:]+):\s+(\d+)\.', raw, re.M)}
    return {'available_estimate': page*sum(values.get(k, 0) for k in
            ['Pages free', 'Pages inactive', 'Pages speculative']),
            'total': int(subprocess.check_output(['sysctl','-n','hw.memsize'])),
            'method': 'free + inactive + speculative pages; conservative admission estimate'}


def digest(path):
    path=Path(path)
    stat=path.stat()
    key=hashlib.sha256(json.dumps([str(path),stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns]).encode()).hexdigest()
    cache=STATE/'hashes'/key
    if cache.is_file():return cache.read_text().strip()
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(8*1024*1024), b''): h.update(b)
    value=h.hexdigest()
    cache.parent.mkdir(parents=True,exist_ok=True,mode=0o700);cache.write_text(value)
    return value


def inventory(hash_files=False):
    models, seen = [], set()
    for root in ROOTS:
        if not Path(root).is_dir(): continue
        for source in sorted(Path(root).rglob('*.gguf')):
            path = source.resolve()
            stat = path.stat()
            key = (stat.st_dev, stat.st_ino)
            if key in seen: continue
            seen.add(key)
            complete = 'incoming' not in source.parts and stat.st_size > 1024
            item = {'id': path.stem, 'path': str(path), 'bytes': stat.st_size,
                    'mtime_ns': stat.st_mtime_ns, 'state': 'candidate' if complete else 'incomplete',
                    'license': 'unverified; retain original model provenance', 'protocol': 'unprobed'}
            if hash_files and complete: item['sha256'] = digest(path)
            models.append(item)
    excluded=[]
    root=Path('/Volumes/T7/Model-Library/Skycom')
    for folder in sorted(root.iterdir()) if root.is_dir() else []:
        weights=list(folder.rglob('*.safetensors')) if folder.is_dir() else []
        if weights and not list(folder.rglob('*.gguf')):
            excluded.append({'id':folder.name,'bytes':sum(p.stat().st_size for p in weights),
                'reason':'Native safetensors/adapter asset; not compatible with this GGUF JEV runtime. No conversion or native-role score claimed.'})
    return {'host': socket.gethostname(), 'memory': memory(), 'runtime': BINARY,
            'models': models, 'excluded_assets':excluded, 'roots': ROOTS}


def supervise(args):
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (STATE/'gpu.lock').open('a') as lock:
        try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('another Skycom benchmark owns the GPU lease')
        return supervise_locked(args)


def supervise_locked(args):
    path = Path(args['path']).resolve()
    if not path.is_file() or not any(path.is_relative_to(Path(r).resolve()) for r in ROOTS):
        raise ValueError('model is not in the inventoried model roots')
    if 'incoming' in path.parts: raise ValueError('incoming model is not eligible')
    mem = memory()
    required = int(path.stat().st_size*1.35) + 10*1024**3
    if mem['available_estimate'] < required:
        raise RuntimeError('memory admission blocked: need %d, available estimate %d' % (required, mem['available_estimate']))
    # Do not compete with another actively computing inference worker.
    processes = subprocess.check_output(['ps','-axo','pid,pcpu,command'], text=True)
    busy = [line for line in processes.splitlines() if re.search(r'llama-server|winnow-server|ollama runner', line)
            and float(line.split()[1]) > 40]
    if busy: raise RuntimeError('another inference service is active; startup declined, no queue created')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    model_hash = digest(path)
    binary_hash = digest(BINARY)
    libraries = {str(p.resolve()):digest(p.resolve()) for p in Path(BINARY).parent.glob('*.dylib') if not p.is_symlink()}
    command = [BINARY, '-m', str(path), '--alias', args['id'], '--host', '127.0.0.1',
               '--port', str(port), '-ngl', '99', '-c', '4096', '-np', '1',
               '--decision-seqs', '8', '--jinja', '-fa', 'on', '--offline', '--fit', 'off', '--cache-ram', '0', '-lv', '5', '--cors-origins', '']
    record = {'token': args['token'], 'worker_pid': os.getpid(), 'port': port, 'model': args['id'],
              'model_sha256': model_hash, 'runtime_sha256': binary_hash, 'library_sha256': libraries, 'command': command,
              'memory_before': mem, 'status': 'starting', 'started': time.time()}
    record_path = STATE/(args['token']+'.json')
    def save():
        temp = record_path.with_suffix('.tmp'); temp.write_text(json.dumps(record)); temp.replace(record_path)
    save()
    child = None
    def stop(*_): raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM, stop)
    try:
        with (STATE/(args['token']+'.server.log')).open('w') as log:
            child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
            record.update(server_pid=child.pid, status='running'); save()
            # Lease must not outlive an abandoned desktop runner indefinitely.
            deadline = time.monotonic()+7200
            while child.poll() is None and time.monotonic() < deadline:
                if memory()['available_estimate'] < 8*1024**3:
                    record['stop_reason']='available memory fell below 8 GiB reserve; stopping only owned runtime'
                    save();break
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        if child and child.poll() is None:
            child.terminate()
            try: child.wait(timeout=15)
            except subprocess.TimeoutExpired: child.kill(); child.wait()
        record.update(status='stopped', exit_code=child.returncode if child else None); save()


def main(args):
    op = args['op']
    if op == 'inventory': return inventory(args.get('hash', False))
    if op == 'preflight':
        return {'memory': memory(), 'runtime_exists': Path(BINARY).is_file(),
                'host': socket.gethostname()}
    if op == 'supervise': supervise(args); return {}
    if not re.fullmatch('[a-f0-9]{32}', args['token']): raise ValueError('invalid lease token')
    STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    record_path = STATE/(args['token']+'.json')
    if op == 'start':
        # Execute the versioned source uploaded by this caller; concurrent
        # callers must not overwrite a shared worker.py before it starts.
        worker = Path(__file__).resolve()
        args['op'] = 'supervise'
        with (STATE/(args['token']+'.worker.log')).open('w') as log:
            p = subprocess.Popen([sys.executable, str(worker), json.dumps(args)], stdin=subprocess.DEVNULL,
                                 stdout=log, stderr=log, start_new_session=True)
        (STATE/(args['token']+'.pid')).write_text(str(p.pid))
        return {'worker_pid': p.pid, 'token': args['token']}
    if op == 'status':
        record = json.loads(record_path.read_text()) if record_path.exists() else {'status':'preparing'}
        worker_log=STATE/(args['token']+'.worker.log')
        record['worker_log'] = worker_log.read_text()[-2000:] if worker_log.exists() else ''
        if not record_path.exists():
            pid_path=STATE/(args['token']+'.pid')
            if pid_path.exists():
                pid=int(pid_path.read_text())
                process=subprocess.run(['ps','-p',str(pid),'-o','args='],capture_output=True,text=True)
                alive=process.returncode==0 and args['token'] in process.stdout
                record.update(worker_pid=pid,worker_alive=alive)
                if not alive:record.update(status='stopped',startup_failed=True)
            else:record['status']='not_started'
        log = STATE/(args['token']+'.server.log')
        text = log.read_text(errors='replace') if log.exists() else ''
        record['server_log_tail'] = text[-4000:]
        record['gpu_evidence'] = [line for line in text.splitlines() if 'offloaded' in line or 'Metal' in line and 'buffer' in line]
        return record
    if op == 'stop':
        pid_path=STATE/(args['token']+'.pid')
        if pid_path.exists():
            pid=int(pid_path.read_text())
            command = subprocess.run(['ps','-p',str(pid),'-o','args='],capture_output=True,text=True).stdout
            if args['token'] in command:
                try:os.kill(pid, signal.SIGTERM)
                except ProcessLookupError:pass
        return {'stopped_lease': args['token']}
    raise ValueError('unknown remote operation')


if __name__ == '__main__':
    print(json.dumps(main(json.loads(sys.argv[1]))))
