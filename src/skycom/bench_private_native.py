"""Native private journey adapters; never enumerate AXValue into observations."""
import os
import time
from skycom.native_app import frontmost_application
from skycom.native_ui import redact_code_label,click_geometry,observe,select_native
from skycom.native_authentication import unlock
from skycom.bench_private import bindings,owned_tab,wait_for

def cancel_owned_authentication():
    from AppKit import NSWorkspace
    from skycom.lanes.dlaya import act
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.localizedName()!='coreautha' or app.bundleIdentifier()!='com.apple.LocalAuthentication.UIAgent':continue
        rows,handles,labels=observe(app.processIdentifier())
        cancel=[r for r in rows if r['label']=='Cancel']
        if 'Google Chrome' in labels and len(cancel)==1:
            act(handles[cancel[0]['node']])

def authenticator(options,record,decider):
    import subprocess
    cfg=bindings(options)
    if cfg.get('authenticator_device')=='phone':
        record.update(status='external_device_required',verified=False,restored=True,
                      error='Owner confirmed authenticator is on their phone; no phone-control adapter is configured.')
        return
    app=cfg.get('authenticator_app','Authenticator')
    result=subprocess.run(['open','-Ra',app],capture_output=True,text=True,timeout=10)
    record['requested_app']=app
    record['launch_services_found']=result.returncode==0
    if result.returncode:
        record.update(status='app_not_found',verified=False,restored=True,
                      error='No local Launch Services match. Owner clarification needed for the authenticator search surface or device.')
        return
    record.update(status='app_binding_required',verified=False,restored=True,
        error='Application exists; bind the actual account entry and verify its native UI before accessing a code.')

from skycom.native_saved_login import saved_suggestion,settled_suggestion

def saved_autofill(options,record,decider):
    from skycom.native_saved_login import check
    cfg=bindings(options)
    if cfg['login_url']!='https://huggingface.co/login':raise ValueError('No saved-login adapter for requested website')
    record.update(check(cfg['chrome_profile'],cfg['gmail_account'],decider))


def password_manager(options,record,decider):
    from skycom.native_password_manager import inspect_saved
    cfg=bindings(options);lookup=options.get('case')=='password-lookup'
    site=cfg.get('password_lookup_site','autodesk.com') if lookup else 'huggingface.co'
    record.update(inspect_saved(cfg['chrome_profile'],site,decider,lookup=lookup))


def masked_password(value):
    """Never let a short secret become fully visible in the receipt."""
    return value[:2]+'***'+value[-1:] if len(value)>3 else '***'



from skycom.native_password_manager import password_lookup_proof
