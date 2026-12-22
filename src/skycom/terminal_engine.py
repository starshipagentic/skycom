"""One terminal workflow with native app adapters and process-based verification."""
import json,os,shlex,subprocess,sys,time,uuid
from pathlib import Path
from skycom.terminal_intent import ROOT,write,plan as select_plan,retain

def applescript(script):
    r=subprocess.run(['osascript','-e',script],capture_output=True,text=True,timeout=12)
    if r.returncode:raise RuntimeError(r.stderr.strip())
    return r.stdout.strip()
def quote(s):return json.dumps(s)

def create_native(plan,command):
    app=plan['app'];scope=plan['scope']
    if scope=='current':raise RuntimeError('Current-terminal adapter needs an explicit idle destination; never type into a running Skycom shell')
    if app=='cmux':
        from skycom.terminal_recipe import Cmux
        client=Cmux();ctx=client.call('system.identify',{});src=ctx.get('caller') or ctx.get('focused') or {}
        ws=os.environ.get('CMUX_WORKSPACE_ID') or src.get('workspace_id');surface=os.environ.get('CMUX_SURFACE_ID') or src.get('surface_id')
        if not ws or not surface:raise RuntimeError('cmux source workspace/surface unavailable')
        before=client.call('surface.list',{'workspace_id':ws}).get('surfaces',[])
        ids={str(s.get('id') or s.get('surface_id')).lower() for s in before}
        if surface.lower() not in ids:raise RuntimeError('cmux caller surface is stale')
        if scope=='new_tab':new=client.call('surface.create',{'workspace_id':ws,'type':'terminal','focus':True})
        elif scope=='new_workspace':new=client.call('workspace.create',{'working_directory':plan['directory']})
        else:raise RuntimeError('Use new tab or new workspace for cmux; new window is not yet implemented')
        dest=new.get('surface_id');dest_ws=new.get('workspace_id')
        if not dest or not dest_ws or dest.lower() in ids:raise RuntimeError('cmux failed to establish a new destination')
        after=client.call('surface.list',{'workspace_id':dest_ws}).get('surfaces',[])
        after_ids={str(s.get('id') or s.get('surface_id')).lower() for s in after}
        if dest.lower() not in after_ids:raise RuntimeError('New cmux surface is missing')
        if scope=='new_tab' and (dest_ws.lower()!=ws.lower() or after_ids-ids!={dest.lower()}):raise RuntimeError('Same-workspace new-tab contract failed')
        if scope=='new_workspace' and dest_ws.lower()==ws.lower():raise RuntimeError('New workspace was not created')
        binding={'workspace_id':dest_ws,'surface_id':dest}
        if plan.get('workspace_title'):client.call('workspace.rename',{'workspace_id':dest_ws,'title':plan['workspace_title']})
        if plan.get('tab_title'):client.call('tab.action',dict(binding,action='rename',title=plan['tab_title']))
        client.call('surface.send_text',dict(binding,text=command+'\n'))
        client.call('surface.focus',binding)
        return {'app':app,'original':{'workspace_id':ws,'surface_id':surface},'target':binding,'created':new,'new_destination':True,'connection_recovery':getattr(client,'recovery',None)}
    if app=='ghostty':
        if scope not in ('new_tab','new_window'):raise RuntimeError('Ghostty supports windows/tabs, not cmux workspaces')
        creation='set w to new window with configuration conf\nset t to focused terminal of selected tab of w' if scope=='new_window' else 'if (count of windows) is 0 then error "No Ghostty window for a same-window tab"\nset w to front window\nset tabRef to new tab in w with configuration conf\nselect tab tabRef\nset t to focused terminal of tabRef'
        script='tell application "Ghostty"\nset priorIds to id of every terminal\nset conf to new surface configuration\nset initial working directory of conf to '+quote(plan['directory'])+'\nset initial input of conf to '+quote(command+'\n')+'\n'+creation+'\nset targetId to id of t\nif priorIds contains targetId then error "Not a new Ghostty terminal"\nfocus t\nreturn targetId\nend tell'
        return {'app':app,'target_id':applescript(script),'new_destination':True}
    if app=='terminal':
        if scope not in ('new_tab','new_window'):raise RuntimeError('Apple Terminal has windows/tabs, not cmux workspaces')
        if scope=='new_window':
            script='tell application "Terminal"\nset oldTtys to {}\nrepeat with w in windows\ntry\nif visible of w then set oldTtys to oldTtys & (tty of every tab of w)\nend try\nend repeat\nset t to do script '+quote(command)+'\nif oldTtys contains (tty of t) then error "Terminal reused an old tty"\nactivate\nreturn tty of t\nend tell'
        else:
            script='''tell application "Terminal"
if (count of windows) is 0 then error "No Terminal window for a new tab"
activate
set windowId to id of front window
set sourcePosition to position of front window
set oldTtys to {}
repeat with w in windows
try
if visible of w then set oldTtys to oldTtys & (tty of every tab of w)
end try
end repeat
end tell
tell application "System Events" to tell process "Terminal"
set frontmost to true
set oldAXWindowCount to count of windows
set tabMenu to menu 1 of menu item "New Tab" of menu 1 of menu bar item "Shell" of menu bar 1
set tabItems to menu items of tabMenu
set didClick to false
repeat with entry in tabItems
if (name of entry) starts with "New Tab with Profile" then
click entry
set didClick to true
exit repeat
end if
end repeat
if not didClick then error "Default New Tab menu action unavailable"
end tell
tell application "Terminal"
set destinationTty to ""
repeat 30 times
repeat with w in windows
try
repeat with ti from 1 to count of tabs of w
set candidateTty to tty of tab ti of w
if oldTtys does not contain candidateTty then
set destinationTty to candidateTty
set destinationWindow to id of w
set destinationIndex to ti
end if
end repeat
end try
end repeat
if destinationTty is not "" then exit repeat
delay 0.1
end repeat
if destinationTty is "" then error "New Terminal tab was not created; no command sent"
if destinationWindow is not windowId then
-- macOS native tab groups can expose one script window per visual tab.
if (position of window id destinationWindow) is not sourcePosition then error "New terminal is outside the requested window"
tell application "System Events" to tell process "Terminal"
if (count of windows) is not oldAXWindowCount then error "A new window appeared instead of a same-window tab"
end tell
end if
set t to tab destinationIndex of window id destinationWindow
do script '''+quote(command)+''' in t
return tty of t
end tell'''
        return {'app':app,'tty':applescript(script),'new_destination':True}
    raise RuntimeError('Unsupported terminal application')

