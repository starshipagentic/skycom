"""Direct development proof from website-generated setup key to real Ente login.

Ente is already installed. Navigation into its manual-entry form is included.
No credentials are saved in output.
"""
import argparse,json,subprocess,time
from pathlib import Path
from playwright.sync_api import sync_playwright
from skycom.bench_mfa_site import website
from skycom.bench_private_native import observe,click_geometry
from skycom.bench_totp import bound_code,totp
from skycom.native_app import ui_pid,activate_pid,frontmost_application
from skycom.lanes.dlaya import attr,act
from skycom.benchmark import write_json,source_identity
import ApplicationServices as AS


def static(pid,label):
    q=list(attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or [])
    found=[]
    while q:
        e=q.pop(0)
        if attr(e,'AXRole')=='AXStaticText' and attr(e,'AXValue')==label:found.append(e)
        q.extend(attr(e,'AXChildren') or [])
    if len(found)!=1:raise RuntimeError('Expected one static action: '+label)
    return found[0]


def run(output, *, endpoint=None, model=None, unlock_stdin=False, cleanup=True):
    from types import SimpleNamespace
    args=SimpleNamespace(output=output,endpoint=endpoint,model=model,unlock_stdin=unlock_stdin,cleanup=cleanup)
    import getpass,os
    inherited=os.environ.pop('SKYCOM_ENROLLMENT_UNLOCK_FD',None)
    if inherited is None:inherited=os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None)
    if inherited is not None:
        descriptor=int(inherited)
        try:unlock_secret=os.read(descriptor,4096).decode()
        finally:os.close(descriptor)
    else:
        unlock_secret=getpass.getpass('Authorized Mac password (hidden): ') if args.unlock_stdin else None
    output=Path(args.output);output.mkdir(parents=True,exist_ok=False)
    record={'attribution':'Direct Playwright and native Accessibility with observed Ente navigation; no model inference',
            'source':source_identity(),'verified':False}
    if args.endpoint:
        if not args.model:raise ValueError('Model identity required')
        record['attribution']='Authored journey; JEV selects observed browser controls; native Ente adapter and secret bindings execute directly; independent website state verifies'
        record['model']=args.model;record['decisions']=[]
    class Decider:
        def select(self,actions,goal,**kwargs):
            from skycom.native_decision import choose
            (choice,prob),evidence=choose(args.endpoint,actions,goal,model=args.model)
            record['decisions'].append(evidence)
            return choice
    def fill(page,label,value):
        if args.endpoint:
            from skycom.bench_private import step
            step(page.evaluate,Decider(),'Fill the supplied value in '+label,label,'fill',value)
        else:page.get_by_label(label,exact=True).fill(value)
    def click(page,label):
        if args.endpoint:
            from skycom.bench_private import step
            step(page.evaluate,Decider(),'Click '+label+' to submit the already-filled form or perform that named action',label)
        else:page.get_by_role('button',name=label,exact=True).click()
    def ensure_ente(pid):
        import os
        from AppKit import NSWorkspace
        from skycom.bench_private_native import unlock
        from types import SimpleNamespace
        front=frontmost_application()
        if front.bundleIdentifier()=='com.apple.LocalAuthentication.UIAgent':
            if unlock_secret is None:raise RuntimeError('Ente authentication requires an inherited secret')
            reader,writer=os.pipe();os.write(writer,unlock_secret.encode());os.close(writer)
            os.environ['SKYCOM_BENCH_UNLOCK_FD']=str(reader)
            try:
                decider=Decider() if args.endpoint else SimpleNamespace(select=lambda actions,goal,**kw:kw['direct'])
                if not unlock(record,decider,purpose='Ente Auth'):raise RuntimeError('Ente authentication did not submit')
            finally:
                try:os.close(reader)
                except OSError:pass
            deadline=time.monotonic()+4
            while frontmost_application().bundleIdentifier()=='com.apple.LocalAuthentication.UIAgent':
                if time.monotonic()>deadline:raise RuntimeError('Apple authentication dialog did not close')
                time.sleep(.1)
            record['ente_auth_dialog_closed']=True
        activate_pid(pid)
    original_pid=int(frontmost_application().processIdentifier())
    start=time.monotonic()
    try:
        with website() as (url,account),sync_playwright() as pw:
            browser=pw.chromium.launch()
            try:
                page=browser.new_page();page.goto(url)
                def login(page):
                    fill(page,'Username',account.username)
                    fill(page,'Password',account.password)
                    click(page,'Log in')
                login(page)
                click(page,'Enable two-factor authentication')
                page.wait_for_selector('#setup-key')
                seed=page.locator('#setup-key').inner_text()
                record['website_generated_key']=bool(seed)
                pid=ui_pid('Ente Auth');ensure_ente(pid)
                from skycom.native_ente import open_manual_entry
                record['navigation']=open_manual_entry(pid)
                time.sleep(.3)  # Let the verified Flutter form finish its transition.
                rows,handles,_=observe(pid)
                fields=[r for r in rows if r['role']=='AXTextField']
                if len(fields)!=4:raise RuntimeError('Manual entry form is not ready')
                record['fields_verified']=[]
                for index,value in enumerate([account.issuer,seed,account.username,'Disposable local website enrollment']):
                    fresh,handles,_=observe(pid)
                    row=[r for r in fresh if r['role']=='AXTextField'][index]
                    click_geometry(pid,handles[row['node']])
                    time.sleep(.1)
                    ensure_ente(pid)
                    fresh,handles,_=observe(pid)
                    row=[r for r in fresh if r['role']=='AXTextField'][index]
                    click_geometry(pid,handles[row['node']]);time.sleep(.1)
                    source='tell application "System Events" to tell (first process whose unix id is '+str(pid)+')\nkeystroke "a" using command down\nkeystroke '+json.dumps(value)+'\nend tell'
                    subprocess.run(['osascript'],input=source,text=True,capture_output=True,check=True,timeout=10)
                    end=time.monotonic()+2
                    while True:
                        current,current_handles,_=observe(pid)
                        current_fields=[r for r in current if r['role']=='AXTextField']
                        matched=len(current_fields)==4 and attr(current_handles[current_fields[index]['node']],'AXValue')==value
                        if matched or time.monotonic()>end:break
                        time.sleep(.05)
                    record['fields_verified'].append(matched)
                    if not matched:raise RuntimeError('Typed field did not verify; saving is blocked')
                record['entry_save_attempted']=True
                if not act(static(pid,'Save')):raise RuntimeError('Ente Save action failed')
                end=time.monotonic()+8
                while True:
                    try:_,code=bound_code(pid,account.issuer,account.username);break
                    except RuntimeError:
                        if time.monotonic()>end:raise
                        time.sleep(.2)
                record['real_app_entry_created']=True
                record['app_code_matches_current']=code==totp(seed)
                record['app_code_matches_previous']=code==totp(seed,time.time()-30)
                record['app_code_matches_next']=code==totp(seed,time.time()+30)
                print({k:v for k,v in record.items() if k.startswith('app_code')},flush=True)
                if not (record['app_code_matches_current'] or record['app_code_matches_previous']):
                    raise RuntimeError('Observed app code is not in the current accepted window')
                fill(page,'Authentication code',code)
                click(page,'Confirm enrollment')
                page.get_by_role('heading',name='Two-factor authentication enabled').wait_for()
                record['enrollment_verified']=account.enrollments==1
                click(page,'Log out')
                page.get_by_role('button',name='Log in',exact=True).wait_for()
                page.close()
                # A separate browser context has no preexisting cookies.
                context=browser.new_context();page=context.new_page();page.goto(url);login(page)
                page.get_by_role('button',name='Verify login',exact=True).wait_for()
                record['fresh_session_requires_mfa']=True
                fill(page,'Authentication code',code)
                click(page,'Verify login')
                page.locator('#result').filter(has_text='Rejected').wait_for()
                record['enrollment_code_replay_rejected']=account.mfa_logins==0
                waiting=time.monotonic();end=waiting+40
                while True:
                    _,fresh=bound_code(pid,account.issuer,account.username)
                    if fresh!=code:break
                    if time.monotonic()>end:raise RuntimeError('Authenticator code did not rotate')
                    time.sleep(.2)
                record['code_rotation_wait_seconds']=time.monotonic()-waiting
                fill(page,'Authentication code',fresh)
                click(page,'Verify login')
                page.get_by_role('heading',name='Two-factor authentication enabled').wait_for()
                record['fresh_mfa_login_verified']=account.mfa_logins==1
                record['verified']=all(record.get(k) is True for k in ('website_generated_key','real_app_entry_created','enrollment_verified','fresh_session_requires_mfa','enrollment_code_replay_rejected','fresh_mfa_login_verified'))
                seed=code=fresh=None
                if args.cleanup:
                    from skycom.native_ente import trash_disposable
                    cleanup_start=time.monotonic()
                    record['cleanup']=trash_disposable(pid,account.issuer,account.username,ensure_ente)
                    record['cleanup_seconds']=time.monotonic()-cleanup_start
                    record['verified']=record['verified'] and record['cleanup']['trashed']
                else:
                    record['app_entry_retained']='Disposable local entry only; server credentials and sessions discarded'
            finally:
                try:
                    if args.cleanup and record.get('entry_save_attempted') and not record.get('cleanup',{}).get('trashed'):
                        from skycom.native_ente import trash_disposable
                        record['cleanup']=trash_disposable(pid,account.issuer,account.username,ensure_ente)
                finally:browser.close()
    except Exception as exc:
        record['verified']=False
        record['error_type']=type(exc).__name__
        raise
    finally:
        unlock_secret=None
        try:
            activate_pid(original_pid)
            record['restored']=int(frontmost_application().processIdentifier())==original_pid
        except Exception:
            record['restored']=False
        record['disposable_entry_trashed']=record.get('cleanup',{}).get('trashed') is True
        record['verified']=record['verified'] and record['restored'] and (not args.cleanup or record['disposable_entry_trashed'])
        record['total_seconds']=time.monotonic()-start
        write_json(output/'result.json',record)
        print({k:v for k,v in record.items() if k not in ('source','decisions')},flush=True)

    return record
