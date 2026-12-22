"""Bounded cmux directory recipe. No foreground typing and no model calls.

Only an explicit request for a NEW cmux tab/workspace is admitted. A current
terminal may contain Skycom itself or another foreground process; it is not an
interchangeable target. Other tasks remain with the normal controller.
"""
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time
import uuid

RECIPE='cmux-new-terminal-directory-v3'

def match(task):
    patterns=[
      r'in (?:a |the )?new cmux (?:terminal )?(tab|workspace),?\s+(?:cd|change directory) (?:to )?(?:my )?(.+?)(?: folder)?',
      r'(?:open|create) (?:a )?new cmux (?:terminal )?(tab|workspace) (?:in|at) (?:my )?(.+?)(?: folder)?',
    ]
    for pattern in patterns:
        found=re.fullmatch(pattern,task.strip(),re.I)
        if found:
            raw=found[2].strip()
            # Keep quoted paths as one token: words inside them are not instructions.
            try:
                lexer=shlex.shlex(raw,posix=False);lexer.whitespace_split=True;lexer.commenters=''
                tokens=list(lexer)
            except ValueError:return None
            split=next((i for i,t in enumerate(tokens) if t.lower() in ('and','then')),None)
            action=None
            if split is not None:
                suffix=tokens[split+1:]
                if suffix and suffix[0].lower()=='then':suffix=suffix[1:]
                if suffix and suffix[0].lower()=='run':suffix=suffix[1:]
                try:action=shlex.split(' '.join(suffix))
                except ValueError:action=[]
                raw=' '.join(tokens[:split])
            raw=re.sub(r' folder$','',raw,flags=re.I)
            if len(raw)>1 and raw[0]==raw[-1] and raw[0] in "\"'":raw=raw[1:-1]
            if not raw.startswith(('~/','/')) or any(c in raw for c in '\n\r\x00;$`|&<>'):return None
            request={'kind':found[1].lower(),'directory':str(Path(raw).expanduser().resolve())}
            if action is not None:
                if not valid_action(action):request['error']='No terminal recipe for that follow-up command; directory and command were parsed separately. Supported here: ls, ls flags/path, pwd.'
                else:request['argv']=action
            return request
    return None


def valid_action(argv):
    if not argv:return False
    if argv[0]=='pwd':return len(argv)==1
    if argv[0]!='ls':return False
    return all(not any(c in a for c in '\n\r\x00;$`|&<>') and (not a.startswith('-') or a=='--' or re.fullmatch(r'-[aAlh1FdrtS]+',a)) for a in argv[1:])

def shell_command(request,marker):
    prefix='cd -- '+shlex.quote(request['directory'])
    if not request.get('argv'):
        return prefix+" && printf '\\n%s:%s\\n' "+shlex.quote(marker)+' "$PWD"\n'
    if not valid_action(request['argv']):raise ValueError('Unsupported terminal action')
    # Absolute binaries avoid aliases/functions; argv is quoted, never eval'd.
    argv=['/bin/'+request['argv'][0],*request['argv'][1:]]
    return prefix+' && { '+shlex.join(argv)+"; _skycom_rc=$?; printf '\\n%s:%s:%s\\n' "+shlex.quote(marker)+' "$PWD" "$_skycom_rc"; unset _skycom_rc; }\n'

class Cmux:
    def __init__(self):
        self.binary=os.environ.get('CMUX_BUNDLED_CLI_PATH') or shutil.which('cmux') or '/Applications/cmux.app/Contents/Resources/bin/cmux'
        self.socket=os.environ.get('CMUX_SOCKET_PATH')
        recent=Path.home()/'.local/state/cmux/last-socket-path'
        if not self.socket and recent.exists():self.socket=recent.read_text().strip()
        self.ready=False
        self.recovery=None
    def _raw(self,method,params):
        cmd=[self.binary]+(['--socket',self.socket] if self.socket else [])+['--json','rpc',method,json.dumps(params)]
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=6)
        if result.returncode:
            error=result.stderr.strip()
            if 'Broken pipe' in error or 'Connection reset' in error:
                from skycom.cmux_connection import diagnose
                diagnosis=diagnose(self.socket)
                if diagnosis['kind']!='unknown':
                    error=diagnosis['detail']+'; '+diagnosis.get('prerequisite','')
            raise RuntimeError('cmux control unavailable: '+error)
        value=json.loads(result.stdout)
        if value.get('ok') is False:raise RuntimeError(str(value.get('error')))
        return value.get('result',value)
    def call(self,method,params):
        if not self.ready:
            try:self._raw('system.ping',{})
            except RuntimeError:
                from skycom.cmux_connection import diagnose
                if diagnose(self.socket)['kind']!='ancestry_restricted':raise
                from skycom.cmux_setup import recover,restart_listener
                self.recovery=recover(self.binary)
                try:self._raw('system.ping',{})
                except RuntimeError:
                    if diagnose(self.socket)['kind']!='ancestry_restricted':raise
                    restart_listener()
                    self.recovery['listener_restarted']=True
                    self._raw('system.ping',{})
            self.ready=True
        # Only the read-only probe may be retried. Never replay user mutations.
        return self._raw(method,params)

