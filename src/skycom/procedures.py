"""Versioned procedural knowledge. Selection is separate from authorized execution."""
import argparse
import copy
import json
import os
import time
import uuid
from pathlib import Path
from skycom.procedure_history import health, fingerprint, root_path
from skycom.desktop_lease import serialized

CATALOG = {
    'chrome-macos-password-unlock-v1': {
        'id':'chrome-macos-password-unlock-v1', 'version':1,
        'task':'Authenticate Chrome Password Manager with the owner-supplied Mac password',
        'state':'verified_adapter; general-agent automatic retrieval not integrated',
        'requires':['owner_authorized','macos','chrome_password_manager','apple_auth_prompt','secret_pipe_available'],
        'strategy':['Bind the intended Chrome profile and saved entry',
                    'Verify Apple LocalAuthentication UIAgent identity and Chrome purpose',
                    'Select Use Password if offered',
                    'Fill the observed secure field from the inherited secret pipe',
                    'Press the observed OK control',
                    'Verify actual saved-entry access and restore owned browser state'],
        'executor':'skycom.bench_private_native.unlock; caller verifies details access',
        'layers':{'search':'focused System Events keystrokes',
                  'saved_entry':'stable observed AX geometry through Quartz',
                  'authentication':'AXValue secure-field write; AXPress with AXConfirm fallback',
                  'decision':'JEV chooses among observed controls; never receives the secret'},
        'success':['actual native prompt observed','machine password supplied to secure field',
                   'saved-entry access verified','owned browser state restored'],
        'avoid':[
            'Do not treat already-unlocked details as fresh authentication.',
            'AXValue on the Password Manager search box can change text without filtering; use focused keystrokes.',
            'AXPress did not reliably toggle Chrome Show password; use settled observed geometry for that separate action.',
            'Do not guess coordinates, reuse old AX handles, or assume a short wait expires authentication.',
        ],
        'evidence':['v3-overnight-daily: stock fresh unlock 4.916 s',
                    'v4-fresh-unlock-jev: JEV fresh unlock 5.913 s',
                    'v4-spaced-unlock: stock fresh unlock 5.380 s; five cached preconditions'],
        'scope_limits':['Chrome authentication inside an already logged-in Mac session',
                        'Not FileVault, lock screen, sudo, phone, or arbitrary administrator prompts'],
    }
}

CATALOG['keychain-disposable-roundtrip-v1'] = {
    'id': 'keychain-disposable-roundtrip-v1', 'version': 1,
    'task': 'Test Keychain create, read, update and delete using a disposable item',
    'state': 'executable; independent Security.framework checks',
    'requires': ['owner_authorized', 'macos', 'disposable_keychain_test'],
    'executor': 'skycom.native_keychain.roundtrip',
    'success': ['created', 'retrieved', 'updated', 'deleted', 'absent_after_cleanup'],
    'scope_limits': ['Disposable item only; does not establish locked-Keychain authentication'],
}


for mode in ('light','dark'):
    key='macos-appearance-'+mode+'-v1'
    CATALOG[key] = {
        'id':key,'version':1,'task':'Set macOS system appearance to '+mode+' mode',
        'state':'executable; separate system-preference readback',
        'requires':['owner_authorized','macos','appearance_'+mode+'_authorized'],
        'executor':'skycom.native_appearance.set_dark',
        'success':['target_verified'],
        'scope_limits':['System appearance only; not browser or website themes',
                        'Uses the System Events appearance setter, not Settings UI clicks; incompatible with UI-only tasks'],
    }

EXECUTABLE = {'keychain-disposable-roundtrip-v1','macos-appearance-light-v1','macos-appearance-dark-v1'}
CATALOG['chrome-profile-select-v1'] = {
    'id':'chrome-profile-select-v1','version':1,'task':'Select an exact observed Chrome browser profile',
    'state':'executable with caller-supplied profile label',
    'requires':['owner_authorized','macos','chrome_profile_selection_authorized'],
    'executor':'skycom.native_chrome_profile.select',
    'success':['profile_verified','visible_window_verified','existing_tabs_windows_preserved'],
    'scope_limits':['Existing running Chrome only; exact Profiles menu label',
                    'Does not verify website account identity or start a cold browser'],
}
EXECUTABLE.add('chrome-profile-select-v1')
CATALOG['chrome-outlook-calendar-v1']={
    'id':'chrome-outlook-calendar-v1','version':1,'task':'Open and leave Outlook calendar visible in the exact selected Chrome profile',
    'state':'executable; teacher-authored from measured controller failures and model revision',
    'requires':['owner_authorized','macos','chrome_profile_selection_authorized','outlook_calendar_authorized'],
    'executor':'skycom.outlook_calendar.open_calendar',
    'success':['profile_verified','calendar_visible','foreground_verified','retained_tab'],
    'scope_limits':['Exact observed profile label; existing signed-in Outlook session required',
                    'Reuses a calendar in the selected window or creates a new tab; leaves it open',
                    'No event edits; does not independently verify mailbox account identity'],
}
EXECUTABLE.add('chrome-outlook-calendar-v1')
CATALOG['macos-fresh-authentication-v1']={
    'id':'macos-fresh-authentication-v1','version':1,
    'task':'Verify the owner-supplied Mac password using a fresh owned authentication prompt',
    'state':'executable; Apple LocalAuthentication callback verifies outcome',
    'requires':['owner_authorized','macos','fresh_authentication_test','secret_pipe_available'],
    'executor':'skycom.native_authentication.check',
    'success':['unlock_prompt_verified','machine_password_entered','os_authentication_verified','fresh_context','restored'],
    'scope_limits':['Owned fresh authentication check inside a logged-in Mac session',
                    'Not arbitrary app unlock, sudo, FileVault or the lock screen'],
}
EXECUTABLE.add('macos-fresh-authentication-v1')
CATALOG['gmail-search-v1']={
    'id':'gmail-search-v1','version':1,'task':'Search the caller-bound Gmail account and save private result metadata',
    'state':'executable; exact browser profile and website account checks',
    'requires':['owner_authorized','macos','gmail_search_authorized'],
    'executor':'skycom.gmail_search.search',
    'success':['account_verified','query_verified','results_saved','restored'],
    'scope_limits':['Read-only Gmail search; at most five result metadata rows in an exclusive private file',
                    'Does not send mail or establish a new login'],
}
EXECUTABLE.add('gmail-search-v1')
CATALOG['gmail-unsent-draft-v1']={
    'id':'gmail-unsent-draft-v1','version':1,'task':'Create and verify an unsent recipient-free Gmail draft',
    'state':'executable; reopens saved draft and checks exact contents',
    'requires':['owner_authorized','macos','gmail_draft_authorized'],
    'executor':'skycom.gmail_draft.draft',
    'success':['account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored'],
    'scope_limits':['No recipients and no send operation; leaves one saved draft',
                    'Subject must uniquely identify the saved draft; no existing composer is modified'],
}
EXECUTABLE.add('gmail-unsent-draft-v1')


