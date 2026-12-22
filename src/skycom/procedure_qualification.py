"""Source-bound development admission; never clears a quarantined version."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid
from skycom.procedure_history import fingerprint, root_path


def suite_identity():
    checkout=Path(__file__).resolve().parents[2]
    files=sorted((checkout/'tests').glob('test_*.py'))
    if not files:
        raise ValueError('Qualification requires the checkout regression tests')
    # Admission executes the complete suite. Bind its local Python dependencies
    # as well, including benchmark harnesses imported by regression tests.
    files += sorted((checkout/'src/skycom').rglob('*.py'))
    files += sorted((checkout/'bench').rglob('*.py'))
    files += sorted((checkout/'scripts').rglob('*.py'))
    return hashlib.sha256(json.dumps({str(p.relative_to(checkout)):hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in files},sort_keys=True).encode()).hexdigest()


def directory(root=None):
    return root_path(root).parent/'qualifications'


def qualification_parameters(procedure_id, parameters):
    from skycom.procedures import parameters_for
    if procedure_id == 'chrome-console-capture-v1':
        supplied = dict(parameters or {})
        if set(supplied) != {'profile'}:
            supplied = parameters_for(procedure_id, supplied)
        return parameters_for('chrome-profile-select-v1', {'profile':supplied.get('profile')})
    return parameters_for(procedure_id, parameters)


def status(procedure, root=None, *, parameters=None):
    try:
        from skycom.procedures import parameters_for
        parameters=qualification_parameters(procedure['id'],parameters)
        source=fingerprint(procedure);suite=suite_identity()
    except (OSError,ValueError):
        return {'qualified':False,'reason':'Procedure parameters or regression source unavailable'}
    records=[]
    for path in directory(root).glob('*.json'):
        try:
            row=json.loads(path.read_text())
            if (row['procedure']==procedure['id'] and row['source_fingerprint']==source
                    and row['suite_fingerprint']==suite and row.get('parameters',{})==parameters):records.append(row)
        except (OSError,ValueError,KeyError,TypeError):continue
    if not records:return {'qualified':False,'reason':'No qualification for current procedure and tests'}
    latest=max(records,key=lambda r:r.get('started_at_ns',0))
    passed=(latest.get('status')=='qualified' and latest.get('regression_passed') is True
            and latest.get('restored') is True
            and len(latest.get('trials',[]))==3 and all(t.get('verified') is True for t in latest['trials']))
    return {'qualified':passed,'qualification_id':latest.get('id'),
            'checked_at_ns':latest.get('completed_at_ns',latest.get('started_at_ns')),
            'reason':'Current source passed development admission' if passed else 'Latest qualification did not pass'}


def qualify(procedure_id, facts, *, root=None, parameters=None):
    from skycom.procedures import CATALOG, EXECUTABLE, eligible, execute, parameters_for
    if procedure_id not in EXECUTABLE:raise ValueError('No registered executor')
    procedure=CATALOG[procedure_id]
    parameters=qualification_parameters(procedure_id,parameters)
    if procedure not in eligible(facts,root=root):raise ValueError('Prerequisites missing or version quarantined')
    appearance=procedure_id in ('macos-appearance-light-v1','macos-appearance-dark-v1')
    profile=procedure_id=='chrome-profile-select-v1'
    mfa=procedure_id=='website-ente-mfa-check-v1'
    console=procedure_id=='chrome-console-capture-v1'
    installation=procedure_id=='ente-auth-install-check-v1'
    session=procedure_id=='huggingface-login-handoff-v1'
    if session and parameters.get('existing_only') is not True:raise ValueError('Session admission requires existing_only; fresh login is not qualified')
    if procedure_id!='keychain-disposable-roundtrip-v1' and not appearance and not profile and not mfa and not console and not installation and not session:
        raise ValueError('No qualification protocol registered for this procedure')
    identity=suite_identity();source=fingerprint(procedure);ident=uuid.uuid4().hex
    folder=directory(root);folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    path=folder/(ident+'.json')
    record={'id':ident,'procedure':procedure_id,'source_fingerprint':source,
            'suite_fingerprint':identity,'procedure_version':procedure['version'],'parameters':parameters,'started_at_ns':time.time_ns(),
            'status':'running','regression_passed':False,'trials':[],'restored':False,
            'scope':'Full regression suite and procedure development admission; no model, authentication or held-out qualification claim'}
    def save():
        temp=path.with_suffix('.tmp')
        fd=os.open(temp,os.O_CREAT|os.O_TRUNC|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w') as f:json.dump(record,f,sort_keys=True);f.flush();os.fsync(f.fileno())
        temp.replace(path)
        fd=os.open(folder,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
    save();began=time.monotonic();initial=None;initial_profile=None;pid=None;authentication=None
    try:
        checkout=Path(__file__).resolve().parents[2]
        check=subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p','test_*.py'],
                             cwd=checkout,capture_output=True,timeout=120,
                             env={k:v for k,v in os.environ.items() if k not in ('SKYCOM_BENCH_UNLOCK_FD','SKYCOM_ENROLLMENT_UNLOCK_FD','SKYCOM_DESKTOP_LEASE_FD')})
        record['regression_passed']=check.returncode==0
        record['regression_output_sha256']=hashlib.sha256(check.stdout+check.stderr).hexdigest()
        if check.returncode:raise ValueError('Regression suite failed')
        if suite_identity()!=identity or fingerprint(procedure)!=source:raise ValueError('Source changed during regression')
        if appearance:
            from skycom.native_appearance import read_dark,set_dark
            initial=read_dark();target=procedure_id=='macos-appearance-dark-v1'
        if profile:
            from skycom.native_app import ui_pid
            from skycom.native_chrome_profile import selected,select
            pid=ui_pid('Google Chrome');initial_profile=selected(pid)
            if not initial_profile or initial_profile==parameters['profile']:
                raise ValueError('Profile admission requires a distinct known starting profile to exercise a change')
        if mfa:
            from skycom.qualification_auth import TrialAuthentication
            authentication=TrialAuthentication()
            record['scope']='Full regression suite plus three owned-site/real-Ente MFA journeys; direct code, not model qualification'
        if console:
            record['scope']='Full regression suite plus three owned console fixtures in the bound profile; tab IDs and output paths are allocated per trial; no model qualification claim'
            console_folder=folder/ident
            console_folder.mkdir(mode=0o700)
        if installation:
            from skycom.app_install import running_apps
            if parameters.get('launch') and running_apps():raise ValueError('Close Ente before launch qualification')
            record['scope']='Full regression plus three private installer trials with independent signature/process readback and cleanup; caller must close Ente for launch tests; no model qualification'
        if session:record['scope']='Full regression plus three existing-only Hugging Face handoffs with independent account readback and owned-tab restoration; no fresh login or model qualification'
        for trial_index in range(3):
            if session:
                from skycom.qualification_session import trial as session_trial
                trial=session_trial(parameters,lambda:execute(procedure,facts,root=root,parameters=parameters))
                record['trials'].append(trial);save()
                if trial['verified'] is not True:raise ValueError('Live session admission failed')
                continue
            if appearance:
                set_dark(not target)
                if read_dark()==target:raise ValueError('Appearance trial setup did not verify')
            if profile:
                select(initial_profile,pid=pid)
                if selected(pid)!=initial_profile:raise ValueError('Profile trial setup did not verify')
            from contextlib import nullcontext
            from skycom.qualification_console import trial as console_trial, readback as console_readback
            console_state={}
            with (console_trial(parameters['profile'],console_folder,trial_index,console_state) if console else nullcontext(parameters)) as execution_parameters:
                with (authentication.trial() if authentication else nullcontext()):
                    receipt=execute(procedure,facts,root=root,parameters=execution_parameters)
                trial={k:receipt[k] for k in ('verified','checks','seconds')}
                if installation:
                    from skycom.qualification_install import readback_and_cleanup
                    trial['independent_readback']=readback_and_cleanup(receipt)
                    trial['fixture_restored']=trial['independent_readback']
                    trial['verified']=trial['verified'] and trial['independent_readback']
                if console:
                    trial['independent_readback']=console_readback(execution_parameters)
                    trial['verified']=trial['verified'] and trial['independent_readback']
            if console:
                trial['fixture_restored']=console_state.get('restored') is True
                trial['verified']=trial['verified'] and trial['fixture_restored']
            if appearance:
                trial['independent_readback']=read_dark()==target
                trial['verified']=trial['verified'] and trial['independent_readback']
            if profile:
                trial['independent_readback']=selected(pid)==parameters['profile']
                trial['verified']=trial['verified'] and trial['independent_readback']
            record['trials'].append(trial)
            save()
            if trial['verified'] is not True:raise ValueError('Live regression failed')
        if console or installation or session:record['restored']=all(t.get('fixture_restored') is True for t in record['trials'])
        elif mfa:record['restored']=all(t['checks'].get('restored') is True and t['checks'].get('disposable_entry_trashed') is True for t in record['trials'])
        elif not appearance and not profile:record['restored']=all(t['checks'].get('absent_after_cleanup') is True for t in record['trials'])
        if suite_identity()!=identity or fingerprint(procedure)!=source:raise ValueError('Source changed during live trials')
        record['status']='qualified'
    except Exception as exc:
        record['status']='failed';record['error_type']=type(exc).__name__
        # Code locations diagnose background-only failures without exception text,
        # page content, local variables, credential values or full filesystem paths.
        import traceback
        record['error_frames']=[{'file':Path(frame.filename).name,'function':frame.name,'line':frame.lineno}
                                for frame in traceback.extract_tb(exc.__traceback__)]
    finally:
        if authentication is not None:authentication.close()
        if initial is not None:
            try:
                set_dark(initial)
                record['restored']=read_dark()==initial
            except Exception as exc:
                record['restored']=False;record['restoration_error_type']=type(exc).__name__
            if not record['restored']:record['status']='failed'
        if initial_profile is not None:
            try:
                select(initial_profile,pid=pid)
                record['restored']=selected(pid)==initial_profile
            except Exception as exc:
                record['restored']=False;record['restoration_error_type']=type(exc).__name__
            if not record['restored']:record['status']='failed'
        record['seconds']=time.monotonic()-began;record['completed_at_ns']=time.time_ns();save()
    return record
