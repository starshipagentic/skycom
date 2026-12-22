"""Explicitly scoped maintenance: retain admission or recheck changed procedures."""
import json
import os
from pathlib import Path
import time
import uuid
from skycom.procedure_history import health,root_path
from skycom.procedure_qualification import status,qualify,qualification_parameters

SUPPORTED={'keychain-disposable-roundtrip-v1','macos-appearance-light-v1','macos-appearance-dark-v1','chrome-profile-select-v1','chrome-console-capture-v1','ente-auth-install-check-v1','huggingface-login-handoff-v1'}

def maintain(allowed,facts,*,root=None,parameters=None,refresh_after_seconds=86400):
    from skycom.procedures import CATALOG, parameters_for
    import math
    if type(refresh_after_seconds) not in (int,float) or not math.isfinite(refresh_after_seconds) or refresh_after_seconds<0:
        raise ValueError('Refresh interval must be finite nonnegative seconds')
    allowed=list(dict.fromkeys(allowed))
    if not allowed or any(k not in SUPPORTED for k in allowed):
        raise ValueError('Maintenance requires an explicit scope with registered qualification protocols')
    if any(facts.get(key) is not True for k in allowed for key in CATALOG[k]['requires']):
        raise ValueError('Maintenance prerequisites missing')
    parameters=parameters or {}
    if not isinstance(parameters,dict) or set(parameters)-set(allowed):raise ValueError('Parameters outside maintenance scope')
    parameters={key:qualification_parameters(key,parameters.get(key)) for key in allowed}
    if 'huggingface-login-handoff-v1' in parameters and parameters['huggingface-login-handoff-v1'].get('existing_only') is not True:
        raise ValueError('Maintenance supports only the existing-only login contract')
    folder=root_path(root).parent/'maintenance';folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    # Two maintenance callers must never toggle the same desktop concurrently.
    import fcntl
    lock=os.open(folder/'cycle.lock',os.O_CREAT|os.O_RDWR,0o600)
    try:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('A maintenance cycle is already active')
        ident=uuid.uuid4().hex;path=folder/(ident+'.json')
        report={'id':ident,'started_at_ns':time.time_ns(),'status':'running','allowed':allowed,'procedures':[],
                'refresh_after_seconds':refresh_after_seconds}
        def save():
            temporary=path.with_suffix('.tmp')
            fd=os.open(temporary,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
            with os.fdopen(fd,'w') as stream:
                json.dump(report,stream,sort_keys=True);stream.flush();os.fsync(stream.fileno())
            temporary.replace(path)
            fd=os.open(folder,os.O_RDONLY)
            try:os.fsync(fd)
            finally:os.close(fd)
        save();began=time.monotonic()
        try:
            for key in allowed:
                procedure=CATALOG[key];before=health(procedure,root)
                row={'procedure':key,'parameters':parameters[key],'source_fingerprint':before['source_fingerprint']}
                report['procedures'].append(row)
                if before['quarantined']:
                    from skycom.procedure_repair import case
                    row.update(status='repair_required',repair=case(procedure,root));save();continue
                admitted=status(procedure,root,parameters=parameters[key])
                checked=admitted.get('checked_at_ns');now=time.time_ns()
                age=(now-checked)/1e9 if type(checked) is int else None
                due=age is None or age<0 or age>=refresh_after_seconds
                row.update(previous_qualification_id=admitted.get('qualification_id'),
                           previous_check_age_seconds=age,
                           trigger='not_admitted' if not admitted['qualified'] else 'age_due' if due else 'current')
                if admitted['qualified'] and not due:
                    row.update(status='retained',qualification_id=admitted['qualification_id']);save();continue
                row['status']='checking';save()
                result=qualify(key,facts,root=root,parameters=parameters[key])
                after=status(procedure,root,parameters=parameters[key])
                row.update(status='admitted' if after['qualified'] else 'repair_required',qualification_id=result['id'])
                if not after['qualified']:
                    from skycom.procedure_repair import case
                    row['repair']=case(procedure,root,reason='qualification_failed')
                save()
            report['status']='healthy' if all(r['status'] in ('retained','admitted') for r in report['procedures']) else 'repair_required'
        except Exception as exc:
            report.update(status='interrupted',error_type=type(exc).__name__)
            raise
        finally:
            report['seconds']=time.monotonic()-began;save()
        return report
    finally:os.close(lock)
