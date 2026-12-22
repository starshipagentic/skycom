"""Cross-process exclusion for registered procedures that own desktop focus."""
from contextlib import contextmanager
from functools import wraps
import fcntl
import os
import threading
from pathlib import Path

# These registered operations do not use foreground UI or desktop app state.
BACKGROUND_PROCEDURES=frozenset({'keychain-disposable-roundtrip-v1','ente-auth-install-check-v1'})


def path():
    return Path.home()/'.local/state/skycom/desktop-procedure.lock'


_local=threading.local()
ENV='SKYCOM_DESKTOP_LEASE_FD'


def current_fd():
    active=getattr(_local,'active',None)
    return active[1] if active and active[0]==os.getpid() else None


def inherit(env):
    """Transfer ownership context to a direct child, never a secret value."""
    env.pop(ENV,None)
    fd=current_fd()
    if fd is None:return ()
    env[ENV]=str(fd)
    return (fd,)


@contextmanager
def acquire():
    if current_fd() is not None:
        yield
        return
    destination=path();destination.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    inherited=os.environ.pop(ENV,None)
    if inherited is None:
        fd=os.open(destination,os.O_CREAT|os.O_RDWR,0o600)
    else:
        try:
            supplied=int(inherited)
            if supplied<=2:raise ValueError
            observed=os.fstat(supplied);expected=destination.stat()
            if (observed.st_dev,observed.st_ino)!=(expected.st_dev,expected.st_ino):raise ValueError
            fd=os.dup(supplied)
        except (ValueError,OSError):
            raise RuntimeError('Invalid inherited desktop ownership descriptor') from None
        os.close(supplied)
    try:
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Another Skycom desktop task is active; no UI action dispatched') from None
        _local.active=(os.getpid(),fd)
        try:yield
        finally:_local.active=None
    finally:os.close(fd)


def session(operation):
    @wraps(operation)
    def wrapped(*args,**kwargs):
        from skycom.awake import keep_awake
        with acquire(), keep_awake():return operation(*args,**kwargs)
    return wrapped


def serialized(operation):
    @wraps(operation)
    def wrapped(procedure,*args,**kwargs):
        if procedure.get('id') in BACKGROUND_PROCEDURES:
            return operation(procedure,*args,**kwargs)
        with acquire():
            return operation(procedure,*args,**kwargs)
    return wrapped
