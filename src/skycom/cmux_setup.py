"""Optional, on-demand cmux automation setup. Never imported by installation."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time


def jsonc_tokens(text):
    """Tokenize JSONC while retaining original offsets for a minimal edit."""
    pattern=re.compile(r'\s+|//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}\[\],:]')
    tokens=[]; position=0
    for match in pattern.finditer(text):
        if match.start()!=position:raise ValueError('Unsupported cmux JSONC syntax')
        position=match.end(); value=match.group()
        if value.isspace() or value.startswith(('//','/*')):continue
        tokens.append((value,match.start(),match.end()))
    if position!=len(text):raise ValueError('Unsupported cmux JSONC syntax')
    return tokens


def automation_edit(text):
    tokens=jsonc_tokens(text)
    # Validate structure, reject duplicate keys, and allow JSONC trailing commas.
    compact=''.join(t[0] for i,t in enumerate(tokens) if not (t[0]==',' and i+1<len(tokens) and tokens[i+1][0] in ('}',']')))
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('Duplicate cmux configuration key')
            result[key]=value
        return result
    data=json.loads(compact,object_pairs_hook=unique)
    if not isinstance(data,dict):raise ValueError('cmux configuration must be an object')
    automation=data.get('automation',{})
    if not isinstance(automation,dict):raise ValueError('cmux automation configuration must be an object')
    mode=automation.get('socketControlMode')
    if mode not in (None,'cmuxOnly','automation'):
        raise ValueError('Preserving explicit cmux socket mode: '+str(mode))
    if mode=='automation':return text,False
    # Locate keys only at their actual object depth, never in comments/strings.
    depth=0; section=None
    for i,(value,start,end) in enumerate(tokens):
        if value=='"automation"' and depth==1 and tokens[i+1][0]==':':
            section=i+2;break
        if value in ('{','['):depth+=1
        elif value in ('}',']'):depth-=1
    if section is None:
        if 'automation' in data:raise ValueError('Escaped automation key needs a manual configuration edit')
        pos=tokens[0][2]
        insertion='\n  "automation": {"socketControlMode": "automation"}'+(',' if data else '')
        return text[:pos]+insertion+text[pos:],True
    depth=0
    for i in range(section,len(tokens)):
        value,start,end=tokens[i]
        if value=='"socketControlMode"' and depth==1 and tokens[i+1][0]==':':
            target=tokens[i+2]
            return text[:target[1]]+'"automation"'+text[target[2]:],True
        if value in ('{','['):depth+=1
        elif value in ('}',']'):
            depth-=1
            if depth==0:break
    pos=tokens[section][2]
    if 'socketControlMode' in automation:raise ValueError('Escaped socketControlMode key needs a manual configuration edit')
    insertion='"socketControlMode": "automation"'+(',' if automation else '')
    return text[:pos]+insertion+text[pos:],True


def prepare_config(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('cmux config is a symlink; automatic edit declined')
    original=path.read_text() if path.exists() else '{}\n'
    updated,changed=automation_edit(original)
    if not changed:return {'changed':False,'path':str(path)}
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and path.stat().st_uid!=os.getuid():raise ValueError('cmux config belongs to another user')
    backup=None
    if path.exists():
        backup=path.with_name(path.name+'.skycom-'+str(time.time_ns())+'.bak')
        with backup.open('x') as stream:stream.write(original)
        backup.chmod(0o600)
    fd,name=tempfile.mkstemp(prefix='.skycom-',dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream:stream.write(updated)
        if path.exists() and path.read_text()!=original:raise ValueError('cmux config changed concurrently; retry later')
        os.replace(name,path)
    finally:
        if os.path.exists(name):os.unlink(name)
    return {'changed':True,'path':str(path),'backup':str(backup) if backup else None}


def restart_listener():
    """Use cmux's observed, listener-only palette command; never quit cmux."""
    try:
        import ApplicationServices as AS
        from AppKit import NSRunningApplication
        from skycom.lanes.dlaya import attr
    except ImportError as exc:
        raise RuntimeError('This cmux version needs Restart CLI Listener; native accessibility support is not installed') from exc
    apps=NSRunningApplication.runningApplicationsWithBundleIdentifier_('com.cmuxterm.app')
    if len(apps)!=1:raise RuntimeError('Cannot uniquely identify running cmux')
    pid=int(apps[0].processIdentifier())
    root=AS.AXUIElementCreateApplication(pid)
    def find(attribute,value):
        queue=list(attr(root,'AXWindows') or []);count=0
        while queue and count<800:
            element=queue.pop(0);count+=1
            if attr(element,attribute)==value:return element
            queue.extend(attr(element,'AXChildren') or [])
        return None
    result=subprocess.run(['/usr/bin/osascript','-e','tell application "cmux" to activate\ntell application "System Events" to tell process "cmux" to keystroke "p" using {command down, shift down}'],capture_output=True,text=True,timeout=5)
    if result.returncode:raise RuntimeError('Unable to open cmux command palette')
    deadline=time.monotonic()+3;field=None
    while time.monotonic()<deadline:
        field=find('AXIdentifier','CommandPaletteSearchField')
        if field is not None:break
        time.sleep(.1)
    if field is None:raise RuntimeError('cmux command palette search field not observed; no text sent')
    if AS.AXUIElementSetAttributeValue(field,'AXValue','>Restart CLI Listener')!=0:
        raise RuntimeError('Could not set cmux palette search')
    deadline=time.monotonic()+3
    while time.monotonic()<deadline:
        button=find('AXValue','palette.restartSocketListener')
        if button is not None:
            if AS.AXUIElementPerformAction(button,'AXPress')!=0:raise RuntimeError('Restart CLI Listener action failed')
            return
        time.sleep(.1)
    raise RuntimeError('Restart CLI Listener command not observed; no command executed')


def recover(binary):
    """Called only after live ancestry rejection on a requested cmux task."""
    if os.environ.get('SKYCOM_CMUX_AUTO_SETUP','1')=='0':
        raise RuntimeError('Automatic cmux setup disabled by SKYCOM_CMUX_AUTO_SETUP=0')
    version=subprocess.run([binary,'--version'],capture_output=True,text=True,timeout=3)
    match=re.search(r'cmux (\d+)\.(\d+)\.(\d+)',version.stdout)
    if version.returncode or not match or tuple(map(int,match.groups()))<(0,64,17):
        raise RuntimeError('cmux automatic setup requires a version with verified automation-mode support (0.64.17 or newer)')
    # Preserve an explicit legacy restriction, including when no JSON override exists.
    legacy=subprocess.run(['/usr/bin/defaults','read','com.cmuxterm.app','socketControlMode'],capture_output=True,text=True,timeout=3)
    if legacy.returncode==0 and legacy.stdout.strip() not in ('cmuxOnly','automation'):
        raise RuntimeError('Preserving explicit legacy cmux socket mode: '+legacy.stdout.strip())
    path=Path.home()/'.config/cmux/cmux.json'
    receipt=prepare_config(path)
    # The socket is inaccessible, so use the same named action as the user.
    script='''tell application "System Events" to tell process "cmux"
click menu item "Reload Configuration" of menu 1 of menu bar item "cmux" of menu bar 1
end tell'''
    result=subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,text=True,timeout=8)
    receipt['reload_ok']=result.returncode==0
    if result.returncode:
        raise RuntimeError('cmux setup saved; Reload Configuration could not be invoked: '+result.stderr.strip())
    return receipt
