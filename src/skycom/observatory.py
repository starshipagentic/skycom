"""Local evidence website. Explicit projections, never a raw artifact file server."""
import argparse
import json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

RUNS = Path.home()/'.local/state/skycom/bench/runs'
SITE = Path(__file__).parent/'observatory_site'
FEATURED = ['integrated-everyday-winnow-v1', 'integrated-console-repair-v1', 'v7-integrated-saved-login', 'v3-overnight-daily', 'v2-everyday-state-aware', 'v1-all-models', 'v4-fresh-unlock-jev', 'v4-spaced-unlock', 'v5-real-mac-auth', 'v5-real-authenticator', 'v5-auth-tools-challenge', 'v5-authenticator-submit-state', 'v5-authenticator-rollover', 'v5-keychain-repeat']
FIELDS = ('key','model','case','trial','status','mode','total_seconds','decision_seconds',
          'verified','restored','unlock_exercised','machine_password_entered',
          'unlock_prompt_verified','password_lookup_verified','password_hidden_afterwards',
          'credential_details_open','account_verified','website_account_verified',
          'autofill_verified','login_submitted_once','query_verified','result_count',
          'os_authentication_verified','fresh_context','code_read_verified','code_copy_verified',
          'mfa_login_verified','wrong_code_rejected','expired_code_rejected','replay_rejected',
          'created','retrieved','updated','deleted','absent_after_cleanup')

def project_report(data):
    """Allowlist only; private text, credentials, runtime logs and paths stay off HTTP."""
    return {
        'run': data['run'], 'version': data.get('version'),
        'manifest_hash': data.get('manifest_hash'),
        'cases': {k:{f:v.get(f) for f in ('track','contract')} for k,v in data.get('cases',{}).items()},
        'attempts': [{k:a[k] for k in FIELDS if k in a} for a in data.get('attempts',[])],
    }

LEARNING_RUNS = ('procedure-competition-v1','procedure-competition-v2')

def learning_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    runs=[]
    for name in LEARNING_RUNS:
        try:
            raw=json.loads((root/name/'report.json').read_text())
            runs.append({'run':name,'model':raw['model'],'restored':raw.get('restored') is True,
                         'trials':[{key:trial.get(key) for key in
                            ('expected','selected','passed','selection_seconds','total_seconds')}
                            for trial in raw['trials']]})
        except (OSError,ValueError,KeyError):
            continue
    return runs


def mfa_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    paths=[('mfa-enrollment-direct-v'+str(n),'result.json') for n in range(1,10)]
    paths += [('mfa-enrollment-jev-v'+str(n),'trial/result.json') for n in range(1,10)]
    result=[]
    for name,file in paths:
        try:
            raw=json.loads((root/name/file).read_text())
            row={k:raw.get(k) for k in ('verified','model','total_seconds','code_rotation_wait_seconds',
                 'enrollment_verified','fresh_session_requires_mfa','enrollment_code_replay_rejected','fresh_mfa_login_verified','error_type','machine_password_entered','cleanup_seconds')}
            row['verified']=raw.get('verified') is True and not raw.get('error_type')
            row['cleanup_trashed']=raw.get('cleanup',{}).get('trashed') is True
            row.update(run=name,mode='JEV browser + native procedure' if '-jev-' in name else 'Direct diagnostic',
                       model_decisions=len(raw.get('decisions',[])))
            result.append(row)
        except (OSError,ValueError,KeyError):continue
    return result


def mfa_cohort_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    try:
        raw=json.loads((root/'mfa-cohort-v1/report.json').read_text())
        return {'complete':raw.get('complete') is True,'repeat':raw.get('repeat'),
                'harness_sha256':raw.get('harness_sha256'),
                'trials':[{key:row.get(key) for key in ('model','trial','passed','total_seconds',
                    'rotation_wait_seconds','cleanup_seconds','decisions')} for row in raw['trials']]}
    except (OSError,ValueError,KeyError):return None


def durable_evidence(root=None):
    """Fixed public development run; no task prose, IDs, receipts or paths."""
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    try:
        raw=json.loads((root/'procedure-durable-v1/report.json').read_text())
        rows=[]
        for trial in raw['trials']:
            operations=trial.get('stats',{}).get('operations',[])
            def duration(category):
                values=[o.get('seconds') for o in operations if o.get('category')==category]
                return sum(v for v in values if type(v) in (int,float) and v>=0) if values else None
            rows.append({'passed':trial.get('passed') is True,
                         'selected':trial.get('selected') if trial.get('selected') in
                         ('keychain-disposable-roundtrip-v1','macos-appearance-dark-v1') else None,
                         'dispatches':trial.get('dispatches') if type(trial.get('dispatches')) is int else None,
                         'selections':trial.get('selections') if type(trial.get('selections')) is int else None,
                         'decision_seconds':duration('model'),'execution_seconds':duration('procedure')})
        return {'run':'procedure-durable-v1','model':raw['model'],
                'complete':raw.get('complete') is True,'trials':rows}
    except (OSError,ValueError,KeyError,TypeError):return None