CATALOG['chrome-console-capture-v1']={
    'id':'chrome-console-capture-v1','version':2,'task':'Open the bound Chrome tab console, save visible output privately, and close DevTools',
    'requires':['owner_authorized','macos','console_capture_authorized'],
    'executor':'skycom.native_console.capture',
    'success':['tab_bound','console_opened','output_saved','console_closed','tab_preserved'],
    'scope_limits':['Selected exact profile and existing stable tab ID; refuses preexisting DevTools',
                    'Visible static console text only; no command execution; clipboard untouched',
                    'Private exclusive output file; does not classify severity or prove all historical errors were captured'],
}
EXECUTABLE.add('chrome-console-capture-v1')


CATALOG['chrome-saved-password-check-v1']={
    'id':'chrome-saved-password-check-v1','version':1,
    'task':'Verify access to the caller-authorized saved website password in Chrome, then hide it',
    'requires':['owner_authorized','macos','saved_password_lookup_authorized'],
    'executor':'skycom.native_password_manager.inspect_saved',
    'success':['saved_entry_found','credential_details_open','password_lookup_verified','password_hidden_afterwards','restored'],
    'scope_limits':['Exact caller profile and website hostname; no credential value returned or saved',
                    'Uses cached vault access when available; fresh authentication reported separately',
                    'If Mac authentication is required, caller must supply an inherited secret pipe'],
}
EXECUTABLE.add('chrome-saved-password-check-v1')


CATALOG['huggingface-saved-login-check-v1']={
    'id':'huggingface-saved-login-check-v1','version':1,
    'task':'Verify Hugging Face login using the caller-bound account and Chrome saved credentials',
    'requires':['owner_authorized','macos','saved_website_login_authorized'],
    'executor':'skycom.native_saved_login.check',
    'success':['autofill_verified','login_submitted_once','website_account_verified','restored'],
    'scope_limits':['Hugging Face only; disposable incognito window closed after verification',
                    'Chrome native saved credential selected by exact account; password value never read',
                    'No signup, password reset or token creation; action-time secret pipe if Mac auth is required'],
}
EXECUTABLE.add('huggingface-saved-login-check-v1')

CATALOG['huggingface-login-handoff-v1']={
    'id':'huggingface-login-handoff-v1','version':2,
    'task':'Open a usable Hugging Face session for the bound account and leave its verified regular Chrome tab open',
    'requires':['owner_authorized','macos','saved_website_login_authorized'],
    'executor':'skycom.native_saved_login.check',
    'success':['website_account_verified','session_retained'],
    'scope_limits':['Hugging Face only; exact caller profile/account; leaves one new regular tab open',
                    'Reuses a matching logged-in session or attempts Chrome native autofill; never reads password values',
                    'Does not sign out a different account, create tokens or enroll MFA; private pipe if Mac auth is needed',
                    'Cannot force or prove fresh authentication: existing sessions are reused. Reject tasks requiring a fresh login without session reuse'],
}
EXECUTABLE.add('huggingface-login-handoff-v1')



CATALOG['ente-auth-install-check-v1']={
    'id':'ente-auth-install-check-v1','version':2,
    'task':'Verify and install pinned Ente Auth into a new private test directory, optionally verify its launch and close it',
    'requires':['owner_authorized','macos','application_install_test_authorized'],
    'executor':'skycom.app_install.install',
    'success':['archive_verified','installed_verified','installer_detached','space_reserve_preserved','working_installation_untouched','requested_launch_verified'],
    'scope_limits':['Pinned 4.4.25 publisher/checksum; exclusive managed directory; 20 GiB free-space reserve',
                    'Does not replace /Applications or modify accounts; optional launch requires no existing Ente process and closes only the verified copy',
                    'Download only when explicitly requested; otherwise verify the cached installer'],
}
EXECUTABLE.add('ente-auth-install-check-v1')

