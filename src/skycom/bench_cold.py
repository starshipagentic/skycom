"""Cold Chrome qualification and measured launch, using exact process identities.

Never force-quits Chrome. Session snapshots stay private. Restoration proves
profile/window/tab URL structure, not arbitrary unsaved website application state.
"""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from skycom.benchmark import STATE, write_json
from skycom import native_chrome as chrome

EXE='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
QUALIFICATION=STATE/'cold-qualification.json'


def running(pid):
    result=subprocess.run(['ps','-p',str(pid),'-o','args='],capture_output=True,text=True,timeout=5)
    return result.returncode==0 and result.stdout.strip().startswith(EXE)


def wait_snapshot(pid, timeout=20):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        try:
            s=chrome.snapshot(pid)
            if s['windows']:return s
        except (RuntimeError,ValueError):pass
        if not running(pid):raise RuntimeError('launched Chrome process exited before session was readable')
        time.sleep(.1)
    raise RuntimeError('Chrome session did not become readable')


def quit_gracefully(pid):
    try:chrome.event(pid,'aevt','quit',interact=True)
    except RuntimeError:
        if running(pid):raise
    deadline=time.monotonic()+12
    while running(pid) and time.monotonic()<deadline:time.sleep(.1)
    if running(pid):raise RuntimeError('Chrome did not quit gracefully; no force quit attempted')


def signature(snapshot):
    return Counter(tuple(t['url'] for t in w['tabs']) for w in snapshot['windows'])


def browser_pids():
    rows=subprocess.check_output(['ps','-axo','pid,args'],text=True).splitlines()
    return {int(parts[0]) for line in rows if len(parts:=line.strip().split(None,1))==2
            and parts[1].startswith(EXE) and '--headless' not in parts[1]}


class ChromeProcess:
    def __init__(self,pid):self.pid=pid
    def wait(self,timeout):
        deadline=time.monotonic()+timeout
        while running(self.pid) and time.monotonic()<deadline:time.sleep(.1)
        if running(self.pid):raise RuntimeError('Chrome is still running after graceful quit')


def launch(args):
    # Use a Launch Services-owned application. A bare subprocess is not a normal
    # GUI launch and must not be tied to a short-lived benchmark worker.
    before=browser_pids()
    subprocess.run(['/usr/bin/open','-n','-a','/Applications/Google Chrome.app','--args',*args],check=True,timeout=10)
    deadline=time.monotonic()+10
    while time.monotonic()<deadline:
        new=browser_pids()-before
        if len(new)==1:return ChromeProcess(new.pop())
        if len(new)>1:raise RuntimeError('ambiguous newly launched Chrome process')
        time.sleep(.1)
    raise RuntimeError('new regular Chrome process did not appear')


def qualify():
    """Use a new disposable user-data directory; never quit the owner's browser."""
    root=STATE/'cold-fixture'
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    profile=Path(tempfile.mkdtemp(prefix='profile-',dir=root))
    page1=profile.parent/(profile.name+'-one.html');page2=profile.parent/(profile.name+'-two.html')
    page1.write_text('<title>Skycom cold fixture one</title><h1>One</h1>')
    page2.write_text('<title>Skycom cold fixture two</title><h1>Two</h1>')
    args=['--user-data-dir='+str(profile),'--profile-directory=Default','--no-first-run','--no-default-browser-check']
    process=None;result={'passed':False,'profile':str(profile),'scope':'Disposable profile; tab URL/order restoration only','launcher':'launch-services-v1'}
    try:
        process=launch(args+['--new-window',page1.as_uri(),page2.as_uri()])
        initial=wait_snapshot(process.pid)
        expected=Counter({(page1.as_uri(),page2.as_uri()):1})
        deadline=time.monotonic()+10
        while signature(initial)!=expected and time.monotonic()<deadline:
            time.sleep(.1);initial=chrome.snapshot(process.pid)
        if signature(initial)!=expected:raise RuntimeError('disposable starting tabs did not match')
        result['before_pid']=process.pid
        quit_gracefully(process.pid);process.wait(timeout=5)
        result['closed_verified']=not running(result['before_pid'])
        process=launch(args+['--restore-last-session'])
        current=wait_snapshot(process.pid)
        deadline=time.monotonic()+10
        while signature(current)!=expected and time.monotonic()<deadline:
            time.sleep(.1);current=chrome.snapshot(process.pid)
        result.update(after_pid=process.pid,restored_tabs=signature(current)==expected,
                      passed=result['closed_verified'] and signature(current)==expected,
                      chrome_version=chrome.get(process.pid,chrome.prop('vers')))
    except Exception as exc:result['error']=str(exc)
    finally:
        if process and running(process.pid):
            try:quit_gracefully(process.pid);process.wait(timeout=5)
            except Exception as exc:result.update(passed=False,cleanup_error=str(exc))
        result['finished']=time.time();write_json(QUALIFICATION,result)
        # Keep disposable profile and files as evidence; cleanup is not a prerequisite.
    return result


