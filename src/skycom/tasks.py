"""Durable, single-writer task journals. No model decides what gets persisted."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import time
import uuid
from contextvars import ContextVar
from contextlib import contextmanager

_private_values = ContextVar('skycom_private_values', default=())


@contextmanager
def private_scope():
    token = _private_values.set(())
    try:
        yield
    finally:
        _private_values.reset(token)


def register_private_value(value):
    if not isinstance(value,str) or not value:
        raise ValueError('Private input must be nonempty text')
    _private_values.set(_private_values.get()+(value,))


def root():
    return Path(os.environ.get('SKYCOM_STATE_DIR', str(Path.home() / '.local/state/skycom'))) / 'tasks'


def task_path(task_id):
    if not re.fullmatch(r'[a-f0-9]{32}', task_id):
        raise ValueError('invalid task ID')
    return root() / task_id


def redact(value):
    if isinstance(value, str):
        for private in sorted(_private_values.get(),key=len,reverse=True):
            value = value.replace(private,'[REDACTED_PRIVATE_INPUT]')
        return re.sub(r'hf_[A-Za-z0-9]{10,}', '[REDACTED_TOKEN]', value)
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, dict):
        return {k: redact(v) for k, v in value.items()}
    return value


def read(task_id):
    data = (task_path(task_id) / 'events.jsonl').read_bytes()
    lines = data.splitlines(keepends=True)
    events = []
    for i, line in enumerate(lines):
        if not line.endswith(b'\n') and i == len(lines) - 1:
            break  # A killed append can leave a partial final record.
        event = json.loads(line)
        if event.get('seq') != len(events):
            raise ValueError('task journal sequence is corrupt')
        events.append(event)
    if not events or events[0].get('kind') != 'start':
        raise ValueError('task journal has no complete start record')
    return events


def timed_call(journal, category, operation, function, *args, model=None, **kwargs):
    """Measure one call without recording its arguments, response, or error text."""
    ident=uuid.uuid4().hex
    journal.append('operation_started',operation_id=ident,category=category,operation=operation,model=model)
    began=time.monotonic()
    status='ok'
    try:
        return function(*args,**kwargs)
    except BaseException as exc:
        status='interrupted' if isinstance(exc,(KeyboardInterrupt,SystemExit)) else 'error'
        raise
    finally:
        seconds=time.monotonic()-began
        journal.append('operation_finished',operation_id=ident,seconds=seconds,status=status)


def stats(events):
    """Summarize measured calls; never impute durations for killed/legacy runs."""
    starts={e['operation_id']:e for e in events if e['kind']=='operation_started'}
    finished={e['operation_id']:e for e in events if e['kind']=='operation_finished'}
    groups={}
    for ident,start in starts.items():
        key=(start['category'],start['operation'],start.get('model'))
        row=groups.setdefault(key,dict(category=key[0],operation=key[1],model=key[2],calls=0,completed=0,errors=0,interrupted=0,unfinished=0,seconds=0.0))
        row['calls']+=1
        end=finished.get(ident)
        if end is None:row['unfinished']+=1;continue
        row['completed']+=1;row['seconds']+=end['seconds']
        row['errors']+=end['status']=='error'
        row['interrupted']+=end['status']=='interrupted'
    result=list(groups.values())
    total=sum(r['seconds'] for r in result)
    for row in result:row['seconds']=round(row['seconds'],6)
    outcomes=[e for e in events if e['kind']=='result']
    return {'instrumented':bool(starts),'task_status':outcomes[-1]['status'] if outcomes else None,
            'measured_seconds':round(total,6),'unfinished_operations':sum(r['unfinished'] for r in result),
            'operations':result,
            'limits':'Completed instrumented calls only; excludes pauses, startup, journal I/O and uninstrumented work. Browser prepare may include visual model inference. Legacy calls and hard-killed calls have no inferred duration.'}


class Journal:
    def __init__(self, task_id=None):
        self.id = task_id or uuid.uuid4().hex
        self.path = task_path(self.id)
        if task_id is None:
            self.path.mkdir(parents=True, mode=0o700)
        elif not self.path.is_dir():
            raise ValueError('task does not exist')
        self.lock = open(self.path / 'lock', 'a')
        os.chmod(self.path / 'lock', 0o600)
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise ValueError('task is already running') from None
        try:
            file = self.path / 'events.jsonl'
            self.events = read(self.id) if file.exists() and file.stat().st_size else []
            # Remove only an incomplete last append, never complete records.
            if file.exists():
                raw = file.read_bytes()
                end = raw.rfind(b'\n') + 1
                if end != len(raw):
                    with open(file, 'r+b') as stream:
                        stream.truncate(end)
            fd = os.open(file, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
            self.stream = os.fdopen(fd, 'a')
        except BaseException:
            self.lock.close()
            raise

    def append(self, kind, **data):
        event = redact(dict(data, kind=kind, seq=len(self.events), time=time.time()))
        self.stream.write(json.dumps(event, ensure_ascii=False) + '\n')
        self.stream.flush()
        os.fsync(self.stream.fileno())
        self.events.append(event)
        if kind == 'start':
            for directory in (self.path, self.path.parent):
                fd = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
        return event

    def close(self):
        self.stream.close()
        self.lock.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def main(argv=None):
    parser = argparse.ArgumentParser(prog='skycom task')
    parser.add_argument('command', choices=['show', 'stats', 'resume'])
    parser.add_argument('id')
    parser.add_argument('--steps', type=int, default=12)
    args = parser.parse_args(argv)
    if args.steps < 1:
        parser.error('--steps must be positive')
    if args.command == 'show':
        events = read(args.id)
        print(json.dumps({'id': args.id, 'events': events}, indent=2))
        return 0
    if args.command == 'stats':
        print(json.dumps({'id':args.id,**stats(read(args.id))},indent=2))
        return 0
    if read(args.id)[0].get('task_kind') == 'procedure_sequence':
        from skycom.procedure_sequence import resume
        return resume(args.id)
    if read(args.id)[0].get('task_kind') == 'procedure':
        from skycom.procedure_tasks import resume
        return resume(args.id)
    from skycom.structured import resume
    return resume(args.id, args.steps)
