"""Owner-bound Password Manager access; no credential values in results or decisions."""
import time
from skycom.browser_journey import owned_tab
from skycom.native_ui import observe,select_native
from skycom.native_authentication import unlock

def inspect_saved(profile,site,decider,*,lookup=True):
    import re
    if not isinstance(site,str) or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?',site):raise ValueError('Exact saved website hostname required')
    record={}
    entry=site+', see details'
    with owned_tab(record,'chrome://password-manager/passwords',profile) as js:
        details_url=None
        def bound():
            from skycom.native_chrome_profile import selected
            from skycom.native_chrome import snapshot
            if selected(js.pid)!=profile:raise RuntimeError('Password Manager profile changed')
            windows=snapshot(js.pid)['windows']
            if not windows or windows[0]['id']!=js.window_id:raise RuntimeError('Password Manager window changed')
            w=windows[0];tab=w['tabs'][w['active_tab_index']-1]
            if str(tab['id'])!=str(js.tab_id) or not tab['url'].startswith('chrome://password-manager/'):
                raise RuntimeError('Password Manager tab changed')
            if details_url is not None and tab['url']!=details_url:raise RuntimeError('Credential details route changed')
            return tab
        original_decider=decider
        class BoundDecider:
            def select(self,*args,**kwargs):
                bound();choice=original_decider.select(*args,**kwargs);bound();return choice
        decider=BoundDecider()
        bound()
        pid=js.pid;end=time.monotonic()+10
        while time.monotonic()<end:
            rows,_,_=observe(pid)
            if any(r['label']=='Search passwords' for r in rows):break
            time.sleep(.1)
        select_native(pid,decider,'Search passwords','Search saved passwords for the supplied website',site,allowed={'Search passwords','Add','Help'},dispatch='keyboard')
        end=time.monotonic()+5
        while time.monotonic()<end:
            rows,_,_=observe(pid)
            if [r['label'] for r in rows if 'see details' in r['label']]==[entry]:break
            time.sleep(.1)
        if [r['label'] for r in rows if 'see details' in r['label']]!=[entry]:
            record.update(status='saved_entry_not_found');return record
        select_native(pid,decider,entry,'Open the requested saved credential details',allowed={'Search passwords',entry,'Add','Help'},dispatch='geometry')
        record['saved_entry_found']=True
        end=time.monotonic()+.5
        while time.monotonic()<end:
            if 'Copy password' in observe(pid)[2]:
                if lookup:
                    details_url=bound()['url']
                    record['credential_details_open']=True
                    record['unlock_exercised']=False
                    password_lookup_proof(pid,record,decider,guard=bound)
                    return record
                record.update(status='already_unlocked',verified=False,credential_details_open=True,
                              unlock_exercised=False,password_value_read=False)
                return record
            time.sleep(.05)
        if not unlock(record,decider):return record
        # Inspect only origin/route and field labels, never password values.
        end=time.monotonic()+5
        while time.monotonic()<end:
            rows,_,labels=observe(pid)
            if any('Copy password' in s for s in labels):
                details_url=bound()['url']
                record.update(verified=True,credential_details_open=True,unlock_exercised=True,password_value_read=False)
                if lookup:password_lookup_proof(pid,record,decider,guard=bound)
                return record
            time.sleep(.1)
        record.update(status='unlock_not_verified')


    return record

def password_lookup_proof(pid,record,decider,*,guard=lambda:None):
    from skycom.lanes.dlaya import attr
    guard()
    record.update(verified=False,password_lookup_verified=False)
    select_native(pid,decider,'Show password','Reveal the owner-authorized saved credential',
                  allowed={'Show password'},dispatch='geometry')
    try:
        end=time.monotonic()+5
        while time.monotonic()<end:
            rows,handles,labels=observe(pid)
            fields=[r for r in rows if r['label']=='Password' and r['subrole']!='AXSecureTextField']
            if 'Hide password' in labels and len(fields)==1:
                guard()
                value=str(attr(handles[fields[0]['node']],'AXValue') or '')
                if value and set(value)!={'•'}:
                    record.update(password_lookup_verified=True,password_value_read=True,
                                  credential_nonempty=True)
                    value=None
                    break
            time.sleep(.05)
    finally:
        guard()
        if 'Hide password' in observe(pid)[2]:
            select_native(pid,decider,'Hide password','Hide the saved credential',
                          allowed={'Hide password'},dispatch='geometry')
    end=time.monotonic()+3
    while time.monotonic()<end:
        if 'Show password' in observe(pid)[2]:
            record['password_hidden_afterwards']=True
            record['verified']=record['password_lookup_verified']
            return
        time.sleep(.05)
    record['status']='password_hide_not_verified'