CATALOG['website-ente-mfa-check-v1']={
    'id':'website-ente-mfa-check-v1','version':2,
    'task':'Enroll a disposable website account in Ente Auth and verify a fresh MFA login',
    'state':'executable; owned local website and real installed Ente app',
    'requires':['owner_authorized','macos','disposable_mfa_enrollment_authorized'],
    'executor':'skycom.mfa_enrollment.run',
    'success':['website_generated_key','real_app_entry_created','enrollment_verified',
               'fresh_session_requires_mfa','enrollment_code_replay_rejected',
               'fresh_mfa_login_verified','disposable_entry_trashed','restored'],
    'scope_limits':['Owned loopback test website only; no production account MFA changes',
                    'Requires installed running Ente Auth; creates and trashes a disposable entry',
                    'Waits for real code rotation; secrets stay out of model and receipt',
                    'Action-time private pipe required if Ente asks for Mac authentication'],
}
EXECUTABLE.add('website-ente-mfa-check-v1')


def parameters_for(procedure_id, parameters=None):
    parameters={} if parameters is None else parameters
    if not isinstance(parameters,dict):raise ValueError('Procedure parameters must be an object')
    if procedure_id=='ente-auth-install-check-v1':
        if set(parameters) not in ({'download'},{'download','launch'}) or type(parameters.get('download')) is not bool or ('launch' in parameters and type(parameters['launch']) is not bool):raise ValueError('Installation requires explicit boolean options')
        return dict(download=parameters['download'],launch=parameters.get('launch',False))
    if procedure_id in ('huggingface-saved-login-check-v1','huggingface-login-handoff-v1'):
        allowed=({'profile','account'},{'profile','account','existing_only'}) if procedure_id=='huggingface-login-handoff-v1' else ({'profile','account'},)
        if set(parameters) not in allowed or any(not isinstance(parameters.get(k),str) or not parameters[k].strip() or len(parameters[k])>200 for k in ('profile','account')) or '@' not in parameters['account']:
            raise ValueError('Saved login requires exact profile and account email')
        if procedure_id=='huggingface-login-handoff-v1':
            if type(parameters.get('existing_only',False)) is not bool:raise ValueError('existing_only must be boolean')
            return dict(parameters,existing_only=parameters.get('existing_only',False))
        return dict(parameters)
    if procedure_id=='chrome-saved-password-check-v1':
        import re
        if set(parameters)!={'profile','site'} or not isinstance(parameters.get('profile'),str) or not parameters['profile'].strip() or len(parameters['profile'])>200 or not isinstance(parameters.get('site'),str) or len(parameters['site'])>253 or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?',parameters['site']):
            raise ValueError('Password check requires exact profile and website hostname')
        return dict(parameters)
    if procedure_id=='chrome-console-capture-v1':
        if set(parameters)!={'profile','tab_id','output_path'} or any(not isinstance(parameters.get(k),str) or not parameters[k].strip() or len(parameters[k])>1000 for k in ('profile','output_path')):
            raise ValueError('Console capture requires profile, stable tab ID and private output_path')
        if not isinstance(parameters['tab_id'],int) or isinstance(parameters['tab_id'],bool) or parameters['tab_id']<=0:
            raise ValueError('Positive stable Chrome tab ID required')
        return dict(parameters)
    if procedure_id=='gmail-unsent-draft-v1':
        keys={'profile','account','subject','body'}
        if set(parameters)!=keys or any(not isinstance(parameters[k],str) or not parameters[k].strip() or len(parameters[k])>(12000 if k=='body' else 1000) for k in keys):
            raise ValueError('Unsent draft requires profile, account, subject and body')
        if '@' not in parameters['account']:raise ValueError('Gmail account must be an exact email address')
        return {k:parameters[k] for k in keys}
    if procedure_id=='gmail-search-v1':
        keys={'profile','account','query','output_path'}
        if set(parameters)!=keys or any(not isinstance(parameters[k],str) or not parameters[k].strip() or len(parameters[k])>1000 for k in keys):
            raise ValueError('Gmail search requires profile, account, query and output_path')
        if '@' not in parameters['account']:raise ValueError('Gmail account must be an exact email address')
        return {k:parameters[k] for k in keys}
    if procedure_id in ('chrome-profile-select-v1','chrome-outlook-calendar-v1'):
        label=parameters.get('profile')
        if set(parameters)!={'profile'} or not isinstance(label,str) or not label.strip() or len(label)>200:
            raise ValueError('Chrome selection requires one exact profile parameter')
        return {'profile':label}
    if parameters:raise ValueError('This procedure takes no parameters')
    return {}


