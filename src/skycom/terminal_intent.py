"""Model-generated terminal plans; exact-request memory only after repeated proof."""
import hashlib,json,os,time,platform,shutil,sys
from pathlib import Path

SCHEMA_VERSION=3
ROOT=Path.home()/'.local/state/skycom/terminal-learning'
SCHEMA={'type':'object','properties':{
 'app':{'type':'string','enum':['cmux','ghostty','terminal','unsupported']},
 'scope':{'type':'string','enum':['new_tab','new_workspace','new_window','current']},
 'directory':{'type':'string'},'argv':{'type':'array','items':{'type':'string'}},
 'workspace_title':{'type':'string'},'tab_title':{'type':'string'},
 'interaction':{'type':'string','enum':['none','navcom_recent','unsupported']},
 'interaction_request':{'type':'string'},
 'completion':{'type':'string','enum':['exit_zero','running']},'reason':{'type':'string'}},
 'required':['app','scope','directory','argv','completion','reason','workspace_title','tab_title','interaction','interaction_request'],'additionalProperties':False}
PROMPT='''Translate a requested terminal task into the JSON schema. Do not execute anything.
Preserve the user's app, new tab vs new workspace/window vs current terminal, exact directory and requested program/arguments. Ghosty means Ghostty; standard Mac terminal means Terminal. A new cmux tab stays in the same workspace. Do not silently change current into new.
Directory is a separate field, not part of argv. Expand ~/ using the supplied home. Strip natural-language suffixes such as folder, and run, command; preserve quoted directory names. For "run 'codex' command", argv is ["codex"]. Do not invent extra commands. No requested program means argv=[]. argv can contain any requested executable and arguments; it is not restricted to ls/pwd. Use bash -lc only for explicitly requested shell syntax such as pipelines. Simple commands use literal argv.
Completion exit_zero is for a short command; running is for an interactive program such as codex, vim or a server requested to remain open. Respect --help/--version, which are short commands. Unsupported or ambiguous tasks use app=unsupported with a reason. Never claim success. Native tools available: cmux workspace.create, workspace.rename, surface.create, tab.action rename, surface.send_text, surface.read_text and surface.focus. These execute commands inside a bound new terminal; do not claim cmux control is unavailable. Preserve requested workspace_title and tab_title (empty if not requested). Resolve 'same name' to the requested workspace name. Preserve ALL requests after program launch in interaction_request. interaction=navcom_recent means open NavCom's RECENT SESSIONS view and leave it open; use this when asked to browse/search recent conversations without search terms. Any other post-launch interaction uses unsupported, not none. none means no interaction beyond launching the program. NavCom --tui is interactive: completion=running. Previous failure feedback is evidence, not permission to change the user's request.'''

def relevant(task):
    words=task.lower()
    return any(x in words for x in ('cmux','ghostty','ghosty','terminal')) and any(x in words for x in ('run','open','new','cd ','directory','folder','tab','workspace'))

def key(task):return hashlib.sha256(task.strip().encode()).hexdigest()[:24]
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(value,indent=2));tmp.chmod(0o600);tmp.replace(path)
def executable_plan(value):
    return {k:v for k,v in value.items() if k!='reason'}

def runtime_fingerprint(value):
    """Invalidate exact-request memory after executor, app or executable changes."""
    source=Path(__file__).parent
    files=['terminal_intent.py','terminal_engine.py','terminal_job.py','terminal_interaction.py','terminal_recipe.py','terminal_shell.py','cmux_setup.py','cmux_connection.py']
    evidence={'python':list(sys.version_info[:3]),'platform':platform.platform(),
              'code':{name:hashlib.sha256((source/name).read_bytes()).hexdigest() for name in files}}
    app=value.get('app')
    roots={'cmux':Path('/Applications/cmux.app'),'ghostty':Path('/Applications/Ghostty.app'),'terminal':Path('/System/Applications/Utilities/Terminal.app')}
    paths=[]
    if app in roots:paths.append(roots[app]/'Contents/Info.plist')
    argv=value.get('argv') or []
    if argv:
        resolved=shutil.which(argv[0]);evidence['executable']=resolved
        if resolved:paths.append(Path(resolved).resolve())
    evidence['files']={}
    for path in paths:
        try:
            stat=path.stat();evidence['files'][str(path)]=[stat.st_size,stat.st_mtime_ns,stat.st_ino]
        except OSError:evidence['files'][str(path)]=None
    return hashlib.sha256(json.dumps(evidence,sort_keys=True).encode()).hexdigest()

def history(task):
    p=ROOT/'tasks'/(key(task)+'.json')
    return json.loads(p.read_text()) if p.exists() else {'task':task,'attempts':[]}
