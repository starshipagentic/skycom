"""Value-free native observations and exact observed-control execution."""
import re
import time
import subprocess
from skycom.native_app import frontmost_application


def process_script(pid,body):
    script='tell application "System Events" to tell (first process whose unix id is '+str(pid)+')\n'+body+'\nend tell'
    return subprocess.run(['osascript','-e',script],capture_output=True,text=True,check=True,timeout=15).stdout.strip()


def redact_code_label(label):
    return re.sub(r'(?<!\d)(?:\d{3}\s+\d{3}|\d{6,8})(?!\d)','[code]',label)


def click_geometry(pid,element):
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    from skycom.lanes.axmouse import click
    from AppKit import NSWorkspace
    if int(frontmost_application().processIdentifier())!=pid:
        raise RuntimeError('Observed click target lost foreground ownership')
    ok,p=AS.AXValueGetValue(attr(element,'AXPosition'),AS.kAXValueCGPointType,None)
    valid,s=AS.AXValueGetValue(attr(element,'AXSize'),AS.kAXValueCGSizeType,None)
    if not ok or not valid or s.width<=0 or s.height<=0:raise RuntimeError('Observed control has no clickable geometry')
    click(p.x+s.width/2,p.y+s.height/2)


def observe(pid):
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    queue=list(attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or [])
    rows=[];handles={};labels=[];seen=0
    while queue and seen<5000:
        e=queue.pop(0);seen+=1
        role=attr(e,'AXRole') or '';subrole=attr(e,'AXSubrole') or ''
        label=str(attr(e,'AXTitle') or attr(e,'AXDescription') or '')
        label=redact_code_label(label)
        if label:labels.append(label[:200])
        if role in ('AXTextField','AXSearchField','AXButton','AXCheckBox'):
            node=str(len(rows));kind='fill' if role in ('AXTextField','AXSearchField') else 'click'
            rows.append(dict(node=node,role=role,subrole=subrole,kind=kind,label=label or subrole or role));handles[node]=e
        queue.extend(attr(e,'AXChildren') or [])
    return rows,handles,labels


def select_native(pid,decider,label,goal,value=None,allowed=None,dispatch=None):
    from skycom.lanes.dlaya import act
    rows,handles,_=observe(pid)
    rows=[r for r in rows if allowed is None or r['label'] in allowed]
    targets=[r for r in rows if r['label']==label]
    if len(targets)!=1:raise RuntimeError('Native control not unique: '+label)
    target=targets[0];expected=('TYPE_TEXT:' if value is not None else 'CLICK:')+target['node']
    choice=decider.select(rows,goal,direct=expected)
    if choice!=expected:raise RuntimeError('Model selected a different native control')
    fresh,fresh_handles,_=observe(pid)
    rebound=[r for r in fresh if r['label']==label and r['role']==target['role']]
    if len(rebound)!=1:raise RuntimeError('Native target changed before dispatch')
    if dispatch=='keyboard':
        import ApplicationServices as AS
        import json
        from skycom.lanes.dlaya import attr
        from AppKit import NSWorkspace
        field=fresh_handles[rebound[0]['node']]
        if AS.AXUIElementSetAttributeValue(field,'AXFocused',True)!=0 or not attr(field,'AXFocused'):
            raise RuntimeError('Search field focus did not verify')
        if int(frontmost_application().processIdentifier())!=pid:
            raise RuntimeError('Search field lost foreground ownership')
        process_script(pid,'keystroke "a" using command down\nkeystroke '+json.dumps(value))
        return
    if dispatch=='geometry':
        import ApplicationServices as AS
        from skycom.lanes.dlaya import attr
        last=None;stable_since=None;end=time.monotonic()+5
        while time.monotonic()<end:
            current,current_handles,_=observe(pid)
            targets=[r for r in current if r['label']==label and r['role']==target['role']]
            if len(targets)!=1:raise RuntimeError('Native target changed while settling')
            element=current_handles[targets[0]['node']]
            _,p=AS.AXValueGetValue(attr(element,'AXPosition'),AS.kAXValueCGPointType,None)
            _,s=AS.AXValueGetValue(attr(element,'AXSize'),AS.kAXValueCGSizeType,None)
            geometry=(p.x,p.y,s.width,s.height)
            if geometry!=last:last=geometry;stable_since=time.monotonic()
            elif time.monotonic()-stable_since>=.4:
                click_geometry(pid,element);return
            time.sleep(.1)
        raise RuntimeError('Native target geometry did not settle')
    if dispatch is not None:dispatch(label);return
    if not act(fresh_handles[rebound[0]['node']],value):raise RuntimeError('Native control action failed')
