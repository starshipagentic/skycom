"""Identify the native application without selecting a headless namesake."""
import subprocess
import time


def frontmost_application():
    """Refresh Cocoa notifications before reading NSWorkspace's cached property."""
    from AppKit import NSWorkspace
    from Foundation import NSRunLoop, NSDate
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(.01))
    return NSWorkspace.sharedWorkspace().frontmostApplication()


def activate_pid(pid):
    import ApplicationServices as AS
    root=AS.AXUIElementCreateApplication(pid)
    err=AS.AXUIElementSetAttributeValue(root,'AXFrontmost',True)
    if err:raise ValueError('cannot activate exact native process: AX error '+str(err))
    deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        err,front=AS.AXUIElementCopyAttributeValue(root,'AXFrontmost',None)
        if not err and front:return
        time.sleep(.025)
    raise ValueError('exact native process did not become frontmost')


def menu_items(pid, path):
    """Observe a named menu hierarchy in one exact process; no menu activation."""
    import ApplicationServices as AS
    def attr(el,name):
        err,value=AS.AXUIElementCopyAttributeValue(el,name,None)
        return value if not err else None
    root=attr(AS.AXUIElementCreateApplication(pid),'AXMenuBar')
    for name in path:
        nodes=attr(root,'AXChildren') or []
        matches=[n for n in nodes if attr(n,'AXTitle')==name]
        if len(matches)!=1:raise ValueError('no unique menu '+name)
        children=attr(matches[0],'AXChildren') or []
        menus=[n for n in children if attr(n,'AXRole')=='AXMenu']
        if len(menus)!=1:raise ValueError('no unique submenu '+name)
        root=menus[0]
    return [(str(attr(n,'AXTitle') or ''),bool(attr(n,'AXMenuItemMarkChar')),n)
            for n in attr(root,'AXChildren') or [] if attr(n,'AXRole')=='AXMenuItem']


def interactive_candidates(apps, command):
    """Separate process identity from focus. Minimized windows are still valid."""
    result=set()
    for pid in apps:
        text=command(pid).strip()
        if text and '--headless' not in text and 'Google Chrome Helper' not in text and '--type=' not in text:
            result.add(pid)
    return result


def ui_pid(name):
    from AppKit import NSWorkspace
    import Quartz
    if name=='Google Chrome':
        # Launch Services can label a headless Alerts helper as Google Chrome.
        # The real browser must be the main executable, not merely that label.
        rows=subprocess.check_output(['ps','-axo','pid,args'],text=True).splitlines()
        candidates={int(parts[0]) for line in rows if len(parts:=line.strip().split(None,1))==2
                    and parts[1].startswith('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')}
    else:
        candidates = {int(a.processIdentifier()) for a in NSWorkspace.sharedWorkspace().runningApplications()
                      if a.localizedName() == name}
    candidates = interactive_candidates(candidates, lambda pid: subprocess.run(
        ['ps', '-p', str(pid), '-o', 'args='], capture_output=True, text=True,
        check=False, timeout=5).stdout)
    windowed = {int(w['kCGWindowOwnerPID']) for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)
                if w.get('kCGWindowLayer') == 0 and w.get('kCGWindowOwnerPID') in candidates}
    if len(windowed) == 1:
        return windowed.pop()
    if not windowed and len(candidates) == 1:
        return candidates.pop()
    raise ValueError('No unique windowed app; explicit PID required')
