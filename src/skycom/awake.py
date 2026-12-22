"""Task-scoped idle-sleep prevention; never unlocks or covers the desktop."""
from contextlib import contextmanager
import os
import subprocess
import sys
import threading
import warnings

_local = threading.local()


@contextmanager
def keep_awake():
    if sys.platform != 'darwin' or os.environ.get('SKYCOM_KEEP_AWAKE') == '0' or getattr(_local, 'active', False):
        yield
        return
    process = None
    _local.active = True
    try:
        try:
            # -w releases the assertion even if our process is killed.
            # No -d/-u: display sleep and explicit owner locking remain intact.
            process = subprocess.Popen(['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL)
        except OSError as exc:
            warnings.warn('Could not prevent idle sleep: ' + str(exc), RuntimeWarning)
        yield
    finally:
        _local.active = False
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
