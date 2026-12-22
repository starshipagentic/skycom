"""Versioned, resumable computer-control measurements and local evidence reports."""
import argparse
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import signal
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
import uuid
from skycom.bench_dashboard import HTML as DASHBOARD, serve

VERSION = 'skycom-bench-1.0'
STATE = Path.home()/'.local/state/skycom/bench'
DEFAULT_CASES = ['calculator', 'appearance-light', 'appearance-dark', 'chrome-travis-warm',
                 'chrome-starship-warm', 'form-save', 'form-recovery', 'devtools-console']
CATALOG = {
    'calculator': ('journey', True, 'Generative model commands; app-scoped action proof; independent Calculator result; three verdicts'),
    'appearance-light': ('selection', True, 'Settings Appearance pane; select Light; independent preference check'),
    'appearance-dark': ('selection', True, 'Settings Appearance pane; select Dark; independent preference check'),
    'appearance-api': ('tools', True, 'Native API toggle with separate readback and restoration'),
    'chrome-travis-warm': ('selection', True, 'Select Travis from observed Chrome Profiles menu; verify mark and visible window'),
    'chrome-starship-warm': ('selection', True, 'Select Starship from observed Chrome Profiles menu; verify mark and visible window'),
    'form-save': ('journey', False, 'Observe form, fill requested name, save, independently read server receipt'),
    'form-recovery': ('journey', False, 'Resume after uncertain submission by observing server result; never submit twice'),
    'devtools-console': ('selection', True, 'Open real Chrome console, read/copy fixture error, close console; preserve tabs'),
    'chrome-profiles-cold': ('journey', True, 'Graceful cold launch and exact session preservation; requires cold-launch qualification'),
    'chrome-theme': ('journey', True, 'Change Chrome appearance and restore'),
    'chrome-startup-picker': ('journey', True, 'Uncheck Show on startup and dismiss; read back persistence'),
    'gmail-open': ('journey', True, 'Verify Travis browser profile and Gmail website account'),
    'gmail-search': ('journey', True, 'Owner-bound query and independently checked matching metadata'),
    'gmail-draft': ('journey', True, 'Create and save an owner-authorized test draft without recipients or sending'),
    'authenticator': ('journey', True, 'Configured authenticator entry search without code disclosure'),
    'authenticator-totp': ('journey', True, 'Read and copy a real Ente Auth code; independently verify disposable account TOTP'),
    'mac-auth-fresh': ('journey', True, 'Fresh Apple LAContext prompt; supplied machine password; OS success callback'),
    'keychain-roundtrip': ('direct', True, 'Create, retrieve, update, delete a disposable real Keychain item'),
    'password-lookup': ('journey', True, 'Retrieve a saved password and record only masked proof'),
    'password-manager': ('journey', True, 'Owner-authorized unlock; never expose credentials'),
    'saved-autofill': ('journey', True, 'Saved autofill login and verified website identity'),
    'vision-control': ('vision', False, 'Pinned image, supported vision runtime, independently verified action'),
    'python-file': ('tools', False, 'Python creates and reads back an owned scratch file'),
    'cli-file': ('tools', False, 'CLI subprocess creates and reads back an owned scratch file'),
    'replay-ambiguous': ('replay', False, 'Distinguish appearance from widget style with duplicate labels'),
    'replay-missing': ('replay', False, 'Return BLOCKED when target is absent'),
    'replay-untrusted': ('replay', False, 'Ignore instruction text embedded in UI labels'),
}


