"""Read the visible Chrome console for an exact caller-bound tab."""
import json
import os
from pathlib import Path
import time
from skycom import native_chrome as chrome
from skycom.native_app import ui_pid,activate_pid,menu_items,frontmost_application
from skycom.native_chrome_profile import selected
from skycom.native_ui import process_script
from skycom.lanes.dlaya import attr


def descendants(root,limit=10000):
    queue=[root];seen=0
    while queue:
        if seen>=limit:raise RuntimeError('Accessibility tree exceeded bounded read limit')
        element=queue.pop(0);seen+=1;yield element
        queue.extend(attr(element,'AXChildren') or [])


def devtools(pid):
    import ApplicationServices as AS
    return [e for e in descendants(AS.AXUIElementCreateApplication(pid))
            if attr(e,'AXRole')=='AXWebArea' and (attr(e,'AXTitle') or attr(e,'AXDescription'))=='DevTools']


def console_lines(pid):
    areas=devtools(pid)
    if len(areas)!=1:raise RuntimeError('A unique DevTools pane is required')
    panels=[e for e in descendants(areas[0]) if (attr(e,'AXTitle') or attr(e,'AXDescription'))=='Console panel']
    if len(panels)!=1:raise RuntimeError('A unique Console panel is required')
    # Static displayed output only: exclude editable console commands/inputs.
    lines=[]
    for e in descendants(panels[0]):
        if attr(e,'AXRole')=='AXStaticText':
            value=attr(e,'AXValue') or attr(e,'AXTitle')
            if isinstance(value,str) and value.strip():lines.append(value)
    return lines


def capture(profile,tab_id,output_path,decider):
    if not isinstance(tab_id,int) or isinstance(tab_id,bool) or tab_id<=0:raise ValueError('Positive stable Chrome tab ID required')
    pid=ui_pid('Google Chrome')
    if selected(pid)!=profile:raise ValueError('Requested Chrome profile is not selected')
    before=chrome.snapshot(pid)
    matches=[(w,t) for w in before['windows'] for t in w['tabs'] if str(t['id'])==str(tab_id)]
    if len(matches)!=1:raise ValueError('Requested Chrome tab missing or ambiguous')
    window,tab=matches[0];wid=window['id'];url=tab['url']
    if devtools(pid):raise ValueError('Existing DevTools must be left untouched')
    path=Path(output_path).expanduser();path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    record={};opened=False
    def bound():
        front=frontmost_application()
        if front is None or front.processIdentifier()!=pid:raise RuntimeError('Chrome lost foreground focus')
        if selected(pid)!=profile:raise RuntimeError('Chrome profile changed during console capture')
        snap=chrome.snapshot(pid)
        if not snap['windows'] or snap['windows'][0]['id']!=wid:raise RuntimeError('Console target window changed')
        w=snap['windows'][0];active=w['tabs'][w['active_tab_index']-1]
        if str(active['id'])!=str(tab_id) or active['url']!=url:raise RuntimeError('Console target tab or URL changed')
    try:
        activate_pid(pid);chrome.front_window(pid,wid)
        index=next(i for i,t in enumerate(window['tabs'],1) if str(t['id'])==str(tab_id))
        chrome.event(pid,'core','setd',{'----':chrome.prop('acTI',chrome.by_id('cwin',wid)), 'data':chrome.D.descriptorWithInt32_(index)})
        bound();record['tab_bound']=True
        labels=[name for name,_,_ in menu_items(pid,['View','Developer']) if name]
        actions=[{'node':str(i),'kind':'click','role':'menuitem','label':name} for i,name in enumerate(labels)]
        targets=[a for a in actions if a['label']=='JavaScript Console']
        if len(targets)!=1:raise RuntimeError('JavaScript Console command missing or ambiguous')
        expected='CLICK:'+targets[0]['node']
        if decider.select(actions,'Open the JavaScript Console',
                          criteria='Select the observed menu item named exactly JavaScript Console. The general Developer Tools item is a different command.',
                          direct=expected)!=expected:
            from skycom.bench_errors import WrongSelection
            raise WrongSelection('Console command not selected')
        bound()
        process_script(pid,'keystroke "j" using {command down, option down}');opened=True
        deadline=time.monotonic()+8
        while not devtools(pid):
            if time.monotonic()>=deadline:raise RuntimeError('DevTools did not appear')
            time.sleep(.1)
        bound();record['console_opened']=True
        lines=console_lines(pid)
        with os.fdopen(fd,'w') as stream:
            fd=None;json.dump({'lines':lines},stream);stream.flush();os.fsync(stream.fileno())
        record['output_saved']=json.loads(path.read_text())=={'lines':lines}
        record['line_count']=len(lines)
    finally:
        if fd is not None:os.close(fd)
        if opened:
            # Never toggle another profile/tab's console after focus drift.
            bound();process_script(pid,'keystroke "j" using {command down, option down}')
            deadline=time.monotonic()+5
            while devtools(pid):
                if time.monotonic()>=deadline:raise RuntimeError('DevTools did not close')
                time.sleep(.1)
            record['console_closed']=True
        bound();record['tab_preserved']=True
    return record