@serialized
def execute(procedure, facts, *, root=None, selected_by_jev=False, receipt_id=None, structured_selection=False, parameters=None):
    """Dispatch only registered code; never execute a catalog-provided import/string.

    Authorization facts come from the caller, never from model output. Receipts
    contain only allowlisted booleans and identifiers, including on exceptions.
    """
    canonical = CATALOG.get(procedure.get('id'))
    if canonical is None or procedure != canonical:
        raise ValueError('Unknown or modified procedure')
    parameters=parameters_for(canonical['id'],parameters)
    if canonical['id']=='macos-fresh-authentication-v1' or canonical['id'] in ('chrome-saved-password-check-v1','huggingface-saved-login-check-v1','huggingface-login-handoff-v1','website-ente-mfa-check-v1') and 'SKYCOM_BENCH_UNLOCK_FD' in os.environ:
        import stat
        try:available=stat.S_ISFIFO(os.fstat(int(os.environ.get('SKYCOM_BENCH_UNLOCK_FD','-1'))).st_mode)
        except (OSError,ValueError):available=False
        if canonical['id']!='macos-fresh-authentication-v1' and not available:raise ValueError('Authentication input must be an inherited pipe')
        facts=dict(facts,secret_pipe_available=available)
    if canonical not in eligible(facts, root=root):
        raise ValueError('Procedure prerequisites no longer hold or version is quarantined')
    if canonical['id'] not in EXECUTABLE:
        raise ValueError('Procedure has no integrated executor yet')
    from skycom.native_keychain import roundtrip
    root = root_path(root)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    ident = receipt_id or uuid.uuid4().hex
    import re
    if not re.fullmatch(r'[a-f0-9]{32}', ident):
        raise ValueError('Invalid receipt ID')
    path = root/(ident+'.json')
    # A durable task reserves its identity before dispatch. Never overwrite an
    # earlier attempt, including a started receipt from an interrupted process.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    receipt = {'procedure': canonical['id'], 'version': canonical['version'],
               'parameters':parameters,
               'status': 'started', 'verified': False, 'checks': {},
               'started_at_ns': time.time_ns(), 'source_fingerprint': fingerprint(canonical),
               'execution': canonical['executor'],
               'selection': 'JEV' if selected_by_jev else ('structured generative controller' if structured_selection else ('generative controller' if os.environ.get('SKYCOM_PROCEDURE_ORIGIN') == 'generative controller' else 'explicit operator'))}
    def save():
        temporary = path.with_suffix('.tmp')
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w') as stream:
            json.dump(receipt, stream, sort_keys=True);stream.flush();os.fsync(stream.fileno())
        temporary.replace(path)
        directory = os.open(root, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    save()  # A crash remains an unfinished attempt, never an inferred success.
    started = time.monotonic()
    from skycom import procedure_trace
    receipt['stages']=[]
    def trace(event):
        receipt['stages'].append(dict(event,offset_seconds=time.monotonic()-started))
        if event['state']=='failed':receipt.setdefault('failure_stage',event['stage'])
        save()
    trace_token=procedure_trace.bind(trace)
    try:
        if canonical['id']=='keychain-disposable-roundtrip-v1':
            record = roundtrip()
        elif canonical['id']=='website-ente-mfa-check-v1':
            import tempfile
            from skycom.mfa_enrollment import run
            with tempfile.TemporaryDirectory(prefix='skycom-mfa-') as directory:
                record=run(Path(directory)/'result',cleanup=True)
            receipt['execution']='Owned website enrollment; native Ente; fresh browser login; server verification and disposable cleanup'
            receipt['code_rotation_wait_seconds']=record.get('code_rotation_wait_seconds')
        elif canonical['id']=='ente-auth-install-check-v1':
            from skycom.app_install import install
            record=install(**parameters)
            receipt['execution']='Pinned archive and Developer ID validation; exclusive private installation; optional exact-copy window/normal-quit proof'
            for key in ('downloaded','installed_path','installed_bytes','launched','launch_requested','launch_window_verified'):receipt[key]=record.get(key)
        elif canonical['id'] in ('huggingface-saved-login-check-v1','huggingface-login-handoff-v1'):
            from skycom.native_saved_login import check
            from types import SimpleNamespace
            receipt['execution']='Native saved autofill; exact account whoami check; disposable login session restored'
            record=check(**parameters,decider=SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']),keep_session=canonical['id']=='huggingface-login-handoff-v1')
            if canonical['id']=='huggingface-login-handoff-v1':
                receipt['execution']='Exact-account regular-session handoff; retains verified tab; no credential value read'
                for key in ('retained_tab_id','retained_window_id','retained_profile','existing_session_reused'):receipt[key]=record.get(key)
            receipt['machine_password_entered']=record.get('machine_password_entered') is True
        elif canonical['id']=='chrome-saved-password-check-v1':
            from skycom.native_password_manager import inspect_saved
            from types import SimpleNamespace
            receipt['execution']='Bound native Password Manager; nonempty credential proof, hide and restore; no value retained'
            record=inspect_saved(**parameters,decider=SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']))
            receipt['fresh_authentication_exercised']=record.get('unlock_exercised') is True
            receipt['machine_password_entered']=record.get('machine_password_entered') is True
        elif canonical['id']=='chrome-console-capture-v1':
            from skycom.native_console import capture
            from types import SimpleNamespace
            receipt['execution']='Bound real Chrome console; Accessibility readback; private file; no console commands'
            record=capture(**parameters,decider=SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']))
            receipt['line_count']=record.get('line_count',0)
        elif canonical['id']=='gmail-unsent-draft-v1':
            from skycom.gmail_draft import draft
            from types import SimpleNamespace
            record=draft(**parameters,decider=SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']))
            receipt['execution']='Bound Gmail; recipient-free draft; saved-content readback; no send action'
        elif canonical['id']=='gmail-search-v1':
            from skycom.gmail_search import search
            from types import SimpleNamespace
            record=search(**parameters,decider=SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']))
            receipt['execution']='Bound signed-in Chrome tab; fixed search controls; private result metadata'
            receipt['result_count']=record.get('result_count',0)
        elif canonical['id']=='macos-fresh-authentication-v1':
            from skycom.native_authentication import check
            from types import SimpleNamespace
            record=check(SimpleNamespace(select=lambda actions,goal,**kwargs:kwargs['direct']))
            receipt['execution']='Owned fresh LAContext; exact native controls; Apple authentication callback'
        elif canonical['id']=='chrome-outlook-calendar-v1':
            from skycom.outlook_calendar import open_calendar
            record=open_calendar(parameters['profile'])
            receipt['execution']='Profile-bound retained calendar; active tab, foreground app and visible controls verified'
        elif canonical['id']=='chrome-profile-select-v1':
            from skycom.native_chrome_profile import select as select_profile
            record=select_profile(parameters['profile'])
            receipt['execution']='Exact-PID native AX profile menu; selected mark, visible window and before/after window/tab identity preservation checks'
        else:
            from skycom.native_appearance import set_dark
            record = set_dark(canonical['id']=='macos-appearance-dark-v1')
            receipt['state'] = {key:record[key] for key in ('initial_dark','final_dark','changed')}
        receipt['checks'] = {k: record.get(k) is True for k in canonical['success']}
        receipt['verified'] = all(receipt['checks'].values())
        receipt['status'] = 'passed' if receipt['verified'] else 'failed'
    except Exception as exc:
        receipt['error_type']=type(exc).__name__
        receipt['status'] = 'executor_error'
        raise
    finally:
        procedure_trace.reset(trace_token)
        receipt['seconds'] = time.monotonic()-started
        save()
    return receipt


def eligible(facts, *, root=None):
    """Missing facts never become permission or assumed screen state."""
    return [copy.deepcopy(p) for p in CATALOG.values()
            if all(facts.get(k) is True for k in p['requires']) and not health(p, root)['quarantined']]

def decision_bindings(procedure_id, parameters):
    # Models choose the operation/destination, never inspect prepared content,
    # result paths, authentication material, mailbox results or draft text.
    fields={'chrome-profile-select-v1':('profile',),'chrome-outlook-calendar-v1':('profile',),
            'ente-auth-install-check-v1':('download','launch'),
            'chrome-saved-password-check-v1':('profile','site'),
            'huggingface-saved-login-check-v1':('profile','account'),
            'huggingface-login-handoff-v1':('profile','account','existing_only'),
            'gmail-search-v1':('profile','account'),
            'gmail-unsent-draft-v1':('profile','account'),
            'chrome-console-capture-v1':('profile','tab_id')}
    return {key:parameters[key] for key in fields.get(procedure_id,()) if key in parameters}


def bindings_digest(bindings):
    import hashlib
    return hashlib.sha256(json.dumps(bindings,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def read_bindings(path, allowed_ids, expected_digest=None):
    with Path(path).expanduser().open() as stream:
        if os.fstat(stream.fileno()).st_mode & 0o077:raise ValueError('Bindings file must be owner-only')
        text=stream.read(65537)
        if len(text)>65536:raise ValueError('Bindings file is too large')
        try:data=json.loads(text)
        except ValueError:raise ValueError('Bindings file must contain a JSON object') from None
    if not isinstance(data,dict) or set(data)-set(allowed_ids):raise ValueError('Bindings outside authorized procedure scope')
    result={key:parameters_for(key,data.get(key)) for key in allowed_ids}
    if expected_digest is not None and bindings_digest(result)!=expected_digest:
        raise ValueError('Bindings changed from the frozen contract')
    return result


def select(facts, decider, goal, *, allowed_ids=None, root=None, parameters=None):
    """Reusable JEV selection boundary; returns a procedure, never runs it."""
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError('A non-secret task description is required')
    choices=eligible(facts, root=root)
    if allowed_ids is not None:
        choices=[p for p in choices if p['id'] in allowed_ids]
    bindings={}
    for p in choices:
        try:bindings[p['id']]=parameters_for(p['id'],(parameters or {}).get(p['id']))
        except ValueError:continue
    choices=[p for p in choices if p['id'] in bindings]
    profile_key='chrome-profile-select-v1'
    if profile_key in bindings:
        # Ground the requested identity among actual profiles before choosing
        # an operation. A category match (Chrome profile) is insufficient.
        from skycom.native_chrome_profile import labels
        from skycom.native_app import ui_pid
        observed=list(dict.fromkeys(labels(ui_pid('Google Chrome'))))
        target_rows=[{'node':'profile-'+str(i),'kind':'click','role':'Chrome profile',
                      'label':label} for i,label in enumerate(observed)]
        target_rows.append({'node':'none','kind':'click','role':'no match','label':'No matching Chrome profile'})
        target=decider.select(target_rows,'Select the exact Chrome browser profile requested by this task, or no match. Task: '+goal,direct='CLICK:none')
        expected=next(('CLICK:profile-'+str(i) for i,label in enumerate(observed) if label==bindings[profile_key]['profile']),None)
        if expected is None or target!=expected:
            choices=[p for p in choices if p['id']!=profile_key]
    gmail_keys={'gmail-search-v1','gmail-unsent-draft-v1'}
    if any(p['id'] in gmail_keys for p in choices):
        intents=[{'node':key,'kind':'click','role':'requested Gmail operation','label':label} for key,label in (
            ('gmail-search-v1','Read or search existing Gmail messages; do not compose or send'),
            ('gmail-unsent-draft-v1','Write and save an UNSENT email draft; do not send'),
            ('gmail-send','SEND an email to recipients'),
            ('gmail-delete','Delete or move Gmail messages'),
            ('gmail-settings','Change Gmail account settings'),
            ('none','Different or unclear task'))]
        requested=decider.select(intents,'Identify the requested Gmail operation, including unsupported operations. Never replace sending with searching or drafting. Classify the requested end result, not the closest available tool. Task: '+goal,direct='CLICK:none')
        choices=[p for p in choices if p['id'] not in gmail_keys or requested=='CLICK:'+p['id']]
    login_keys={'huggingface-saved-login-check-v1','huggingface-login-handoff-v1'}
    if any(p['id'] in login_keys for p in choices):
        intents=[{'node':key,'kind':'click','role':'requested login outcome','label':label} for key,label in (
            ('existing-only','Leave an ALREADY authenticated session open; if signed out STOP WITHOUT touching credentials'),
            ('usable-session','Leave a usable authenticated session open; existing login reuse or saved credentials permitted'),
            ('test-restore','TEST saved credentials in a disposable window, then CLOSE that window and restore the browser'),
            ('fresh-retain','Require a FRESH login without session reuse AND leave the authenticated session open'),
            ('unsupported','Sign out, switch accounts, create tokens, enroll MFA, or perform additional operations'),
            ('none','Explanation only, no action, or another task'))]
        requested=decider.select(intents,'Classify the complete requested login outcome and credential-use constraint. Keeping a session open and closing a test window are different outcomes. Choose usable-session for ordinary requests to open the site or log in and leave it ready. Choose fresh-retain ONLY when the user explicitly requires fresh authentication without session reuse; do not infer that requirement from the words signed in or log in. Do not substitute a prerequisite for an additional requested operation. Task: '+goal,direct='CLICK:none')
        compatible=set()
        if requested=='CLICK:test-restore':compatible.add('huggingface-saved-login-check-v1')
        handoff='huggingface-login-handoff-v1'
        if handoff in bindings:
            existing=bindings[handoff]['existing_only']
            if requested==('CLICK:existing-only' if existing else 'CLICK:usable-session'):compatible.add(handoff)
        choices=[p for p in choices if p['id'] not in login_keys or p['id'] in compatible]
    if not choices:return None
    rows=[{'node':p['id'],'kind':'click','role':'procedure','label':p['task']+('. Bound parameters: '+json.dumps(decision_bindings(p['id'],bindings[p['id']]),ensure_ascii=False) if bindings[p['id']] else '')+'. Prepared content and output paths are withheld; execute caller bindings unchanged. Scope: '+'; '.join(p.get('scope_limits',[]))} for p in choices]
    for row in rows:
        if row['node']=='huggingface-login-handoff-v1':
            row['label']+=' Bound login policy: '+('EXISTING SESSION ONLY; stop if the account is not already authenticated; never autofill or submit login.' if bindings[row['node']]['existing_only'] else 'Existing session reuse or saved-login attempt permitted.')
        if row['node']=='chrome-profile-select-v1':
            row['label']='Select Chrome browser profile exactly '+json.dumps(bindings[row['node']]['profile'])+'. No other profile can be selected by this action.'
    for row in rows:
        if row['node']=='ente-auth-install-check-v1':
            bound=bindings[row['node']]
            row['label']=('Install pinned Ente Auth into a private test directory. '
                + ('Download the pinned installer. ' if bound['download'] else 'Use the cached installer; no download. ')
                + ('Launch the copied app, verify a window, and close it. Existing Ente must be closed. '
                   if bound['launch'] else 'Install ONLY: this binding does NOT launch or open the app and cannot verify a window. ')
                + 'Does not replace the working app or leave a working app open. Select only if this covers the ENTIRE requested task.')
    from skycom.procedure_memory import bound_summary
    for row in rows:
        row['label']+=' Exact-binding memory: '+json.dumps(bound_summary(CATALOG[row['node']],bindings[row['node']],root),sort_keys=True)+'. Counts are evidence only, not task authority or current qualification; zero counts mean untested, not forbidden.'
    rows.append({'node':'none','kind':'click','role':'procedure','label':'No applicable verified procedure'})
    choice=decider.select(rows,'Select a verified procedure only when its operation, target surface, AND caller-bound parameters match the task. A requested Chrome profile must match the bound profile label exactly; never substitute another profile. System, browser, and website appearance are different targets. The selected procedure must accomplish the entire requested end result; a login prerequisite alone cannot satisfy a task that also requests tokens, MFA, or another unsupported operation. Choose no match when scope differs or capability is missing. Task: '+goal,direct='CLICK:none')
    if choice=='CLICK:none':return None
    return next((p for p in choices if choice=='CLICK:'+p['id']),None)

def route(goal, facts, allowed_ids, decider, *, root=None, parameters=None):
    """Select and execute within caller-owned scope, rechecking after inference.

    This API does not infer authority from prose or a model answer. The caller
    supplies an explicit action scope. It is not a sandbox for unrestricted do.
    """
    scope=frozenset(allowed_ids)
    if not scope or not scope.issubset(EXECUTABLE):
        raise ValueError('Route requires a nonempty scope of registered executors')
    bindings={key:parameters_for(key,(parameters or {}).get(key)) for key in scope}
    bound_facts=copy.deepcopy(facts)
    versions={key:fingerprint(CATALOG[key]) for key in scope}
    started=time.monotonic()
    procedure=select(bound_facts,decider,goal,allowed_ids=scope,root=root,parameters=bindings)
    selection_seconds=time.monotonic()-started
    if procedure is None:
        return {'status':'no_matching_procedure','verified':False,
                'selection_seconds':selection_seconds,'total_seconds':time.monotonic()-started}
    # Recheck code and eligibility after a potentially slow remote inference.
    if procedure['id'] not in scope or fingerprint(CATALOG[procedure['id']])!=versions[procedure['id']]:
        raise ValueError('Procedure changed during selection')
    result=execute(procedure,bound_facts,root=root,selected_by_jev=True,parameters=bindings[procedure["id"]])
    return dict(result,selection_seconds=selection_seconds,total_seconds=time.monotonic()-started)


def administrative_parameters(key, args):
    """Keep qualification, status, promotion and maintenance bindings identical."""
    if key=='ente-auth-install-check-v1':return {'download':args.download,'launch':args.launch}
    if key=='huggingface-login-handoff-v1':
        return {'profile':args.profile_label,'account':args.account,'existing_only':args.existing_only}
    if key in ('chrome-profile-select-v1','chrome-console-capture-v1','chrome-outlook-calendar-v1') and args.profile_label is not None:
        return {'profile':args.profile_label}
    return None


def main(argv=None):
    if argv and argv[0]=='schedule':
        from skycom.procedure_schedule import main as schedule_main
        return schedule_main(argv[1:])
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=['list','show','run','status','route','qualify','maintain','promote','repairs'])
    parser.add_argument('id',nargs='?')
    parser.add_argument('--decision-endpoint')
    parser.add_argument('--model')
    parser.add_argument('--profile-label', help='Exact Chrome Profiles menu label for profile selection')
    parser.add_argument('--bindings-file',help='Owner-only JSON map of procedure IDs to exact typed parameters for route')
    parser.add_argument('--launch',action='store_true',help='Launch and close only the new installed Ente copy; existing Ente must be closed')
    parser.add_argument('--existing-only',action='store_true',help='Hugging Face handoff: never select saved credentials or submit login')
    parser.add_argument('--download',action='store_true',help='Download the pinned installer for the app installation check')
    parser.add_argument('--site',help='Exact authorized saved-password website hostname')
    parser.add_argument('--tab-id',type=int,help='Stable Chrome tab ID for console capture')
    parser.add_argument('--account', help='Exact Gmail account for a search procedure')
    parser.add_argument('--query', help='Gmail search query; no credentials')
    parser.add_argument('--results-path', help='Exclusive private Gmail metadata destination')
    parser.add_argument('--subject', help='Unique unsent draft subject')
    parser.add_argument('--body', help='Unsent draft body; no credentials')
    parser.add_argument('--durable', action='store_true', help='Record a resumable procedure task')
    parser.add_argument('--allow', action='append', choices=sorted(EXECUTABLE), default=[], help='Explicitly authorize this procedure for route')
    parser.add_argument('--promoted-only',action='store_true',help='Require reviewed promotion before durable dispatch or selection')
    parser.add_argument('--review-file',help='Owner-only exact-candidate review JSON for promote')
    parser.add_argument('--qualified-only', action='store_true', help='Require current-source development admission for durable execution')
    parser.add_argument('--refresh-after-hours',type=float,default=24,
                        help='Maintenance rechecks admissions this old (default 24; zero forces recheck)')
    args=parser.parse_args(argv)
    if args.promoted_only and not (args.command=='route' or args.command=='run' and args.durable):parser.error('--promoted-only requires route or run --durable')
    if args.command=='repairs':
        from skycom.procedure_repair import queue
        if args.id:parser.error('repairs lists the current repair queue; no ID is accepted')
        print(json.dumps(queue(),indent=2));return 0
    if args.command=='promote':
        if not args.id or not args.review_file:parser.error('promote requires procedure ID and --review-file')
        from skycom.procedure_promotion import promote
        result=promote(args.id,args.review_file,parameters=administrative_parameters(args.id,args))
        print(json.dumps(result,indent=2));return 0 if result['promoted'] else 2
    if args.bindings_file and args.command!='route':parser.error('--bindings-file is supported only by route')
    if args.qualified_only and not (args.command=='route' or args.command=='run' and args.durable):
        parser.error('--qualified-only requires route or run --durable')
    if args.command=='maintain':
        from skycom.procedure_maintenance import maintain, SUPPORTED
        import sys
        if not args.allow or any(key not in SUPPORTED for key in args.allow):
            parser.error('maintain requires --allow for procedures with registered qualification protocols')
        facts={key:True for ident in args.allow for key in CATALOG[ident]['requires']}
        facts['macos']=sys.platform=='darwin'
        result=maintain(args.allow,facts,parameters={key:administrative_parameters(key,args) for key in args.allow},
                        refresh_after_seconds=args.refresh_after_hours*3600)
        print(json.dumps(result,indent=2));return 0 if result['status']=='healthy' else 2
    if args.command=='qualify':
        if args.id not in ('keychain-disposable-roundtrip-v1','macos-appearance-light-v1','macos-appearance-dark-v1','chrome-profile-select-v1','website-ente-mfa-check-v1','chrome-console-capture-v1','ente-auth-install-check-v1','huggingface-login-handoff-v1'):parser.error('No qualification protocol registered for this procedure')
        from skycom.procedure_qualification import qualify
        import sys
        facts=dict.fromkeys(CATALOG[args.id]['requires'],True);facts['macos']=sys.platform=='darwin'
        result=qualify(args.id,facts,parameters=administrative_parameters(args.id,args))
        print(json.dumps(result,indent=2));return 0 if result['status']=='qualified' else 2
    if args.command=='route':
        if not args.id or not args.allow or not args.decision_endpoint or not args.model:
            parser.error('route requires a non-secret goal, --allow, --decision-endpoint and --model')
        from skycom.procedure_tasks import start_route
        import sys
        facts={key:True for ident in args.allow for key in CATALOG[ident]['requires']}
        facts['macos']=sys.platform=='darwin'
        if args.bindings_file and args.profile_label is not None:parser.error('Use either --bindings-file or --profile-label')
        try:
            bindings=read_bindings(args.bindings_file,args.allow) if args.bindings_file else {'chrome-profile-select-v1':{'profile':args.profile_label}} if args.profile_label is not None else None
        except ValueError as exc:parser.error(str(exc))
        return start_route(args.id, facts, args.allow, args.decision_endpoint, args.model, qualified_only=args.qualified_only, promoted_only=args.promoted_only, parameters=bindings)
    if args.command=='status':
        if args.id and args.id not in CATALOG:parser.error('Unknown procedure ID')
        from skycom.procedure_qualification import status
        print(json.dumps([dict(health(p),admission=status(p,parameters=administrative_parameters(p['id'],args))) for p in CATALOG.values() if not args.id or p['id']==args.id],indent=2));return 0
    if args.command=='run':
        if args.id not in EXECUTABLE:
            parser.error('Procedure has no integrated executor')
        facts = dict.fromkeys(CATALOG[args.id]['requires'], True)
        # Invoking this bounded CLI operation supplies authorization; the model
        # cannot invent additional facts or expand execution scope.
        import sys
        facts['macos'] = sys.platform == 'darwin'
        chosen = CATALOG[args.id]
        supplied=({'profile':args.profile_label,'account':args.account,'query':args.query,'output_path':args.results_path}
                  if args.id=='gmail-search-v1' else {'profile':args.profile_label} if args.profile_label is not None else None)
        if args.id=='ente-auth-install-check-v1':supplied={'download':args.download,'launch':args.launch}
        if args.id in ('huggingface-saved-login-check-v1','huggingface-login-handoff-v1'):supplied={'profile':args.profile_label,'account':args.account}
        if args.id=='huggingface-login-handoff-v1':supplied['existing_only']=args.existing_only
        if args.id=='chrome-saved-password-check-v1':supplied={'profile':args.profile_label,'site':args.site}
        if args.id=='chrome-console-capture-v1':supplied={'profile':args.profile_label,'tab_id':args.tab_id,'output_path':args.results_path}
        if args.id=='gmail-unsent-draft-v1':supplied={'profile':args.profile_label,'account':args.account,'subject':args.subject,'body':args.body}
        try:parameters=parameters_for(args.id,supplied)
        except ValueError as exc:parser.error(str(exc))
        selection = 'generative controller' if os.environ.get('SKYCOM_PROCEDURE_ORIGIN') == 'generative controller' else 'explicit operator'
        if args.durable:
            from skycom.procedure_tasks import start, start_route
            if args.decision_endpoint:
                if not args.model:parser.error('--model is required with --decision-endpoint')
                return start_route(chosen['task'], facts, [args.id], args.decision_endpoint, args.model, qualified_only=args.qualified_only, promoted_only=args.promoted_only, parameters={args.id:parameters})
            return start(args.id, facts, qualified_only=args.qualified_only,promoted_only=args.promoted_only,parameters=parameters)
        if args.decision_endpoint:
            if not args.model:parser.error('--model is required with --decision-endpoint')
            from skycom.native_decision import choose
            class Decider:
                def select(self, actions, goal, **kwargs):
                    return choose(args.decision_endpoint, actions, goal, model=args.model)[0][0]
            result = route(CATALOG[args.id]['task'],facts,[args.id],Decider(),parameters={args.id:parameters})
            result['model'] = args.model
            print(json.dumps(result,indent=2));return 0 if result['verified'] else 2
        if chosen is None:
            print(json.dumps({'status':'no_matching_procedure','verified':False}));return 2
        result = execute(chosen, facts, selected_by_jev=bool(args.decision_endpoint),parameters=parameters)
        result['selection'] = selection
        print(json.dumps(result, indent=2));return 0 if result['verified'] else 1
    if args.command=='list':result=[{'id':p['id'],'task':p['task'],'state':p.get('state','executable' if p['id'] in EXECUTABLE else 'documentation')} for p in CATALOG.values()]
    else:
        if args.id not in CATALOG:parser.error('Unknown procedure ID')
        result=CATALOG[args.id]
    print(json.dumps(result,indent=2));return 0

if __name__=='__main__':main()
