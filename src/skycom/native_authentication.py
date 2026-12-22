"""Owner-authorized native authentication transport; submission is not outcome proof."""
import os
import time
from skycom.native_app import frontmost_application
from skycom.native_ui import observe,select_native


def current_dialog(pid,purpose):
    """Rebind after inference; never send a secret through a stale AX handle."""
    from AppKit import NSRunningApplication
    app=NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None or app.bundleIdentifier()!='com.apple.LocalAuthentication.UIAgent':
        raise RuntimeError('Authentication process identity changed')
    if int(frontmost_application().processIdentifier())!=pid:
        raise RuntimeError('Authentication lost foreground ownership')
    rows,handles,labels=observe(pid)
    secure=[r for r in rows if r.get('subrole')=='AXSecureTextField']
    ok=[r for r in rows if r.get('label')=='OK']
    cancel=[r for r in rows if r.get('label')=='Cancel']
    if purpose not in labels or len(secure)!=1 or len(ok)!=1 or len(cancel)!=1:
        raise RuntimeError('Authentication dialog purpose or controls changed')
    return secure[0],ok[0],handles

def unlock(record,decider,purpose="Google Chrome"):
    """Only fill a native authentication dialog with a secure field and OK/Cancel."""
    from AppKit import NSWorkspace
    from skycom.lanes.dlaya import act,attr
    deadline=time.monotonic()+8
    while time.monotonic()<deadline:
        frontmost_application()  # Deliver app activation/authentication notifications.
        auth=[a for a in NSWorkspace.sharedWorkspace().runningApplications()
              if a.localizedName()=='coreautha' and a.bundleIdentifier()=='com.apple.LocalAuthentication.UIAgent' and observe(a.processIdentifier())[0]]
        app=auth[0] if len(auth)==1 else frontmost_application()
        name=str(app.localizedName());pid=int(app.processIdentifier())
        if name=='coreautha' and app.bundleIdentifier()!='com.apple.LocalAuthentication.UIAgent':
            raise RuntimeError('Authentication bundle identity not verified')
        if name not in ('coreautha','Google Chrome','SecurityAgent','CoreServicesUIAgent','CoreAuthUI','LocalAuthenticationRemoteService'):
            raise RuntimeError('Authentication lost foreground ownership')
        rows,handles,labels=observe(pid)
        secure=[r for r in rows if r['subrole']=='AXSecureTextField']
        ok=[r for r in rows if r['label']=='OK']
        cancel=[r for r in rows if r['label']=='Cancel']
        password_button=[r for r in rows if r['label'] in ('Use Password…','Use Password','Enter password')]
        if name=='coreautha' and password_button and cancel:
            if purpose not in labels or len(password_button)!=1:raise RuntimeError('Authentication purpose not verified')
            label=password_button[0]['label']
            select_native(pid,decider,label,'Choose the password option to authenticate with the authorized machine password',allowed={label,'Cancel'})
            continue
        if secure and ok and cancel and len(secure)==len(ok)==1:
            if name!='coreautha' or purpose not in labels:raise RuntimeError('Authentication purpose not verified')
            record['unlock_prompt_verified']=True
            record['unlock_executor']='macOS Accessibility: AXValue secure field, AXPress or AXConfirm button'
            record['unlock_secret_transport']='inherited anonymous pipe; excluded from model requests'
            field=secure[0]
            choice=decider.select([dict(field,label='Machine password')],
                'Fill the machine password field in the verified authentication dialog',direct='TYPE_TEXT:'+field['node'])
            if choice!='TYPE_TEXT:'+field['node']:raise RuntimeError('Model did not select the secure password field')
            field,button,fresh_handles=current_dialog(pid,purpose)
            fd=os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None)
            if fd is None:record['status']='unlock_input_required';return False
            fd=int(fd)
            try:secret=os.read(fd,4096).decode()
            finally:os.close(fd)
            # Secret travels only from the inherited pipe to AX, never model or receipt.
            try:
                if not act(fresh_handles[field['node']],secret):raise RuntimeError('Secure field rejected AX input')
            finally:secret=None
            record['machine_password_entered']=True
            choice=decider.select([ok[0],cancel[0]],'Confirm the authorized authentication with OK',direct='CLICK:'+ok[0]['node'])
            if choice!='CLICK:'+ok[0]['node']:raise RuntimeError('Model did not confirm authentication')
            _,button,fresh_handles=current_dialog(pid,purpose)
            if not act(fresh_handles[button['node']]):raise RuntimeError('Authentication confirmation failed')
            return True
        time.sleep(.1)
    record.update(status='unlock_prompt_unavailable',observed_authentication_controls=[r['label'] for r in rows if r['label'] in ('OK','Cancel','Use Password…','Use Password')])
    return False


import json
import subprocess
from skycom.native_helpers import binary

AUTH_SOURCE = 'import Foundation\nimport LocalAuthentication\nlet context = LAContext()\ncontext.localizedFallbackTitle = "Use Password"\ncontext.touchIDAuthenticationAllowableReuseDuration = 0\ncontext.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: "Skycom fresh authentication benchmark") { success, error in\n    let result: [String: Any] = ["authenticated": success, "error_code": (error as NSError?)?.code ?? 0]\n    let data = try! JSONSerialization.data(withJSONObject: result, options: [.sortedKeys])\n    print(String(data: data, encoding: .utf8)!)\n    exit(success ? 0 : 1)\n}\nRunLoop.main.run()\n'

def check(decider):
    record={}
    from skycom.native_app import activate_pid
    from AppKit import NSWorkspace
    started=time.monotonic();exe,digest=binary(AUTH_SOURCE,'skycom-auth-probe')
    record['fixture_build_seconds']=time.monotonic()-started
    record['fixture_source_sha256']=digest
    original=frontmost_application().processIdentifier()
    child=subprocess.Popen([str(exe)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        if not unlock(record,decider,purpose='skycom-auth-probe'):return record
        stdout,_=child.communicate(timeout=15)
        result=json.loads(stdout)
        record.update(os_authentication_verified=result.get('authenticated') is True,
                      fresh_context=True,verified=result.get('authenticated') is True and record.get('machine_password_entered') is True,
                      attribution='Fresh LAContext test app; Caller-supplied control selection; Accessibility executes; Apple API verifies authentication')
    finally:
        if child.poll() is None:child.terminate();child.wait(timeout=5)
        # The owned LAContext dies with its child process; original app regains focus.
        activate_pid(original);record['restored']=int(frontmost_application().processIdentifier())==int(original)

    return record
