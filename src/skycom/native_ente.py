"""Observed Ente desktop navigation; fail before typing if expected form is absent."""
import time
from skycom.native_app import frontmost_application
import ApplicationServices as AS
from skycom.lanes.dlaya import attr
from skycom.native_ui import observe,click_geometry
from skycom.lanes.axmouse import move


def buttons(pid):
    rows,handles,_=observe(pid);items=[]
    for row in rows:
        if row['label']!='AXButton':continue
        e=handles[row['node']]
        valid,p=AS.AXValueGetValue(attr(e,'AXPosition'),AS.kAXValueCGPointType,None)
        sized,s=AS.AXValueGetValue(attr(e,'AXSize'),AS.kAXValueCGSizeType,None)
        if valid and sized and s.width>0 and s.height>0:
            items.append((p.x,p.y,s.width,s.height,e))
    return sorted(items,key=lambda item:item[1])


def form_ready(pid):
    rows,_,labels=observe(pid)
    return (sum(r['role']=='AXTextField' for r in rows)==4 and
            all(any(word in label for label in labels) for word in ('Issuer','Secret','Account','Notes')))


def open_manual_entry(pid):
    if form_ready(pid):return {'already_open':True}
    before=buttons(pid)
    if not before:
        # A Flutter/native context menu can hide the content AX tree. Dismiss
        # only in the exact foreground Ente process; never click through it.
        from AppKit import NSWorkspace
        from skycom.bench_cases import process_script
        if frontmost_application().processIdentifier()!=pid:
            raise RuntimeError('Ente lost foreground before menu recovery')
        process_script(pid,'key code 53')
        deadline=time.monotonic()+3
        while not before:
            if form_ready(pid):return {'already_open':True,'transient_dismissed':True}
            before=buttons(pid)
            if time.monotonic()>deadline:raise RuntimeError('Ente home buttons unavailable after menu recovery')
            time.sleep(.1)
    x,y,w,h,e=before[-1]
    cluster=[item for item in before if abs(item[0]-x)<15 and 0<=y-item[1]<=150]
    expanded=(len(cluster)==3 and 35<cluster[0][2]<55 and 35<cluster[1][2]<55)
    tooltip_verified=False
    if expanded:
        manual=cluster[-2][4]
    else:
        move(x-30,y-30);time.sleep(.15);move(x+w/2,y+h/2)
        deadline=time.monotonic()+2
        while 'Add code' not in observe(pid)[2]:
            if time.monotonic()>deadline:raise RuntimeError('Add code tooltip did not verify')
            time.sleep(.1)
        tooltip_verified=True
        click_geometry(pid,e)
        deadline=time.monotonic()+3
        prior={item[:4] for item in before}
        last=None;stable_since=None
        while True:
            new=[item for item in buttons(pid) if item[:4] not in prior]
            geometry=[item[:4] for item in new]
            if len(new)==2:
                if geometry!=last:last=geometry;stable_since=time.monotonic()
                elif time.monotonic()-stable_since>=.3:break
            else:last=None;stable_since=None
            if time.monotonic()>deadline:raise RuntimeError('Expected two Ente add-code menu actions')
            time.sleep(.1)
        manual=max(new,key=lambda item:item[1])[4]
    # Ente 4.4.25: lower expanded action is manual entry. Never type until
    # the resulting named form has independently verified this geometry choice.
    click_geometry(pid,manual)
    deadline=time.monotonic()+3
    while not form_ready(pid):
        if time.monotonic()>deadline:raise RuntimeError('Manual entry form did not verify')
        time.sleep(.1)
    return {'already_open':False,'expanded_menu_at_start':expanded,'add_tooltip_verified':tooltip_verified,'entry_form_verified':True}


def static_action(pid,label):
    q=list(attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or []);found=[]
    while q:
        e=q.pop(0)
        if attr(e,'AXRole')=='AXStaticText' and attr(e,'AXValue')==label:found.append(e)
        q.extend(attr(e,'AXChildren') or [])
    if len(found)!=1:raise RuntimeError('Expected one native static action: '+label)
    return found[0]