def execute(request,client=None,timeout=8,record=True):
    started=time.monotonic();events=[];row={'recipe':RECIPE,'request':request,'choose':True,'execute':False,'complete':False,'decision_origin':'deterministic recipe match','model_calls':0,'events':events}
    def call(method,params):
        t=time.monotonic();value=client.call(method,params);events.append({'method':method,'params':params,'seconds':time.monotonic()-t});return value
    try:
        if request.get('error'):raise RuntimeError(request['error'])
        if request.get('argv') and not valid_action(request['argv']):raise RuntimeError('Unsupported terminal action; no terminal created')
        if not Path(request['directory']).is_dir():raise RuntimeError('Directory does not exist: '+request['directory'])
        client=client or Cmux()
        context=call('system.identify',{})
        source=context.get('caller') or context.get('focused') or {}
        workspace=os.environ.get('CMUX_WORKSPACE_ID') or source.get('workspace_id')
        original=os.environ.get('CMUX_SURFACE_ID') or source.get('surface_id')
        if not workspace or not original:raise RuntimeError('Cannot identify original workspace and terminal; no input sent')
        row['original']={'workspace_id':workspace,'surface_id':original}
        def inventory(ws):
            surfaces=call('surface.list',{'workspace_id':ws}).get('surfaces',[])
            return {str(x.get('id') or x.get('surface_id')).lower() for x in surfaces if x.get('id') or x.get('surface_id')}
        before=inventory(workspace)
        if original.lower() not in before:raise RuntimeError('Original terminal identity is stale; no terminal created')
        row['surfaces_before']=sorted(before)
        if request['kind']=='tab':
            created=call('surface.create',{'workspace_id':workspace,'type':'terminal','focus':True})
        else:
            created=call('workspace.create',{'working_directory':request['directory']})
        target=created.get('surface_id');destination=created.get('workspace_id',workspace)
        row['created']=created
        if not target or target==original:raise RuntimeError('New terminal identity not established; no input sent')
        if request['kind']=='tab' and destination!=workspace:raise RuntimeError('New tab is not in the original workspace; no input sent')
        if request['kind']=='workspace' and destination==workspace:raise RuntimeError('New workspace identity not established; no input sent')
        after=inventory(destination)
        row['surfaces_after']=sorted(after)
        if target.lower() not in after:raise RuntimeError('Created terminal is absent from live inventory; no input sent')
        if request['kind']=='tab' and (after-before!={target.lower()} or original.lower() not in after):raise RuntimeError('A distinct new tab was not proven; no input sent')
        row['new_terminal_verified']=True
        marker='SKYCOM_CWD_'+uuid.uuid4().hex
        command=shell_command(request,marker)
        binding={'workspace_id':destination,'surface_id':target}
        call('surface.send_text',dict(binding,text=command));row['execute']=True
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            observed=call('surface.read_text',dict(binding,lines=30))
            lines=[line.strip() for line in observed.get('text','').splitlines()]
            expected=marker+':'+request['directory']+(':0' if request.get('argv') else '')
            if request.get('argv'):
                status=next((line[len(marker+':'+request['directory']+':'):] for line in lines if line.startswith(marker+':'+request['directory']+':')),None)
                if status is not None and status!='0':raise RuntimeError('Requested command exited with status '+status)
            if expected in lines:
                if request.get('argv'):row.update(verified_command=request['argv'],command_exit_code=0)
                source_text=call('surface.read_text',{'workspace_id':workspace,'surface_id':original,'lines':30}).get('text','')
                if marker in source_text:raise RuntimeError('Verification marker appeared in original terminal; destination isolation failed')
                row['original_terminal_isolated']=True
                call('surface.focus',binding)
                focused=call('system.identify',{}).get('focused',{})
                if str(focused.get('surface_id','')).lower()!=target.lower():raise RuntimeError('New terminal ran the command but is not the focused tab')
                row['focused_terminal_verified']=True
                row.update(complete=True,status='passed',verified_directory=request['directory'],verification='new surface inventory + isolated source + shell PWD/status + focused destination');break
            time.sleep(.1)
        else:raise RuntimeError('New terminal did not confirm the requested directory before timeout')
    except Exception as exc:row.update(status='failed' if row['execute'] else 'blocked',reason=str(exc))
    row['seconds']=time.monotonic()-started
    if not record:return row
    root=Path.home()/'.local/state/skycom/bench/terminal';root.mkdir(parents=True,exist_ok=True)
    path=root/(str(time.time_ns())+'.json');path.write_text(json.dumps(row,indent=2)+'\n');path.chmod(0o600)
    row['receipt']=str(path)
    return row

def run(request,trace=None):
    row=execute(request)
    if trace:trace({'event':'terminal_recipe',**row})
    print('SKYCOM · recipe · '+RECIPE+' · 0 model calls')
    print(('VERIFIED '+row['verified_directory']+(' · '+shlex.join(row['verified_command'])+' exited 0' if row.get('verified_command') else '')) if row['complete'] else 'BLOCKED: '+row.get('reason','Not verified'))
    print(f"{row['seconds']:.3f}s · receipt: {row['receipt']}")
    return 0 if row['complete'] else 1