def mixed_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    rows=[]
    for name in ('mixed-procedure-v1','mixed-procedure-v2','mixed-recovery-v1','mixed-appearance-recovery-v1','mixed-appearance-recovery-v2','mixed-profile-recovery-v1','mixed-admitted-appearance-v1'):
        try:
            raw=json.loads((root/name/'report.json').read_text())
            row={k:raw.get(k) for k in ('passed','total_seconds','native_dispatches','native_verified','server_writes','procedure','interruption_requested','initial_exit_code','appearance_changed','appearance_restored','profile_target_verified','profile_restored','qualification_required')}
            operations=raw.get('stats',{}).get('operations',[])
            row.update(run=name,verification_seconds=sum(o.get('seconds',0) for o in operations if o.get('category')=='verification'),
                       model_seconds=sum(o.get('seconds',0) for o in operations if o.get('category')=='model'))
            rows.append(row)
        except (OSError,ValueError,KeyError,TypeError):continue
    return rows


def profile_route_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    result=[]
    for name in ('profile-route-v1','profile-route-v2','profile-route-v3'):
        try:
            raw=json.loads((root/name/'report.json').read_text())
            result.append({'run':name,'restored':raw.get('restored') is True,
                           'trials':[{k:t.get(k) for k in ('case','passed','expected_execution','dispatches','total_with_resume_seconds')} for t in raw['trials']]})
        except (OSError,ValueError,KeyError):continue
    return result


def authentication_procedure_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    try:
        raw=json.loads((root/'native-auth-procedure-v1.json').read_text())
        checks={k:raw.get('checks',{}).get(k) is True for k in ('fresh_context','machine_password_entered','os_authentication_verified','restored','unlock_prompt_verified')}
        return {'verified':raw.get('verified') is True and all(checks.values()),'checks':checks,
                'seconds':raw.get('seconds'),'dispatches':raw.get('dispatches'),'recovered':raw.get('recovered') is True}
    except (OSError,ValueError,TypeError):return None


def gmail_procedure_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    try:
        path=root/'gmail-procedure-v2.json'
        if not path.exists():path=root/'gmail-procedure-v1.json'
        raw=json.loads(path.read_text())
        checks={k:raw.get('checks',{}).get(k) is True for k in ('account_verified','query_verified','results_saved','restored')}
        return {'verified':raw.get('verified') is True and all(checks.values()),'checks':checks,
                **{k:raw.get(k) for k in ('seconds','result_count','metadata_fields_verified','file_mode_private','dispatches','recovered')}}
    except (OSError,ValueError,TypeError):return None


def gmail_draft_evidence(root=None):
    root=Path(root) if root is not None else Path(__file__).resolve().parents[2]/'evidence'
    try:
        raw=json.loads((root/'gmail-draft-procedure-v1.json').read_text())
        checks={k:raw.get('checks',{}).get(k) is True for k in ('account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored')}
        return {'verified':raw.get('verified') is True and all(checks.values()),'checks':checks,
                **{k:raw.get(k) for k in ('seconds','dispatches','recovered','prior_failed_attempts')}}
    except (OSError,ValueError,TypeError):return None


def maintenance_evidence(root=None):
    from skycom.procedure_history import root_path, health
    from skycom.procedure_qualification import status
    from skycom.procedures import CATALOG
    folder=root_path(root).parent/'maintenance'
    reports=[]
    for path in folder.glob('*.json'):
        try:
            row=json.loads(path.read_text())
            if isinstance(row,dict) and isinstance(row.get('started_at_ns'),int):reports.append(row)
        except (OSError,ValueError):continue
    if not reports:return None
    latest=max(reports,key=lambda row:row['started_at_ns']);rows=[]
    for row in latest.get('procedures',[]):
        key=row.get('procedure')
        if key not in CATALOG:continue
        current=health(CATALOG[key],root);admission=status(CATALOG[key],root,parameters=row.get('parameters',{}))
        rows.append({'procedure':key,'cycle_status':row.get('status') if row.get('status') in ('retained','admitted','repair_required','checking') else 'unknown',
                     'currently_qualified':admission['qualified'],'quarantined':current['quarantined']})
    return {'status':latest.get('status') if latest.get('status') in ('healthy','repair_required','running','interrupted') else 'unknown',
            'seconds':latest.get('seconds') if isinstance(latest.get('seconds'),(int,float)) else None,'procedures':rows}


