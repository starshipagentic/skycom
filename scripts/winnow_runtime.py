#!/usr/bin/env python3
"""Explicit foreground recovery for the tested Winnow runtime and SSH tunnel.
No downloads, global settings, launch agents, PID-based kills, or service takeover.
"""
import argparse
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

REVISION = 'a50c7d0d8cbc5c3ba34987c5c23ea114e44ce6b5'


def port(value):
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError('port must be 1..65535')
    return number


def available_port(number):
    with socket.socket() as probe:
        # Match server restart semantics: TIME_WAIT is not a live listener.
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:probe.bind(('127.0.0.1',number))
        except OSError as exc:raise RuntimeError(f'127.0.0.1:{number} is already occupied; inspect it, do not replace it') from exc


def ready(number):
    base=f'http://127.0.0.1:{number}'
    with urllib.request.urlopen(base+'/health',timeout=2) as response:
        health=json.load(response)
    with urllib.request.urlopen(base+'/v1/models',timeout=2) as response:
        models=json.load(response)
    if health.get('status')!='ok' or not any(row.get('id')=='Winnow-12B' for row in models.get('data',[])):
        raise RuntimeError('endpoint is not a healthy advertised Winnow-12B service')
    return {'ready':True,'endpoint':base,'model':'Winnow-12B'}


def serve(args):
    runtime=args.runtime.expanduser().resolve();storage=args.storage.expanduser().resolve()
    model=storage/'Model-Library/Skycom/Winnow-12B/Winnow-12B-Q8_0.gguf'
    if not os.path.ismount(storage):raise RuntimeError('model storage is not mounted: '+str(storage))
    if not model.resolve().is_relative_to(storage):raise RuntimeError('model resolves outside mounted storage')
    revision=subprocess.check_output(['git','-C',str(runtime),'rev-parse','HEAD'],text=True).strip()
    if revision!=REVISION:raise RuntimeError('runtime revision differs from the tested pin')
    if subprocess.run(['git','-C',str(runtime),'diff','--quiet','HEAD','--']).returncode:
        raise RuntimeError('runtime tracked source has local changes')
    if not (runtime/'.build/bin/winnow-server').is_file():raise RuntimeError('build the pinned runtime first')
    command=[sys.executable,str(runtime/'scripts/serve.py'),'--model',str(model),'--target','q8',
             '--text-only','--context','8192','--host','127.0.0.1','--port',str(args.port)]
    if args.dry_run:command.append('--dry-run')
    else:available_port(args.port)
    # Upstream --target q8 verifies every model byte against its pinned manifest,
    # including on --dry-run. No model download or speculative fallback is enabled.
    os.chdir(runtime)
    manager = getattr(args, 'storage_manager', None)
    if manager:
        manager = manager.expanduser().resolve()
        configuration = Path(os.environ.get('SKYCOM_STORAGE_CONFIG', str(Path.home()/'.config/skycom/storage.json')))
        configured_root = Path(json.loads(configuration.read_text())['fast']['path']).resolve()
        if configured_root/'Winnow-12B' != model.parent:
            raise RuntimeError('storage manager does not own this model directory')
        os.execv(str(manager), [str(manager), 'storage', 'run', 'Winnow-12B', '--'] + command)
    else:
        os.execv(sys.executable,command)


def tunnel(args,check_ready=ready):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.@-]*',args.host):
        raise ValueError('host must be an SSH alias or user@hostname, not SSH options')
    available_port(args.local_port)
    command=['ssh','-N','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes',
             '-o','ConnectTimeout=10','-o','ServerAliveInterval=15','-o','ServerAliveCountMax=3',
             '-L',f'127.0.0.1:{args.local_port}:127.0.0.1:{args.remote_port}',args.host]
    with tempfile.TemporaryFile() as log:
        child=subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=log)
        try:
            deadline=time.monotonic()+30
            last='not connected'
            while time.monotonic()<deadline:
                if child.poll() is not None:
                    log.seek(0);raise RuntimeError('SSH exited: '+log.read().decode(errors='replace')[-2000:])
                try:result=check_ready(args.local_port)
                except (OSError,ValueError,RuntimeError) as exc:last=str(exc)
                else:
                    print(json.dumps(dict(result,ssh_pid=child.pid)),flush=True)
                    return child.wait()
                time.sleep(.1)
            raise RuntimeError('tunnel did not reach the expected healthy service: '+last)
        finally:
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:child.kill();child.wait()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    server=sub.add_parser('serve',help='run on the machine with mounted weights and the built runtime')
    server.add_argument('--runtime',type=Path,default=Path.home()/'dev/skycom-winnow-runtime')
    server.add_argument('--storage',type=Path,default=Path('/Volumes/T7'))
    server.add_argument('--port',type=port,default=18091)
    server.add_argument('--storage-manager',type=Path,help='Skycom executable that holds a model lease for this foreground service')
    server.add_argument('--dry-run',action='store_true',help='verify source/model and print launch plan without loading weights')
    link=sub.add_parser('tunnel',help='run on the client; remains in foreground until Ctrl-C')
    link.add_argument('host');link.add_argument('--local-port',type=port,default=18092)
    link.add_argument('--remote-port',type=port,default=18091)
    status=sub.add_parser('status');status.add_argument('--port',type=port,default=18092)
    args=parser.parse_args()
    try:
        if args.action=='serve':return serve(args)
        if args.action=='tunnel':return tunnel(args)
        print(json.dumps(ready(args.port)));return 0
    except KeyboardInterrupt:return 130
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('winnow runtime: '+str(exc),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