def settled_static(pid,label):
    deadline=time.monotonic()+3;last=None;stable_since=None
    while time.monotonic()<deadline:
        try:
            e=static_action(pid,label)
            valid,p=AS.AXValueGetValue(attr(e,'AXPosition'),AS.kAXValueCGPointType,None)
            sized,s=AS.AXValueGetValue(attr(e,'AXSize'),AS.kAXValueCGSizeType,None)
            if not valid or not sized:raise RuntimeError('No action geometry')
            geometry=(p.x,p.y,s.width,s.height)
            if geometry!=last:last=geometry;stable_since=time.monotonic()
            elif time.monotonic()-stable_since>=.35:return e
        except RuntimeError:last=None;stable_since=None
        time.sleep(.1)
    raise RuntimeError('Static action did not settle: '+label)


def _private_labels(pid):
    """Local identity verification only; never pass these labels to a model/log."""
    queue=list(attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or [])
    labels=[];seen=0
    while queue and seen<5000:
        e=queue.pop(0);seen+=1
        label=str(attr(e,'AXTitle') or attr(e,'AXDescription') or '')
        if label:labels.append(label)
        queue.extend(attr(e,'AXChildren') or [])
    if queue:raise RuntimeError('Native identity observation exceeded bound')
    return labels


def _trash_confirmation(pid,issuer,account):
    expected='Are you sure you want to trash code for '+issuer+' ('+account+')?'
    return sum('Trash code?' in label and expected in label for label in _private_labels(pid))==1


def trash_disposable(pid,issuer,account,authenticate):
    """Move only a specifically bound synthetic enrollment entry to Ente Trash.

    Authentication and exact confirmation are required. Trash is reversible;
    this does not claim permanent deletion of the app's underlying seed.
    """
    import re
    from AppKit import NSWorkspace
    from skycom.native_app import activate_pid
    from skycom.bench_totp import bound_code
    from skycom.lanes.axmouse import click
    from skycom.lanes.dlaya import act
    if issuer!='Skycom Enrollment' or not re.fullmatch(r'skycom-[a-f0-9]{8}',account):
        raise ValueError('Cleanup is restricted to bound disposable enrollment accounts')
    activate_pid(pid)
    resumed_confirmation=_trash_confirmation(pid,issuer,account)
    if not resumed_confirmation:
        element,_=bound_code(pid,issuer,account)
        valid,p=AS.AXValueGetValue(attr(element,'AXPosition'),AS.kAXValueCGPointType,None)
        sized,s=AS.AXValueGetValue(attr(element,'AXSize'),AS.kAXValueCGSizeType,None)
        if not valid or not sized or s.width<=0 or s.height<=0:raise RuntimeError('Bound entry geometry unavailable')
        if frontmost_application().processIdentifier()!=pid:
            raise RuntimeError('Ente lost foreground before cleanup')
        click(p.x+s.width/2,p.y+s.height/2,right=True)
        deadline=time.monotonic()+3
        while True:
            try:action=settled_static(pid,'Trash');break
            except RuntimeError:
                if time.monotonic()>deadline:raise
                time.sleep(.1)
        if not act(action):raise RuntimeError('Trash action failed')
    deadline=time.monotonic()+10;authenticated=False
    while True:
        front=frontmost_application()
        if front.bundleIdentifier()=='com.apple.LocalAuthentication.UIAgent':
            authenticate(pid);authenticated=True
        if _trash_confirmation(pid,issuer,account):break
        if time.monotonic()>deadline:raise RuntimeError('Exact account trash confirmation did not appear')
        time.sleep(.1)
    if frontmost_application().processIdentifier()!=pid:
        raise RuntimeError('Ente lost foreground before confirmation')
    if not act(settled_static(pid,'Trash')):raise RuntimeError('Trash confirmation failed')
    deadline=time.monotonic()+4
    while True:
        rows,_,labels=observe(pid)
        # Require a returned account-list surface, not merely an empty AX tree.
        if any(r['label']=='Edit order' for r in rows) and not any(account in label for label in _private_labels(pid)):
            return {'trashed':True,'permanent_delete':False,'authentication_exercised':authenticated,'resumed_confirmation':resumed_confirmation}
        if time.monotonic()>deadline:raise RuntimeError('Active entry removal did not verify')
        time.sleep(.1)