def evidence(root=RUNS):
    runs=[]; unavailable=[]
    for name in FEATURED:
        try:
            raw=json.loads((root/name/'report.json').read_text())
            runs.append(project_report(raw))
        except (OSError,ValueError,KeyError):unavailable.append(name)
    return {'updated':datetime.now(timezone.utc).isoformat(), 'runs':runs,
            'unavailable':unavailable, 'authenticator':'phone', 'learning':learning_evidence(), 'mfa':mfa_evidence(), 'mfa_cohort':mfa_cohort_evidence(), 'durable':durable_evidence(), 'mixed':mixed_evidence(), 'profile_routes':profile_route_evidence(), 'authentication_procedure':authentication_procedure_evidence(), 'gmail_procedure':gmail_procedure_evidence(), 'gmail_draft':gmail_draft_evidence(), 'maintenance':maintenance_evidence(),
            'scope':'Local Mac execution; model inference on Bertha; authored procedures with JEV control selection.'}

def handler(root=RUNS, host='127.0.0.1', foundation_root=None, maintenance_root=None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if urlsplit('//'+self.headers.get('Host','')).hostname not in ('127.0.0.1','localhost',host):
                self.send_error(403);return
            path=urlsplit(self.path).path
            if path in ('/', '/foundation'):
                self.send_response(302)
                self.send_header('Location','https://skycom-observatory.fly.dev/')
                self.end_headers();return
            if path=='/api/foundation':
                from skycom.foundation import snapshot, ROOT
                from urllib.parse import parse_qs
                query=parse_qs(urlsplit(self.path).query)
                try:
                    value=snapshot(root=foundation_root if foundation_root is not None else ROOT,runs_root=root,maintenance_root=maintenance_root,areas=query.get('areas',[None])[0].split(',') if query.get('areas') else None,aspect=query.get('aspect',['all'])[0],weights=[float(x) for x in query['weights'][0].split(',')] if query.get('weights') else None,history=query.get('history',['0'])[0]=='1')
                    data=json.dumps(value,allow_nan=False).encode();kind='application/json'
                except (ValueError,TypeError):self.send_error(400,'Invalid foundation filters');return
            elif path=='/api/labs':
                from skycom.labs_report import snapshot as labs_snapshot
                data=json.dumps(labs_snapshot(),allow_nan=False).encode();kind='application/json'
            elif path=='/api/terminal':
                from skycom.terminal_report import snapshot as terminal_snapshot
                data=json.dumps(terminal_snapshot(),allow_nan=False).encode();kind='application/json'
            elif path=='/api/evidence':
                data=json.dumps(evidence(root),allow_nan=False).encode();kind='application/json'
            elif path in ('/', '/foundation', '/observatory.js', '/observatory.css', '/data/stats.json') and (Path(__file__).resolve().parents[2]/'sites/skycom-observatory/dist/index.html').exists():
                public_site=Path(__file__).resolve().parents[2]/'sites/skycom-observatory/dist'
                relative={'/':'index.html','/foundation':'index.html','/observatory.js':'app.js','/observatory.css':'style.css','/data/stats.json':'data/stats.json'}[path]
                file=public_site/relative
                data=file.read_bytes()
                if relative=='index.html':
                    data=data.replace(b'href="style.css"',b'href="/observatory.css"').replace(b'src="app.js"',b'src="/observatory.js"')
                kind={'html':'text/html','js':'text/javascript','css':'text/css','json':'application/json'}[file.suffix[1:]]+'; charset=utf-8'
            elif path in ('/','/foundation','/foundation.html','/foundation.js','/foundation.css','/index.html','/app.js','/style.css','/terminal','/terminal.html','/terminal.js','/labs.html','/labs.js','/labs.css'):
                file=SITE/('foundation.html' if path in ('/','/foundation') else 'terminal.html' if path=='/terminal' else path[1:])
                data=file.read_bytes()
                kind={'html':'text/html','js':'text/javascript','css':'text/css'}[file.suffix[1:]]+'; charset=utf-8'
            else:self.send_error(404);return
            self.send_response(200)
            for k,v in {'Content-Type':kind,'Content-Length':str(len(data)),
                        'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
                        'Content-Security-Policy':"default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"}.items():
                self.send_header(k,v)
            self.end_headers();self.wfile.write(data)
        def log_message(self,*args):pass
    return Handler

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=8046);p.add_argument('--runs',type=Path,default=RUNS)
    p.add_argument('--host',default='127.0.0.1',help='Bind to this interface address; defaults to local-only')
    a=p.parse_args(argv)
    print(f'Skycom Observatory: http://{a.host}:{a.port}',flush=True)
    ThreadingHTTPServer((a.host,a.port),handler(a.runs,a.host)).serve_forever()

if __name__=='__main__':main()
