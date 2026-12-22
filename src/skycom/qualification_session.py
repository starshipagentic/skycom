"""Existing-session admission: independent identity proof and owned-tab cleanup."""
import json,time
from skycom import native_chrome as chrome
from skycom.browser_journey import tab_identity,wait_for_restoration
from skycom.desktop_lease import acquire


def owned_target(before,after,receipt):
    """Refuse cleanup unless the receipt names the sole newly created tab."""
    wid=receipt.get('retained_window_id');tid=receipt.get('retained_tab_id')
    prior=tab_identity(before);current=tab_identity(after)
    if receipt.get('verified') is not True or wid not in prior or tid in [t for tabs in prior.values() for t in tabs]:
        raise ValueError('Receipt does not identify a new verified tab')
    if sum(t==tid for tabs in current.values() for t in tabs)!=1 or tid not in current.get(wid,[]):
        raise ValueError('Retained tab is absent or ambiguous')
    if {w:[t for t in tabs if t!=tid] for w,tabs in current.items()}!=prior:
        raise ValueError('Unrelated browser structure changed')
    return wid,tid


def trial(parameters,execute):
    from skycom.native_app import ui_pid,frontmost_application,activate_pid
    from skycom.native_chrome_profile import selected,select
    if parameters.get('existing_only') is not True:raise ValueError('Admission covers existing sessions only')
    result={'verified':False,'independent_readback':False,'fixture_restored':False}
    with acquire():
        front=frontmost_application();original_pid=int(front.processIdentifier())
        pid=ui_pid('Google Chrome');initial_profile=selected(pid);before=chrome.snapshot(pid);target=None
        try:
            receipt=execute();result.update({k:receipt[k] for k in ('verified','checks','seconds')})
            after=chrome.snapshot(pid);target=owned_target(before,after,receipt);wid,tid=target
            window=next(w for w in after['windows'] if w['id']==wid)
            active=after['windows'][0]['id']==wid and window['tabs'][window['active_tab_index']-1]['id']==tid
            account=json.dumps(parameters['account'])
            chrome.execute(pid,wid,tid,'if(location.origin!=="https://huggingface.co")throw Error("Wrong origin");window.__skycomQualification=null;fetch("/api/whoami-v2").then(r=>r.json()).then(d=>{window.__skycomQualification=d.email==='+account+'}).catch(()=>{window.__skycomQualification=false});true')
            matched=False
            for _ in range(60):
                matched=chrome.execute(pid,wid,tid,'window.__skycomQualification===true') is True
                if matched:break
                time.sleep(.1)
            result['independent_readback']=matched and active and selected(pid)==parameters['profile'] and receipt.get('existing_session_reused') is True
            result['verified']=result['verified'] and result['independent_readback']
        finally:
            if target:
                # Revalidate ownership immediately before closing only our new tab.
                wid,tid=owned_target(before,chrome.snapshot(pid),receipt)
                chrome.close_tab(pid,wid,tid)
            if tab_identity(chrome.snapshot(pid))==tab_identity(before):
                for w in before['windows']:
                    chrome.event(pid,'core','setd',{'----':chrome.prop('acTI',chrome.by_id('cwin',w['id'])),'data':chrome.D.descriptorWithInt32_(w['active_tab_index'])})
                select(initial_profile,pid=pid)
                activate_pid(original_pid)
                restored=chrome.snapshot(pid);foreground=frontmost_application()
                result['fixture_restored']=(tab_identity(restored)==tab_identity(before) and selected(pid)==initial_profile
                    and {w['id']:w['active_tab_index'] for w in restored['windows']}=={w['id']:w['active_tab_index'] for w in before['windows']}
                    and foreground is not None and int(foreground.processIdentifier())==original_pid)
            result['verified']=result['verified'] and result['fixture_restored']
    return result