def validate(plan,cfg):
    from skycom.cli import is_catastrophic
    import shlex
    if set(plan)!=set(SCHEMA['required']):raise ValueError('Invalid terminal plan fields')
    for field in ('app','scope','completion','interaction'):
        if plan[field] not in SCHEMA['properties'][field]['enum']:raise ValueError('Invalid '+field)
    if not isinstance(plan['directory'],str) or not plan['directory'].startswith(('/','~/')):raise ValueError('Directory must be explicit and absolute or home-relative')
    plan['directory']=str(Path(plan['directory']).expanduser().resolve())
    for field in ('workspace_title','tab_title','interaction_request','reason'):
        if not isinstance(plan[field],str) or '\x00' in plan[field]:raise ValueError('Invalid '+field)
    # A literal no-action sentinel is equivalent to an empty request. Never
    # discard an actual operation or convert an unsupported interaction.
    if plan['interaction']=='none' and plan['interaction_request'].strip().lower()=='none':
        plan['interaction_request']=''
    if plan['interaction']=='none' and plan['interaction_request']:raise ValueError('Post-launch request cannot be discarded')
    if plan['interaction']=='navcom_recent' and (not plan['argv'] or Path(plan['argv'][0]).name!='navcom' or not any(a in plan['argv'] for a in ('--tui','--menu','--ui')) or plan['completion']!='running'):
        raise ValueError('Recent-session interaction requires NavCom TUI kept running')
    argv=plan['argv']
    if not isinstance(argv,list) or any(not isinstance(x,str) or '\x00' in x for x in argv):raise ValueError('Invalid argv')
    if argv and (not argv[0] or any(c.isspace() for c in argv[0])):raise ValueError('Program and arguments must be separate')
    if cfg.get('safety','on')=='on' and is_catastrophic(shlex.join(argv)):raise ValueError('Existing Skycom destructive-command gate rejected the plan')
    return plan

class PlanValidationError(ValueError):
    def __init__(self,message,evidence):
        super().__init__(message)
        self.evidence=evidence


def plan(task,cfg,allow_cache=True,patch=None,use_feedback=True):
    from skycom.cli import _chat
    prior=history(task);attempts=prior['attempts'];started=time.monotonic()
    if allow_cache and len(attempts)>=2 and all(a.get('complete') is True and a.get('schema_version')==SCHEMA_VERSION and a.get('runtime_fingerprint')==runtime_fingerprint(a['plan']) for a in attempts[-2:]) and executable_plan(attempts[-1]['plan'])==executable_plan(attempts[-2]['plan']):
        value=validate(dict(attempts[-1]['plan']),cfg)
        return {'plan':value,'origin':'verified exact-request cache','model_calls':0,'seconds':time.monotonic()-started,'runtime_fingerprint':runtime_fingerprint(value)}
    if patch is None:
        saved=ROOT/'prompt-patches'/(hashlib.sha256(str(cfg.get('compute_model')).encode()).hexdigest()[:16]+'.json')
        if saved.exists():patch=json.loads(saved.read_text()).get('instruction','')
    feedback=[{k:a.get(k) for k in ('plan','complete','reason')} for a in attempts[-3:] if a.get('complete') is not True]
    if not use_feedback:feedback=[]
    messages=[{'role':'system','content':PROMPT+('\nCandidate instruction: '+patch if patch else '')},{'role':'user','content':json.dumps({'task':task,'home':str(Path.home()),'prior_failures':feedback})}]
    raw=_chat(dict(cfg,response_tokens=700,response_schema=SCHEMA),messages)
    value=None
    try:
        value=json.loads(raw)
        value=validate(value,cfg)
    except (ValueError,TypeError,KeyError) as exc:
        raise PlanValidationError(str(exc),{'plan':value,'request':messages,'response':raw,'model':cfg.get('compute_model'),'seconds':time.monotonic()-started}) from exc
    return {'plan':value,'origin':'model-generated structured intent','model_calls':1,'model':cfg.get('compute_model'),'seconds':time.monotonic()-started,'request':messages,'response':raw,'runtime_fingerprint':runtime_fingerprint(value)}

def retain(task,selection,result):
    state=history(task);state['attempts'].append({'schema_version':SCHEMA_VERSION,'runtime_fingerprint':selection.get('runtime_fingerprint'),'plan':selection['plan'],'complete':result.get('complete') is True,'reason':result.get('reason'),'receipt':result.get('receipt'),'time':time.time()})
    state['attempts']=state['attempts'][-20:];write(ROOT/'tasks'/(key(task)+'.json'),state)
