"""Remember verified procedure bindings as evidence, never automatic permission."""
import hashlib,json,shlex,time
from pathlib import Path
ROOT=Path.home()/'.local/state/skycom/task-recipes'


def path_for(task):return ROOT/(hashlib.sha256(task.strip().encode()).hexdigest()+'.json')


def remember(task,command,output,exit_code):
    if exit_code:return False
    try:argv=shlex.split(command)
    except ValueError:return False
    if argv[:3]!=['skycom','procedure','run'] or len(argv)!=7 or argv[4]!='--profile-label' or argv[6]!='--durable':return False
    # Only independently verified, bounded profile-bound procedures qualify.
    if argv[3] not in ('chrome-profile-select-v1','chrome-outlook-calendar-v1'):return False
    rows=[]
    for line in output.splitlines():
        try:rows.append(json.loads(line))
        except ValueError:pass
    verified=next((r for r in rows if isinstance(r,dict) and r.get('status')=='verified' and isinstance(r.get('task_id'),str)),None)
    if not verified:return False
    from skycom.procedures import CATALOG
    from skycom.procedure_history import fingerprint
    from skycom.terminal_intent import write
    write(path_for(task),dict(procedure=argv[3],profile=argv[5],task_id=verified['task_id'],source=fingerprint(CATALOG[argv[3]]),time=time.time()))
    return True


def recall(task):
    from skycom.procedures import CATALOG
    from skycom.procedure_history import fingerprint
    try:
        value=json.loads(path_for(task).read_text());procedure=value['procedure']
        if procedure not in CATALOG or value['source']!=fingerprint(CATALOG[procedure]):return None
        return {k:value[k] for k in ('procedure','profile','task_id')}
    except (OSError,ValueError,KeyError,TypeError):return None
