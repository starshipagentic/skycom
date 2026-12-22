"""Optional fixed browser scope: model commands cannot escape to a shell."""
import shlex


def bind_profile(tab_id, profile, window_id=None):
    """Observe the selected native profile for the assigned tab's window.

    Chrome windows retain their profile. Pin the window too, so moving a tab
    cannot silently discard the observed profile binding. No profile is selected
    or created here; only the assigned tab is brought to the foreground.
    """
    import subprocess
    from skycom.lanes.realbrowse import jxa as raw_jxa
    def jxa(*args):
        try:return raw_jxa(*args)
        except RuntimeError as exc:raise ValueError('Chrome profile could not be verified: '+str(exc)) from exc
    if not isinstance(profile,str) or not profile.strip() or len(profile)>200:
        raise ValueError('Chrome profile must be an exact nonempty Profiles menu label')
    window=jxa('for(var w of app.windows()){var ts=w.tabs();var i=ts.findIndex(t=>String(t.id())===argv[0]);'
               'if(i>=0){if(argv[1] && String(w.id())!==argv[1]) throw Error("assigned tab changed window");'
               'w.activeTabIndex=i+1;w.index=1;app.activate();return String(w.id());}}'
               'throw Error("assigned tab is closed");',str(tab_id),str(window_id or ''))
    script='''on run argv
tell application "System Events" to tell process "Google Chrome"
set matches to every menu item of menu 1 of menu bar item "Profiles" of menu bar 1 whose name is item 1 of argv
if (count of matches) is not 1 then error "Chrome profile label missing or ambiguous"
set profileItem to item 1 of matches
set profileMark to value of attribute "AXMenuItemMarkChar" of profileItem
if profileMark is missing value or profileMark is "" then error "Assigned tab is not in the requested Chrome profile"
return "selected"
end tell
end run'''
    result=subprocess.run(['osascript','-',profile],input=script,text=True,capture_output=True,timeout=30)
    if result.returncode or result.stdout.strip()!='selected':
        raise ValueError('Chrome profile could not be verified: '+result.stderr.strip()[:300])
    active=jxa('var w=app.windows[0];return String(w.id())+"|"+String(w.activeTab.id());')
    if active!=window+'|'+str(tab_id):raise ValueError('Chrome focus changed during profile verification')
    return {'chrome_profile':profile,'chrome_window':window}


def validate(command, tab_id):
    from skycom.cli import plain_command
    if not plain_command(command):
        raise ValueError('Scoped Chrome tasks accept one plain realbrowse command, no shell syntax.')
    args = shlex.split(command)
    if args[:2] == ['skycom', 'tool']:
        args = args[2:]
    prefix = ['realbrowse', '--tab-id', str(tab_id)]
    if args[:3] != prefix:
        raise ValueError('Use only realbrowse --tab-id %s VERB with the assigned tab.' % tab_id)
    rest = args[3:]
    counts = {'native-click': 2, 'read': 1, 'find': 2, 'click': 2, 'fill': 3, 'navigate': 2, 'save-token': 2}
    if not rest or counts.get(rest[0]) != len(rest):
        raise ValueError('Allowed: read | find TEXT | click REF | fill REF TEXT | navigate URL | save-token REF')
    if rest[0] in ('click', 'native-click', 'fill', 'save-token'):
        import re
        if not re.fullmatch(r'r\d+', rest[1]):
            raise ValueError('Use a reference from the last read.')
    return args
