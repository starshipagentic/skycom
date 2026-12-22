"""Saved Hugging Face login proof; native autofill, no password value read."""
import json
import time
from skycom.browser_journey import owned_tab,wait_for,step
from skycom.bench_errors import WrongSelection
from skycom.native_ui import observe,click_geometry
from skycom.native_authentication import unlock

def saved_suggestion(pid,email):
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    queue=[(w,False) for w in (attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or [])];matches={};seen=0
    while queue and seen<5000:
        e,in_popup=queue.pop(0);seen+=1;role=attr(e,'AXRole')
        if role=='AXWebArea':continue
        in_popup=in_popup or (role=='AXList' and attr(e,'AXTitle')=='Autofill')
        if in_popup and role=='AXStaticText' and attr(e,'AXValue')=='Password for '+email:
            # Chrome exposes duplicate wrappers for one visible suggestion.
            _,point=AS.AXValueGetValue(attr(e,'AXPosition'),AS.kAXValueCGPointType,None)
            _,size=AS.AXValueGetValue(attr(e,'AXSize'),AS.kAXValueCGSizeType,None)
            matches[(point.x,point.y,size.width,size.height)]=e
        queue.extend((ch,in_popup) for ch in (attr(e,'AXChildren') or []))
    if len(matches)!=1:raise RuntimeError('Saved credential suggestion count for bound account: '+str(len(matches)))
    return next(iter(matches.values()))

def settled_suggestion(pid,email):
    """Native popup AX nodes can precede their final on-screen position."""
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    end=time.monotonic()+5;last=None;stable_since=None
    while time.monotonic()<end:
        try:
            element=saved_suggestion(pid,email)
            _,p=AS.AXValueGetValue(attr(element,'AXPosition'),AS.kAXValueCGPointType,None)
            _,s=AS.AXValueGetValue(attr(element,'AXSize'),AS.kAXValueCGSizeType,None)
            geometry=(p.x,p.y,s.width,s.height)
            if geometry!=last:last=geometry;stable_since=time.monotonic()
            elif time.monotonic()-stable_since>=.4:return element
        except RuntimeError:last=None;stable_since=None
        time.sleep(.1)
    raise RuntimeError('Saved credential popup did not settle')

def check(profile,account,decider,keep_session=False,existing_only=False):
    if existing_only and not keep_session:raise ValueError("Existing-only mode requires regular session handoff")
    email=account;record={}
    with owned_tab(record,'https://huggingface.co/login',profile,incognito=not keep_session,keep_verified=keep_session) as js:
        if keep_session and wait_for(js,'document.readyState==="complete" && location.origin==="https://huggingface.co"',10):
            js('window.__skycomIdentity=null;fetch("/api/whoami-v2").then(r=>r.json()).then(d=>{window.__skycomIdentity={matches:d.email==='+json.dumps(email)+'}}).catch(()=>{window.__skycomIdentity={matches:false}});true')
            if wait_for(js,'window.__skycomIdentity?.matches===true',3):
                record.update(verified=True,website_account_verified=True,existing_session_reused=True,password_value_read=False)
                return record
        if existing_only:
            record.update(verified=False,status='existing_session_unavailable');return record
        if not wait_for(js,'document.readyState==="complete" && document.fonts.status==="loaded" && location.origin==="https://huggingface.co" && location.pathname==="/login" && document.querySelector("input[name=username]")'):
            record.update(status='login_page_unavailable');return record
        def bound():
            from skycom.native_chrome import snapshot
            windows=snapshot(js.pid)['windows']
            if not windows or windows[0]['id']!=js.window_id:raise RuntimeError('Login window changed')
            window=windows[0];tab=window['tabs'][window['active_tab_index']-1]
            if str(tab['id'])!=str(js.tab_id):raise RuntimeError('Login tab changed')
            if not js('location.origin==="https://huggingface.co" && location.pathname==="/login"'):raise RuntimeError('Login origin or route changed')
        original=decider
        class BoundDecider:
            def select(self,*args,**kwargs):
                bound();choice=original.select(*args,**kwargs);bound();return choice
        decider=BoundDecider()
        rows,handles,_=observe(js.pid)
        fields=[r for r in rows if r['label']=='Username or Email address']
        if len(fields)!=1:raise RuntimeError('Username field missing or ambiguous')
        field=fields[0]
        action=dict(field,kind='click')
        choice=decider.select([action], 'Click the username field to open saved credential suggestions',direct='CLICK:'+field['node'])
        if choice!='CLICK:'+field['node']:raise WrongSelection('Model did not focus login field')
        fresh,fresh_handles,_=observe(js.pid)
        matches=[r for r in fresh if r['label']=='Username or Email address']
        if len(matches)!=1:raise RuntimeError('Username target changed')
        rebound=matches[0]
        bound()
        click_geometry(js.pid,fresh_handles[rebound['node']])
        end=time.monotonic()+5
        while True:
            try:suggestion=saved_suggestion(js.pid,email);break
            except RuntimeError:
                if time.monotonic()>end:raise
                time.sleep(.1)
        choice=decider.select([{'node':'saved','kind':'click','role':'option','label':'Saved password for the requested account'}],
            'Select the saved credential for this login',direct='CLICK:saved')
        if choice!='CLICK:saved':raise WrongSelection('Model did not select saved credential')
        suggestion=settled_suggestion(js.pid,email)
        bound();click_geometry(js.pid,suggestion)
        filled='location.origin==="https://huggingface.co" && location.pathname==="/login" && document.querySelector("input[name=username]")?.value==='+json.dumps(email)+' && Boolean(document.querySelector("input[type=password]")?.value)'
        if not wait_for(js,filled,2):
            if not unlock(record,decider):return record
        record['autofill_verified']=wait_for(js,filled,5)
        if not record['autofill_verified']:record.update(status='autofill_not_verified');return record
        step(js,decider,'Submit Login using the already filled saved credentials','Login',precondition=filled)
        record['login_submitted_once']=True
        if not wait_for(js,'location.origin==="https://huggingface.co" && location.pathname!=="/login"',20):
            record.update(status='login_completion_not_verified');return record
        js('if(location.origin!=="https://huggingface.co")throw Error("Login origin changed");window.__skycomIdentity=null;fetch("/api/whoami-v2").then(r=>r.json()).then(d=>{window.__skycomIdentity={matches:d.email==='+json.dumps(email)+'}}).catch(()=>{window.__skycomIdentity={matches:false}});true')
        record['website_account_verified']=wait_for(js,'window.__skycomIdentity?.matches===true',8)
        record.update(verified=record['website_account_verified'],password_value_read=False)



    return record
