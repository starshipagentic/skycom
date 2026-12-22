"""Exact observed Chrome profile selection; no website-account inference."""
import time
from skycom.native_app import activate_pid, menu_items, ui_pid


def labels(pid):
    return [label for label,_,_ in menu_items(pid,['Profiles']) if label]


def selected(pid):
    values=[label for label,marked,_ in menu_items(pid,['Profiles']) if marked]
    return values[0] if len(values)==1 else ''


def select(label, *, pid=None):
    if not isinstance(label,str) or not label.strip() or len(label)>200:
        raise ValueError('Exact nonempty Chrome profile label required')
    if label in ('Edit…','Add Profile…','Manage Profiles','Guest'):
        raise ValueError('Profile management is not profile selection')
    from skycom.lanes.dlaya import act
    import Quartz
    pid=ui_pid('Google Chrome') if pid is None else pid
    from skycom.native_chrome import identities, identities_preserved
    before=identities(pid)
    activate_pid(pid)
    initial=selected(pid)
    matches=[el for name,_,el in menu_items(pid,['Profiles']) if name==label]
    if len(matches)!=1:raise ValueError('Profile label missing or ambiguous')
    if initial!=label and not act(matches[0]):raise RuntimeError('Profile menu click failed')
    deadline=time.monotonic()+8
    while True:
        actual=selected(pid)
        visible=any(w.get('kCGWindowOwnerPID')==pid and w.get('kCGWindowLayer')==0
                    for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly,0))
        if actual==label and visible:break
        if time.monotonic()>=deadline:raise RuntimeError('Profile selection did not verify')
        time.sleep(.1)
    preserved=identities_preserved(before,identities(pid))
    return {'profile_verified':actual==label,'visible_window_verified':visible,
            'existing_tabs_windows_preserved':preserved,'changed':initial!=actual}
