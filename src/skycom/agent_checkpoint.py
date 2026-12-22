"""Private bounded-task continuation; replay context, never replay commands."""
import json
import uuid
from pathlib import Path

ROOT=Path.home()/'.local/state/skycom/continuations'


def save(task,messages,observations,cfg):
    from skycom.terminal_intent import write
    ident=uuid.uuid4().hex
    routing={k:cfg[k] for k in ('compute_provider','compute_model','compute_endpoint','model_timeout','use_local','judge','safety','candidate_instruction') if k in cfg}
    write(ROOT/(ident+'.json'),dict(task=task,messages=messages,observations=observations,config=routing,status='unfinished'))
    return ident


def load(ident):
    if len(ident)!=32 or any(c not in '0123456789abcdef' for c in ident):raise ValueError('Invalid continuation ID')
    value=json.loads((ROOT/(ident+'.json')).read_text())
    if value.get('status')!='unfinished' or not isinstance(value.get('task'),str) or not isinstance(value.get('messages'),list):raise ValueError('Invalid continuation')
    return value
