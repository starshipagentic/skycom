"""User-session launchd scheduling for explicitly scoped maintenance."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

LABEL='com.skycom.procedure-maintenance'
ALLOWED='keychain-disposable-roundtrip-v1'


def specification(python,checkout,logs):
    return {'Label':LABEL,'ProgramArguments':[str(python),'-m','skycom.procedure_schedule','tick'],
            'WorkingDirectory':str(checkout),'StartInterval':86400,'RunAtLoad':False,
            'ProcessType':'Background','LowPriorityIO':True,'Nice':10,
            'EnvironmentVariables':{'PYTHONPATH':str(Path(checkout)/'src')},
            'StandardOutPath':str(Path(logs)/'stdout.log'),'StandardErrorPath':str(Path(logs)/'stderr.log')}


def launch(*args):
    return subprocess.run(['launchctl',*args],capture_output=True,text=True,timeout=15)


def paths():
    return (Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist',
            Path.home()/'.local/state/skycom/procedures/schedule')


def scope(allowed=None, profile=None):
    from skycom.procedure_maintenance import SUPPORTED
    from skycom.procedure_qualification import qualification_parameters
    allowed=list(dict.fromkeys(allowed or [ALLOWED]))
    if any(key not in SUPPORTED for key in allowed):
        raise ValueError('Scheduled scope needs a registered maintenance protocol')
    parameters={}
    for key in allowed:
        supplied={'profile':profile} if key in ('chrome-profile-select-v1','chrome-console-capture-v1') else None
        parameters[key]=qualification_parameters(key,supplied)
    if profile is not None and not any(parameters.values()):
        raise ValueError('Profile supplied without a profile-bound procedure')
    return {'allowed':allowed,'profile':profile}


def configured_scope():
    import stat
    path=paths()[1]/'scope.json'
    try:fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    except FileNotFoundError:return scope()
    with os.fdopen(fd) as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
            raise ValueError('Scheduled scope must be an owner-only regular file')
        value=json.load(stream)
    if not isinstance(value,dict) or set(value)!={'allowed','profile'} or not isinstance(value['allowed'],list) or not value['allowed'] or any(not isinstance(k,str) for k in value['allowed']):
        raise ValueError('Invalid scheduled scope')
    return scope(value['allowed'],value['profile'])


def configure(allowed,profile=None):
    import tempfile
    if not allowed:raise ValueError('Configure requires an explicit allowed scope')
    value=scope(allowed,profile);folder=paths()[1];folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,name=tempfile.mkstemp(prefix='.scope-',dir=folder)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(value,stream);stream.flush();os.fsync(stream.fileno())
        os.replace(name,folder/'scope.json')
    finally:
        Path(name).unlink(missing_ok=True)
    return value


def status():
    path,_=paths();result=launch('print',f'gui/{os.getuid()}/{LABEL}')
    import re
    text=result.stdout
    state=re.search(r'^\s*state = (.+)$',text,re.M)
    exitcode=re.search(r'^\s*last exit code = (\d+)$',text,re.M)
    return {'installed':path.exists(),'loaded':result.returncode==0,
            'state':state.group(1) if state else None,
            'last_exit_code':int(exitcode.group(1)) if exitcode else None,
            'interval_seconds':86400,**configured_scope()}


def install():
    path,logs=paths()
    if path.exists() or launch('print',f'gui/{os.getuid()}/{LABEL}').returncode==0:
        raise ValueError('Schedule already exists; inspect it before replacing')
    logs.mkdir(parents=True,exist_ok=True,mode=0o700)
    path.parent.mkdir(parents=True,exist_ok=True)
    for name in ('stdout.log','stderr.log'):
        fd=os.open(logs/name,os.O_CREAT|os.O_APPEND|os.O_WRONLY,0o600);os.close(fd)
    # Preserve the venv executable spelling; resolving its symlink loses venv deps.
    spec=specification(sys.executable,Path(__file__).resolve().parents[2],logs)
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as stream:
        plistlib.dump(spec,stream);stream.flush();os.fsync(stream.fileno())
    result=launch('bootstrap',f'gui/{os.getuid()}',str(path))
    if result.returncode:
        path.unlink();raise RuntimeError('launchd bootstrap failed')
    return status()


def remove():
    path,_=paths()
    if path.exists():
        spec=plistlib.loads(path.read_bytes())
        if spec!=specification(sys.executable,Path(__file__).resolve().parents[2],paths()[1]):
            raise ValueError('Schedule differs from this checkout; refusing removal')
    result=launch('bootout',f'gui/{os.getuid()}/{LABEL}')
    if result.returncode and launch('print',f'gui/{os.getuid()}/{LABEL}').returncode==0:
        raise RuntimeError('Schedule remains loaded')
    path.unlink(missing_ok=True)
    return status()


def permission_preflight(allowed):
    """Check only permissions required by these native protocols, in this process."""
    required=any(key in ('chrome-profile-select-v1','chrome-console-capture-v1') for key in allowed)
    result={'accessibility_required':required,'accessibility_trusted':None,
            'executable':str(Path(sys.executable).resolve()),'pid':os.getpid()}
    if required:
        try:
            import ctypes
            library=ctypes.CDLL('/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices')
            library.AXIsProcessTrusted.restype=ctypes.c_bool
            result['accessibility_trusted']=bool(library.AXIsProcessTrusted())
        except (OSError,AttributeError):
            result['probe_error']='accessibility_probe_unavailable'
    result['ready']=not required or result['accessibility_trusted'] is True
    return result


def save_tick(result):
    import tempfile
    folder=paths()[1];folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,name=tempfile.mkstemp(prefix='.tick-',dir=folder)
    try:
        with os.fdopen(fd,'w') as stream:
            json.dump(result,stream);stream.flush();os.fsync(stream.fileno())
        os.replace(name,folder/'last-tick.json')
    finally:Path(name).unlink(missing_ok=True)
    print(json.dumps(result),flush=True)


def tick():
    from skycom.procedures import CATALOG
    from skycom.procedure_maintenance import maintain
    import time
    began=time.monotonic()
    selected=configured_scope()
    preflight=permission_preflight(selected['allowed'])
    if not preflight['ready']:
        save_tick({'status':'prerequisite_missing','allowed':selected['allowed'],
                   'profile':selected['profile'],'preflight':preflight,
                   'reason':'Background process lacks Accessibility authorization; no maintenance dispatched',
                   'seconds':time.monotonic()-began})
        return 2
    facts={fact:True for key in selected['allowed'] for fact in CATALOG[key]['requires']}
    facts['macos']=sys.platform=='darwin'
    parameters={key:{'profile':selected['profile']} for key in selected['allowed']
                if key in ('chrome-profile-select-v1','chrome-console-capture-v1')}
    options={'parameters':parameters} if parameters else {}
    result=maintain(selected['allowed'],facts,refresh_after_seconds=86400,**options)
    save_tick({'cycle_id':result['id'],'status':result['status'],'seconds':result['seconds'],
               'allowed':selected['allowed'],'profile':selected['profile'],'preflight':preflight})
    return 0 if result['status']=='healthy' else 2


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['install','status','remove','run-now','tick','configure'])
    p.add_argument('--allow',action='append')
    p.add_argument('--profile-label')
    a=p.parse_args(argv)
    if a.action!='configure' and (a.allow or a.profile_label is not None):p.error('Scope options require configure')
    if a.action=='configure':
        print(json.dumps(configure(a.allow,a.profile_label),indent=2));return 0
    if a.action=='tick':return tick()
    if a.action=='install':result=install()
    elif a.action=='remove':result=remove()
    elif a.action=='run-now':
        if not status()['loaded']:raise ValueError('No loaded maintenance schedule')
        # No -k: never interrupt an active qualification cycle.
        if launch('kickstart',f'gui/{os.getuid()}/{LABEL}').returncode:raise RuntimeError('Schedule could not be started')
        result=status()
    else:result=status()
    print(json.dumps(result,indent=2));return 0

if __name__=='__main__':raise SystemExit(main())