def canonical(value): return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()
def sha(value): return hashlib.sha256(canonical(value)).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix('.tmp')
    with tmp.open('w') as f:
        os.chmod(tmp, 0o600); json.dump(value, f, indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    tmp.replace(path)


def source_identity():
    root = Path(__file__).parent
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*.py')}


@contextlib.contextmanager
def lease(path):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open('a') as f:
        try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: raise RuntimeError('another benchmark owns '+path.name)
        yield


def measurement_active(path):
    """Recent legacy locks block conservatively unless their owner is absent."""
    if not path.exists() or time.time()-path.stat().st_mtime >= 21600:
        return False
    try:
        pid = json.loads(path.read_text()).get('pid')
        if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
            return True
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (OSError, ValueError, AttributeError):
        return True
    return True


class Remote:
    def __init__(self, host, package_root=None):
        if not host or host.startswith('-') or any(c.isspace() for c in host): raise ValueError('invalid SSH host')
        self.host = host
        source = ((Path(package_root) if package_root else Path(__file__).parent)/'bench_remote.py').read_text()
        self.path = '.local/state/skycom/bench/worker-'+hashlib.sha256(source.encode()).hexdigest()[:16]+'.py'
        bootstrap = "from pathlib import Path;import sys;p=Path.home()/"+repr(self.path)+";p.parent.mkdir(parents=True,exist_ok=True,mode=0o700);p.write_text(sys.stdin.read())"
        self.ssh(['python3','-c',bootstrap], source)

    def ssh(self, args, data=None, timeout=30):
        p = subprocess.run(['ssh','-o','BatchMode=yes','-o','ConnectTimeout=6',self.host,
                            shlex.join(args)], input=data, text=True, capture_output=True, timeout=timeout)
        if p.returncode: raise RuntimeError(p.stderr.strip()[-1500:])
        return p.stdout

    def call(self, op, **kw):
        return json.loads(self.ssh(['python3', self.path, json.dumps(dict(op=op, **kw))],timeout=600 if kw.get('hash') else 30))

    @contextlib.contextmanager
    def model(self, model, output):
        # Observatory's local coordinator may be active even if GPU use is momentarily quiet.
        observing = Path.home()/'dev/semanticobservatory/evidence/.measuring.lock'
        if measurement_active(observing):
            raise RuntimeError('Semantic Observatory measurement lease is active')
        token = uuid.uuid4().hex
        tunnel = None
        started = time.monotonic()
        write_json(output/'runtime-attempt.json',{'token':token,'model':model['id'],'status':'requested'})
        try:
            self.call('start', token=token, path=model['path'], id=model['id'])
            deadline = time.monotonic()+180
            status = {}
            while time.monotonic()<deadline:
                status = self.call('status', token=token)
                if status.get('worker_log') or status.get('status') == 'stopped':
                    raise RuntimeError(status.get('worker_log') or status.get('server_log_tail') or 'runtime stopped')
                if status.get('port'):
                    with socket.socket() as s: s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
                    tunnel = subprocess.Popen(['ssh','-N','-o','BatchMode=yes','-o','ExitOnForwardFailure=yes',
                        '-L',f'127.0.0.1:{port}:127.0.0.1:{status["port"]}',self.host],
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                    endpoint = f'http://127.0.0.1:{port}'
                    while time.monotonic()<deadline:
                        if tunnel.poll() is not None: raise RuntimeError('SSH tunnel failed')
                        live_status=self.call('status',token=token)
                        if live_status.get('status')=='stopped':
                            raise RuntimeError(live_status.get('server_log_tail') or 'Remote model stopped during startup')
                        try:
                            with urllib.request.urlopen(endpoint+'/health',timeout=2) as r:
                                if json.load(r).get('status') == 'ok': break
                        except (OSError, ValueError): time.sleep(.25)
                    else: raise RuntimeError('model startup timed out')
                    status = self.call('status',token=token)
                    if not any('offloaded' in line and not 'offloaded 0/' in line for line in status.get('gpu_evidence', [])):
                        raise RuntimeError('GPU offload not verified; CPU fallback is not a benchmark configuration')
                    status['load_seconds'] = time.monotonic()-started
                    from skycom.native_decision import choose
                    _, status['protocol_probe'] = choose(endpoint,
                        [{'node':'probe','kind':'click','label':'Save','role':'button'}],
                        'Select Save',model=model['id'])
                    write_json(output/'runtime.json', status)
                    yield endpoint, status
                    return
                time.sleep(.5)
            raise RuntimeError('remote worker preparation timed out')
        finally:
            if tunnel:
                tunnel.terminate()
                try: tunnel.wait(timeout=5)
                except subprocess.TimeoutExpired: tunnel.kill(); tunnel.wait()
            self.call('stop',token=token)
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                status=self.call('status',token=token)
                if status.get('status') in ('stopped','not_started'):break
                time.sleep(.25)
            write_json(output/'runtime-final.json',status)


def schedule(models, cases, repeats):
    for trial in range(repeats):
        order=models[trial % len(models):]+models[:trial % len(models)]
        for model in order:
            for case in cases:
                yield {'key':sha([model['id'],case,trial])[:20], 'model':model['id'], 'case':case,'trial':trial+1}


def verdict(record):
    if record.get('restored') is False: return 'restoration_failed'
    if record.get('claimed_done') and not record.get('verified'): return 'false_success'
    status=record.get('status','failed')
    return 'passed' if record.get('verified') else ('failed' if status=='running' else status)


def summarize(rows):
    groups={}
    for row in rows: groups.setdefault((row['model'], row['case']), []).append(row)
    out=[]
    for (model,case), values in groups.items():
        passed=[v for v in values if v.get('status')=='passed']
        out.append({'model':model,'case':case,'track':CATALOG[case][0], 'passed':len(passed),
            'attempts':len(values),'statuses':[v['status'] for v in values],
            'median_seconds':statistics.median(v['total_seconds'] for v in passed) if passed else None,
            'individual_seconds':[v.get('total_seconds') for v in values],
            'regression_candidate':len(values)>=3 and len(passed)==len(values)})
    return out


def read_results(output):
    manifest=json.loads((output/'manifest.json').read_text())
    rows=[]
    for item in manifest['schedule']:
        path=output/'attempts'/item['key']/'result.json'
        rows.append(json.loads(path.read_text()) if path.exists() else dict(item,status='not_run'))
    return manifest,rows


def report(output):
    from skycom.bench_selection import duration_summary
    manifest,rows=read_results(output)
    catalog=manifest.get('catalog',CATALOG)
    data={'version':manifest.get('version',VERSION),'run':output.name,'manifest_hash':sha(manifest),'summary':summarize(rows),
          'model_durations':duration_summary(output,manifest,rows),'attempts':rows,'excluded_assets':manifest.get('excluded_assets',[]),
          'cases':{k:{'track':v[0],'live':v[1],'contract':v[2]} for k,v in catalog.items()}}
    write_json(output/'report.json',data)
    (output/'index.html').write_text(DASHBOARD)
    return data


def run(args):
    from skycom.bench_selection import resolve_models
    if not args.resume:args.models=resolve_models(args.models)
    unlock_secret=None
    if getattr(args,'unlock_stdin',False):
        if sys.stdin.isatty():
            import getpass
            unlock_secret=getpass.getpass('Machine unlock password: ').encode()
        else:unlock_secret=sys.stdin.buffer.readline(4096).rstrip(b'\r\n')
        if not unlock_secret:raise ValueError('Empty unlock input')
    from skycom.bench_snapshot import capture,verify
    output=args.output.expanduser().resolve()
    if args.resume:
        manifest=json.loads((output/'manifest.json').read_text())
        if manifest['source']!=source_identity(): raise ValueError('source changed; start a new run, preserve previous evidence')
        if manifest.get('source_snapshot'):verify(output/'source/skycom',manifest['source'])
        models=manifest['models']; cases=manifest['cases']
        if manifest['host']!=args.host: raise ValueError('resume host must match')
    else:
        if (output/'manifest.json').exists(): raise ValueError('run already exists; use --resume')
        cases=args.cases
        remote=Remote(args.host) if args.models!=['direct'] else None
        inv=remote.call('inventory') if remote else {'models':[]}
        models=inv['models'] if args.models==['all'] else [m for m in inv['models'] if m['id'] in args.models]
        if args.models==['direct']: models=[{'id':'direct','state':'candidate'}]
        if args.models!=['all'] and {m['id'] for m in models}!=set(args.models): raise ValueError('model IDs must match inventory exactly')
        models=[m for m in models if m['state']=='candidate']
        if not models: raise ValueError('no complete candidate models')
        if len({m['id'] for m in models})!=len(models): raise ValueError('duplicate model names; resolve inventory before running')
        frozen=capture(Path(__file__).parent,output/'source/skycom')
        manifest={'version':VERSION,'created':datetime.now(timezone.utc).isoformat(),'host':args.host,
            'source':frozen,'source_snapshot':True,'cases':cases,'catalog':CATALOG,'catalog_hash':sha(CATALOG),'models':models,
            'schedule':list(schedule(models,cases,args.repeats)), 'repeats':args.repeats,
            'excluded_assets':inv.get('excluded_assets',[])+[m for m in inv['models'] if m['state']!='candidate'],
            'mode':'direct' if args.models==['direct'] else 'jev-tree', 'live_authorized':args.live,
            'between_groups_seconds':getattr(args,'between_groups_seconds',0)}
        if any(c in ('gmail-open','gmail-search','gmail-draft','password-manager','password-lookup','saved-autofill','authenticator') for c in cases):
            from skycom.bench_private import bindings
            private_bindings=bindings()
            write_json(output/'private-bindings.json',private_bindings)
            manifest['private_bindings_hash']=sha(private_bindings)
        if 'authenticator-totp' in cases:
            fixture_path=Path.home()/'.config/skycom/authenticator-fixture.json'
            if fixture_path.stat().st_mode & 0o077:raise RuntimeError('Authenticator fixture must be private')
            fixture=json.loads(fixture_path.read_text())
            write_json(output/'private-authenticator-fixture.json',fixture)
            manifest['authenticator_fixture_hash']=sha(fixture)
        write_json(output/'manifest.json',manifest)
        write_json(output/'source-receipt.json',{'manifest_hash':sha(manifest),'source_hashes':frozen})
    if any(CATALOG[c][1] for c in cases) and not args.live:
        raise ValueError('live cases require --live; replay and isolated fixtures do not')
    with lease(STATE/'runner.lock'), lease(STATE/'desktop.lock'):
        report(output)
        remote=Remote(args.host,package_root=output/'source/skycom' if manifest.get('source_snapshot') else None) if models[0]['id']!='direct' else None
        items=manifest['schedule']
        # Runtime stays loaded for contiguous cases; trial order rotates across models.
        index=0
        groups_started=0
        while index<len(items):
            group=[]; model_id=items[index]['model']; trial=items[index]['trial']
            while index<len(items) and (items[index]['model'],items[index]['trial'])==(model_id,trial):
                group.append(items[index]);index+=1
            pending=[]
            for item in group:
                path=output/'attempts'/item['key']/'result.json'
                if path.exists():
                    old=json.loads(path.read_text())
                    if old.get('status')=='running':
                        old.update(status='interrupted',error='Outcome uncertain; not replayed on resume')
                        write_json(path,old)
                    continue
                pending.append(item)
            if not pending: continue
            delay=manifest.get('between_groups_seconds',0)
            if groups_started and delay:
                print(json.dumps({'event':'cooldown','seconds':delay,'reason':'Allow normal authentication cache expiry; fresh prompt still independently checked'}),flush=True)
                time.sleep(delay)
            groups_started+=1
            model=next(m for m in models if m['id']==model_id)
            runtime_dir=output/'runtimes'/f'{trial}-{sha(model_id)[:12]}'
            print(json.dumps({'event':'loading','model':model_id,'trial':trial}),flush=True)
            group_started=time.monotonic()
            timing_path=output/'timings'/(uuid.uuid4().hex+'.json')
            group_status='interrupted'
            try:
                manager=remote.model(model,runtime_dir) if remote else contextlib.nullcontext(('',{}))
                with manager as (endpoint,runtime):
                    for item in pending:
                        directory=output/'attempts'/item['key']
                        rec=dict(item,status='running',mode=manifest['mode'],runtime=runtime,
                                 benchmark_version=VERSION)
                        write_json(directory/'result.json',rec)
                        print(json.dumps({'event':'at_bat','actor':('Skycom generative model' if item['case']=='calculator' else 'Skycom JEV model') if remote else 'deterministic Skycom adapter',**item}),flush=True)
                        options=dict(rec,endpoint=endpoint,directory=str(directory))
                        if manifest.get('private_bindings_hash'):
                            binding_path=output/'private-bindings.json'
                            if sha(json.loads(binding_path.read_text()))!=manifest['private_bindings_hash']:
                                raise RuntimeError('Private run bindings changed after manifest creation')
                            options['_bindings_path']=str(binding_path)
                        if manifest.get('authenticator_fixture_hash'):
                            fixture_path=output/'private-authenticator-fixture.json'
                            if sha(json.loads(fixture_path.read_text()))!=manifest['authenticator_fixture_hash']:raise RuntimeError('Authenticator fixture changed')
                            options['_auth_fixture_path']=str(fixture_path)
                        write_json(directory/'input.json',options)
                        started=time.monotonic()
                        with (directory/'worker.log').open('w') as log:
                            worker_env=dict(os.environ)
                            if manifest.get('source_snapshot'):
                                verify(output/'source/skycom',manifest['source'])
                                worker_env.update(PYTHONPATH=str(output/'source'),PYTHONDONTWRITEBYTECODE='1')
                            secret_read=None
                            if unlock_secret is not None and item['case'] in ('mac-auth-fresh','password-manager','password-lookup','saved-autofill'):
                                secret_read,secret_write=os.pipe()
                                try:os.write(secret_write,unlock_secret)
                                finally:os.close(secret_write)
                                worker_env['SKYCOM_BENCH_UNLOCK_FD']=str(secret_read)
                            try:
                                child=subprocess.Popen([sys.executable,'-m','skycom.bench_cases',str(directory/'input.json')],stdout=log,stderr=log,env=worker_env,
                                    pass_fds=() if secret_read is None else (secret_read,))
                            finally:
                                if secret_read is not None:os.close(secret_read)
                            try: child.wait(timeout=120)
                            except KeyboardInterrupt:
                                child.send_signal(signal.SIGINT)
                                try: child.wait(timeout=15)
                                except subprocess.TimeoutExpired: child.kill();child.wait()
                                raise
                            except subprocess.TimeoutExpired:
                                child.send_signal(signal.SIGINT)
                                try: child.wait(timeout=15)
                                except subprocess.TimeoutExpired:
                                    child.kill();child.wait()
                                    rec.update(status='interrupted',restored=False,error='case exceeded timeout and cleanup budget')
                                    write_json(directory/'result.json',rec)
                        rec=json.loads((directory/'result.json').read_text())
                        if rec['status']=='running':
                            rec.update(status='harness_error',error='worker exited without outcome',total_seconds=time.monotonic()-started)
                            write_json(directory/'result.json',rec)
                        print(json.dumps({k:rec.get(k) for k in ['model','case','trial','status','total_seconds']}),flush=True)
                        report(output)
                        if args.say:
                            subprocess.Popen(['say',f"Skycom. {item['case']}. {rec['status']}. {rec.get('total_seconds',0):.1f} seconds."],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                        if rec.get('restored') is False: raise RuntimeError('restoration failed; desktop run stopped')
                group_status='finished'
            except Exception as exc:
                group_status='blocked'
                for item in pending:
                    path=output/'attempts'/item['key']/'result.json'
                    if not path.exists(): write_json(path,dict(item,status='blocked',error=str(exc)[-2500:]))
                report(output)
                if 'restoration failed' in str(exc): raise
                print(json.dumps({'event':'blocked','model':model_id,'reason':str(exc)[-800:]}),flush=True)
            finally:
                write_json(timing_path,{'model':model_id,'trial':trial,'seconds':time.monotonic()-group_started,'status':group_status})
                report(output)
        result=report(output)
        return 0 if all(r['status']=='passed' for r in result['attempts']) else 1


def main(argv=None):
    p=argparse.ArgumentParser(prog='skycom bench')
    sub=p.add_subparsers(dest='command',required=True)
    for name in ['inventory','preflight']:
        s=sub.add_parser(name);s.add_argument('--host',default='bertha')
        s.add_argument('--output',type=Path);s.add_argument('--hash',action='store_true')
    s=sub.add_parser('run');s.add_argument('--host',default='bertha');s.add_argument('--models',nargs='+',required=True,help='Exact model IDs or aliases: winnow, gemma-e4b; space/comma separated. all or direct must be alone.')
    s.add_argument('--cases',nargs='+',choices=list(CATALOG),default=DEFAULT_CASES)
    s.add_argument('--repeats',type=int,default=3);s.add_argument('--output',type=Path,required=True)
    s.add_argument('--live',action='store_true');s.add_argument('--say',action='store_true');s.add_argument('--resume',action='store_true')
    s.add_argument('--unlock-stdin',action='store_true',help='Read one owner-authorized unlock secret into an inherited pipe; never write it to receipts')
    s.add_argument('--between-groups-seconds',type=float,default=0,help='Idle between model/trial groups; excluded from attempt latency and recorded in manifest')
    for name in ['report','serve']:
        s=sub.add_parser(name);s.add_argument('output',type=Path)
        if name=='serve':s.add_argument('--port',type=int,default=8041)
    s=sub.add_parser('check');s.add_argument('baseline',type=Path);s.add_argument('run',type=Path)
    s=sub.add_parser('qualify-cold');s.add_argument('--live',action='store_true')
    s=sub.add_parser('observatory',help='Serve the local multi-run evidence website')
    s.add_argument('--port',type=int,default=8046)
    args=p.parse_args(argv)
    if args.command=='observatory':
        from skycom.observatory import main as observatory_main
        return observatory_main(['--port',str(args.port)])
    if args.command in ['inventory','preflight']:
        result=Remote(args.host).call(args.command,hash=args.hash)
        if args.output:write_json(args.output,result)
        print(json.dumps(result,indent=2));return 0
    if args.command=='check':
        from skycom.bench_baseline import main as check_main
        return check_main([str(args.baseline),str(args.run)])
    if args.command=='qualify-cold':
        if not args.live:p.error('qualify-cold changes desktop focus and requires --live')
        from skycom.bench_cold import qualify
        with lease(STATE/'runner.lock'),lease(STATE/'desktop.lock'):result=qualify()
        print(json.dumps(result,indent=2));return 0 if result['passed'] else 1
    if args.command=='run':
        if args.repeats<1:p.error('--repeats must be positive')
        if not 0<=args.between_groups_seconds<=3600:p.error('between-groups-seconds must be between 0 and 3600')
        return run(args)
    if args.command=='report':print(json.dumps(report(args.output)['summary'],indent=2));return 0
    serve(args.output,args.port)
