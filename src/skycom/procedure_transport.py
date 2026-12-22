"""Forward action-time authentication input only to direct registered recipes."""
import os
import stat

AUTH_PROCEDURES = frozenset({
    'macos-fresh-authentication-v1',
    'chrome-saved-password-check-v1',
    'huggingface-saved-login-check-v1',
    'huggingface-login-handoff-v1',
    'website-ente-mfa-check-v1',
})


def authentication_fds(argv, env):
    """Strip inherited metadata unless this is an exact, shell-free recipe run.

    Never read, duplicate, serialize or manufacture the credential. The caller
    owns the descriptor; the child consumes its pipe only at a verified prompt.
    """
    value = env.pop('SKYCOM_BENCH_UNLOCK_FD', None)
    if value is None or not argv or len(argv) < 3:
        return ()
    authorized = len(argv)>3 and argv[:3] == ['skycom', 'procedure', 'run'] and argv[3] in AUTH_PROCEDURES
    if argv[:2] == ['skycom','sequence']:
        from skycom.procedures import EXECUTABLE
        order=[]
        for item in argv[2:]:
            if item.startswith('--'):break
            order.append(item)
        authorized=bool(order) and set(order).issubset(EXECUTABLE) and bool(set(order) & AUTH_PROCEDURES)
    if argv[:3] == ['skycom','task','resume'] and len(argv)==4:
        from skycom.tasks import read
        first=read(argv[3])[0]
        authorized=(first.get('task_kind')=='procedure_sequence' and bool(set(first.get('order',[])) & AUTH_PROCEDURES)
                    or first.get('task_kind')=='procedure' and first.get('procedure') in AUTH_PROCEDURES)
    if not authorized:return ()
    import fcntl
    try:
        fd = int(value)
        if fd <= 2 or not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError
        if fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE != os.O_RDONLY:
            raise ValueError
    except (OSError, ValueError, TypeError):
        raise ValueError('Authentication input must be a readable inherited pipe') from None
    env['SKYCOM_BENCH_UNLOCK_FD'] = str(fd)
    return (fd,)


def promoted_argv(argv):
    """Caller-selected procedure-only mode: enforce release checks in code."""
    from skycom.procedures import EXECUTABLE
    if not argv:
        raise ValueError('Promoted-procedure mode requires a direct registered command; shell composition is unavailable')
    command=list(argv)
    if command[:3]==['skycom','procedure','run'] and len(command)>3 and command[3] in EXECUTABLE:
        for flag in ('--durable','--promoted-only'):
            if flag not in command:command.append(flag)
        return command
    if command[:2]==['skycom','sequence']:
        if '--promoted-only' not in command:command.append('--promoted-only')
        return command
    if command[:3] in (['skycom','procedure','list'],['skycom','procedure','show'],['skycom','procedure','status']):
        return command
    if command[:3]==['skycom','task','show'] and len(command)==4:
        return command
    if command[:3]==['skycom','task','resume'] and len(command)==4:
        from skycom.tasks import read
        first=read(command[3])[0]
        if first.get('task_kind') in ('procedure','procedure_sequence') and first.get('promoted_only') is True:
            return command
        raise ValueError('Resume requires a task already bound to promoted procedures')
    raise ValueError('Promoted-procedure mode permits registered recipes and their read-only status only')


class SequenceAuthentication:
    """Ephemeral input for declared auth children; never part of task persistence."""
    def __init__(self):
        self.source=os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None)
        self.broker=None
        self.identity=None
        if self.source is not None:
            check={'SKYCOM_BENCH_UNLOCK_FD':self.source}
            self.source=authentication_fds(['skycom','procedure','run','macos-fresh-authentication-v1'],check)[0]
            self.identity=os.fstat(self.source)

    def for_child(self, ident, dispatched):
        from contextlib import nullcontext
        if ident not in AUTH_PROCEDURES or dispatched:return nullcontext()
        if self.broker is None:
            if self.source is None:
                if ident != 'macos-fresh-authentication-v1':return nullcontext()
                raise ValueError('Sequence authentication requires fresh inherited input before dispatch')
            from skycom.qualification_auth import TrialAuthentication
            source=self.source;self.source=None
            self.broker=TrialAuthentication(fd=source)
        return self.broker.trial()

    def close(self):
        if self.broker is not None:self.broker.close()
        if self.source is not None:
            try:
                current=os.fstat(self.source)
                if (current.st_dev,current.st_ino)==(self.identity.st_dev,self.identity.st_ino):os.close(self.source)
            except OSError:pass
            self.source=None
