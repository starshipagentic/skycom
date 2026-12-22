"""Bounded action-time input reuse for an explicitly authorized live trial group."""
from contextlib import contextmanager
import os
import stat


class TrialAuthentication:
    def __init__(self, *, fd=None):
        value=os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None) if fd is None else fd
        if value is None:raise ValueError('MFA qualification requires an inherited authentication pipe')
        fd=int(value)
        if fd<=2 or not stat.S_ISFIFO(os.fstat(fd).st_mode):
            raise ValueError('MFA qualification input must be an inherited pipe')
        try:self.secret=bytearray(os.read(fd,4096))
        finally:os.close(fd)
        if not self.secret:raise ValueError('Authentication input is empty')

    @contextmanager
    def trial(self):
        if not self.secret:raise ValueError('Authentication trial group is closed')
        reader,writer=os.pipe();identity=os.fstat(reader)
        previous=os.environ.get('SKYCOM_BENCH_UNLOCK_FD')
        try:
            os.write(writer,self.secret);os.close(writer);writer=None
            os.environ['SKYCOM_BENCH_UNLOCK_FD']=str(reader)
            yield
        finally:
            if previous is None:os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None)
            else:os.environ['SKYCOM_BENCH_UNLOCK_FD']=previous
            try:
                current=os.fstat(reader)
                if (current.st_dev,current.st_ino)==(identity.st_dev,identity.st_ino):os.close(reader)
            except OSError:pass
            if writer is not None:os.close(writer)

    def close(self):
        self.secret[:]=b'\0'*len(self.secret)
        self.secret.clear()