def execute(plan,timeout=15,capture_output=False):
    if plan.get('scope')=='current':
        from skycom.terminal_shell import execute_current
        return execute_current(plan)
    started=time.monotonic();job_id=uuid.uuid4().hex;directory=ROOT/'runs'/job_id;directory.mkdir(parents=True,mode=0o700)
    job=directory/'job.json';result={'job_id':job_id,'plan':plan,'choose':True,'execute':False,'complete':False,'status':'running'}
    try:
        if plan.get('interaction')=='unsupported':raise RuntimeError('Post-launch interaction has no verified adapter: '+plan.get('interaction_request',''))
        if plan['app']!='cmux' and any(plan.get(k) for k in ('workspace_title','tab_title')):raise RuntimeError('Requested terminal titles require an implemented title adapter')
        if plan['app']!='cmux' and plan.get('interaction','none')!='none':raise RuntimeError('Post-launch screen interaction currently requires a bound cmux surface')
        if not Path(plan['directory']).is_dir():raise RuntimeError('Directory does not exist: '+plan['directory'])
        if capture_output and plan['completion']!='exit_zero':raise RuntimeError('Capture verification only supports finite tasks')
        write(job,{'job_id':job_id,'plan':plan,'capture_output':capture_output})
        runner=Path(__file__).with_name('terminal_job.py')
        command='cd -- '+shlex.quote(plan['directory'])+' && '+shlex.join([sys.executable,str(runner),str(job)])
        binding=create_native(plan,command);result.update(binding=binding,execute=True)
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            receipt=directory/'job-result.json'
            if receipt.exists():
                evidence=json.loads(receipt.read_text());result['process_evidence']=evidence
                if evidence['job_id']!=job_id or evidence['cwd']!=plan['directory'] or evidence['terminal'] is not True:raise RuntimeError('Destination cwd/TTY/job identity verification failed')
                if binding.get('tty') and binding['tty']!=evidence['tty']:raise RuntimeError('Program ran in the wrong Terminal tab')
                if evidence['state']=='failed':raise RuntimeError(evidence['reason'])
                if plan['completion']=='running':
                    if evidence['state']=='exited':raise RuntimeError('Interactive program exited instead of staying open')
                    if evidence['state']=='running' and time.time()-evidence['started']>=.6:
                        os.kill(evidence['pid'],0);result['verification']='program process alive on destination TTY; application readiness not established';break
                elif evidence['state']=='exited':
                    if evidence['exit_code']!=0:raise RuntimeError('Command exited '+str(evidence['exit_code']))
                    result['verification']='program exited 0 on destination TTY in requested cwd';break
            time.sleep(.1)
        else:raise RuntimeError('Timed out waiting for terminal program evidence')
        if plan['app']=='cmux':
            from skycom.terminal_recipe import Cmux
            from skycom.terminal_interaction import finish_cmux
            c=Cmux();result['postconditions']=finish_cmux(c,binding['target'],plan)
            if plan.get('interaction')=='navcom_recent':result['verification']='named workspace/tab, destination cwd, live NavCom and RECENT SESSIONS view verified'
            original=c.call('surface.read_text',dict(binding['original'],lines=30)).get('text','')
            if job_id in original:raise RuntimeError('Job command leaked into original cmux terminal')
            c.call('surface.focus',binding['target'])
            focus=c.call('system.identify',{}).get('focused',{})
            if str(focus.get('surface_id','')).lower()!=binding['target']['surface_id'].lower():raise RuntimeError('cmux did not focus the destination')
        result.update(complete=True,status='passed')
    except Exception as exc:result.update(status='failed' if result['execute'] else 'blocked',reason=str(exc))
    result['seconds']=time.monotonic()-started;result['receipt']=str(directory/'result.json');write(Path(result['receipt']),result);return result

def run(task,cfg,trace=None):
    try:selection=select_plan(task,cfg)
    except Exception as exc:print('Terminal planning failed: '+str(exc));return 1
    result=execute(selection['plan']);result['selection']=selection;result['task']=task;write(Path(result['receipt']),result)
    if result['status']!='awaiting_shell':retain(task,selection,result)
    if trace:trace({'event':'terminal_workflow',**result})
    print('SKYCOM · terminal workflow · '+selection['origin']+' · '+str(selection['model_calls'])+' model calls')
    print(('VERIFIED: '+result['verification']) if result['complete'] else result['status'].upper()+': '+result.get('reason',result.get('verification','not verified')))
    print(f"Plan {selection['seconds']:.2f}s · execution {result['seconds']:.2f}s · {result['receipt']}")
    return 0 if result['complete'] or result['status']=='awaiting_shell' else 1
