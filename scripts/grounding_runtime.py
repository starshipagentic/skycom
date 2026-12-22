#!/usr/bin/env python3
"""Foreground lifecycle for the reviewed grounding service and its SSH tunnel."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.request
from winnow_runtime import port,available_port,tunnel

REVISION='a3c224bdd97ed6de15baef3524eb590c480e0d78'
FILES={'grounding_eval.py','grounding_server.py','kv-ground-refusal-prompt.json'}


def ready(number):
    base=f'http://127.0.0.1:{number}'
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):raise ValueError('health redirects refused')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(base+'/health',timeout=2) as response:
        body=response.read(65537)
    if len(body)>65536:raise ValueError('health response too large')
    health=json.loads(body)
    if not isinstance(health,dict) or health.get('ready') is not True or health.get('protocol')!='skycom-grounding-v1' or health.get('revision')!=REVISION or health.get('executes_actions') is not False:
        raise RuntimeError('endpoint is not the expected ready grounding service')
    return dict(health,endpoint=base)


def plan(args):
    root=args.runtime.expanduser().resolve()
    manifest=json.loads((root/'runtime-manifest.json').read_text())
    if manifest.get('model_revision')!=REVISION or set(manifest.get('files',{}))!=FILES:
        raise ValueError('runtime manifest does not describe the reviewed service')
    for name,digest in manifest['files'].items():
        path=root/name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('runtime file differs from manifest: '+name)
    # Preserve the venv launcher path: resolving its symlink selects base Python
    # and loses the environment containing the vision dependencies.
    python=args.python.expanduser().absolute();manager=args.manager.expanduser().absolute()
    if not python.is_file() or not manager.is_file():raise ValueError('runtime Python or storage manager is missing')
    return [str(manager),'storage','run',args.asset,'--',str(python),str(root/'grounding_server.py'),
            '--prompt',str(root/'kv-ground-refusal-prompt.json'),'--port',str(args.port)]


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    serve=sub.add_parser('serve');serve.add_argument('--runtime',type=Path,required=True)
    serve.add_argument('--python',type=Path,required=True);serve.add_argument('--manager',type=Path,required=True)
    serve.add_argument('--asset',default='KV-Ground-8B-a3c224bdd97ed6de');serve.add_argument('--port',type=port,default=64823)
    serve.add_argument('--dry-run',action='store_true')
    link=sub.add_parser('tunnel');link.add_argument('host');link.add_argument('--local-port',type=port,default=18097);link.add_argument('--remote-port',type=port,default=64823)
    status=sub.add_parser('status');status.add_argument('--port',type=port,default=18097)
    args=p.parse_args()
    try:
        if args.action=='status':print(json.dumps(ready(args.port)));return 0
        if args.action=='tunnel':return tunnel(args,check_ready=ready)
        command=plan(args)
        if args.dry_run:print(json.dumps({'command':command,'loads_weights':False}));return 0
        available_port(args.port)
        os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
        os.execv(command[0],command)
    except KeyboardInterrupt:return 130
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as exc:
        print('grounding runtime: '+str(exc),file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