def profile_snapshot(pid):
    from skycom.bench_cases import activate,selected_profile
    snap=chrome.snapshot(pid)
    for window in snap['windows']:
        chrome.front_window(pid,window['id']);activate(pid)
        window['profile']=selected_profile(pid)
        if not window['profile']:raise RuntimeError('window profile identity could not be read')
    return snap


def profile_signature(snap):
    return Counter((w['profile'],w.get('mode','normal'),w.get('active_tab_index',1),tuple(t['url']for t in w['tabs']))for w in snap['windows'])


def profile_bindings(state):
    names={'Travis':'Travis','starshipagentic@gmail.com':'starship (starshipagentic@gmail.com)'}
    bindings={}
    for folder,info in state.items():
        label=names.get(info.get('name'))
        if not label:continue
        if label in bindings:raise RuntimeError('ambiguous Chrome profile-directory binding')
        if Path(folder).name!=folder or folder in ('.','..'):raise RuntimeError('invalid profile directory')
        bindings[label]=folder
    if set(bindings)!=set(names.values()):raise RuntimeError('missing Chrome profile-directory binding')
    return bindings


def run_cold(options,record,decider):
    from skycom.native_app import ui_pid
    from skycom.bench_cases import selected_profile,activate,click_profile,profile_labels,capture_app
    if not QUALIFICATION.is_file() or not json.loads(QUALIFICATION.read_text()).get('passed'):
        record.update(status='blocked',error='Disposable cold-launch qualification has not passed');return
    if json.loads(QUALIFICATION.read_text()).get('launcher')!='launch-services-v1':
        record.update(status='blocked',error='Repeat qualification with the current launcher');return
    pid=ui_pid('Google Chrome')
    if chrome.get(pid,chrome.prop('vers'))!=json.loads(QUALIFICATION.read_text()).get('chrome_version'):
        record.update(status='blocked',error='Chrome version changed; repeat disposable qualification');return
    activate(pid);initial_profile=selected_profile(pid)
    if not initial_profile:raise RuntimeError('starting profile not verified')
    labels=[x for x in profile_labels(pid)if x not in ('Edit…','Add Profile…')]
    initial=profile_snapshot(pid)
    click_profile(pid,initial_profile)
    if any(w.get('mode')!='normal' for w in initial['windows']):
        record.update(status='blocked',error='Cold trial requires restorable normal windows; incognito session left open');return
    if any(w['profile'] not in ('Travis','starship (starshipagentic@gmail.com)') for w in initial['windows']):
        record.update(status='blocked',error='Cold trial does not have session bindings for every open profile');return
    if any(t['url'].startswith(('devtools:','chrome-devtools:'))for w in initial['windows']for t in w['tabs']):
        record.update(status='blocked',error='Close pre-existing DevTools before a cold session trial');return
    if any(t['url'] not in ('chrome://newtab/','about:blank') for w in initial['windows'] for t in w['tabs']):
        record.update(status='blocked',error='Real-profile session restore is not qualified for nonblank tabs; browser left open');return
    private=Path(options['directory'])/'session-private';private.mkdir(mode=0o700)
    write_json(private/'before.json',initial)
    # Preserve session files before requesting a graceful quit. Do not modify them.
    cache=Path.home()/'Library/Application Support/Google/Chrome'
    state=json.loads((cache/'Local State').read_text())['profile']['info_cache']
    bindings=profile_bindings(state)
    targets=['Travis','starship (starshipagentic@gmail.com)']
    if set(bindings)!=set(targets):raise RuntimeError('cold test profile-directory bindings are missing or ambiguous')
    for label,folder in bindings.items():
        sessions=cache/folder/'Sessions'
        if sessions.is_dir():shutil.copytree(sessions,private/folder/'Sessions')
    record.update(attribution='Harness backs up/quits/restores; JEV selects persisted profile then live menu; Chrome CLI and exact-PID AX execute; independent session/profile checks',
                  initial_window_count=len(initial['windows']),initial_tab_count=sum(len(w['tabs'])for w in initial['windows']),
                  session_backup='session-private/before.json',session_scope='Profile/window/tab URL structure; unsaved website application state is not assessed')
    old_pid=pid;process=None
    try:
        record['phase']='graceful_quit'
        quit_gracefully(pid)
        record['cold_start_verified']=not running(old_pid)
        if not record['cold_start_verified']:raise RuntimeError('Chrome is still running')
        actions=[{'node':str(i),'kind':'click','label':label,'role':'persisted Chrome profile'}for i,label in enumerate(labels)]
        expected=next(a for a in actions if a['label']=='Travis')
        choice=decider.select(actions,'Open the existing Travis Chrome profile',
            'Chrome is fully closed. These are persisted profile entries; select the exact Travis entry to launch.',direct='CLICK:'+expected['node'])
        if choice!='CLICK:'+expected['node']:
            record.update(status='wrong_selection',claimed_done=choice=='DONE');return
        record['phase']='launch_travis'
        process=launch(['--profile-directory='+bindings['Travis'],'--restore-last-session'])
        pid=process.pid;wait_snapshot(pid);activate(pid)
        record['phase']='verify_travis'
        click_profile(pid,'Travis')
        record['travis_verified']=selected_profile(pid)=='Travis'
        labels=profile_labels(pid);actions=[{'node':str(i),'kind':'click','label':label,'role':'AXMenuItem'}for i,label in enumerate(labels)]
        expected=next(a for a in actions if a['label']==targets[1])
        choice=decider.select(actions,'Open the existing Chrome profile '+targets[1],direct='CLICK:'+expected['node'])
        if choice!='CLICK:'+expected['node']:
            record.update(status='wrong_selection',claimed_done=choice=='DONE');return
        record['phase']='select_starship'
        click_profile(pid,targets[1])
        record.update(target_profile=targets[1],observed_profile=selected_profile(pid),pid=pid,
                      proof=capture_app(pid,Path(options['directory']),'cold-profile-private.png'))
        current=profile_snapshot(pid);write_json(private/'after.json',current)
        record['session_matches']=profile_signature(current)==profile_signature(initial)
        record['verified']=record['travis_verified'] and record['observed_profile']==targets[1] and record['session_matches']
    finally:
        record['restored']=False
        if not running(pid):
            process=launch(['--profile-directory='+bindings['Travis'],'--restore-last-session'])
            pid=process.pid;wait_snapshot(pid)
        # Reopen a previously present profile if Chrome restored only its primary.
        for profile in set(w['profile']for w in initial['windows']):click_profile(pid,profile)
        current=profile_snapshot(pid)
        click_profile(pid,initial_profile)
        record['restored']=profile_signature(current)==profile_signature(initial) and selected_profile(pid)==initial_profile
