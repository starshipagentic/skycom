"""Fixed-name execution stages: never record arguments, results or exception text."""
from contextvars import ContextVar
import time

STAGES=frozenset({'launch_installed_app','download_installer','verify_installer','mount_installer','verify_app_source','copy_application','verify_installed_app','detach_installer','verify_account','composer_available','open_composer','wait_composer',
 'recipient_ready','fill_subject','fill_body','verify_draft_contents','save_draft',
 'wait_composer_closed','open_drafts','find_saved_draft','select_saved_draft',
 'reopen_draft','verify_saved_draft','close_draft'})
_sink=ContextVar('skycom_procedure_trace',default=None)

def bind(callback):return _sink.set(callback)
def reset(token):_sink.reset(token)

def call(name,operation,*args,**kwargs):
    if name not in STAGES:raise ValueError('Unknown procedure stage')
    sink=_sink.get();started=time.monotonic()
    if sink:sink({'stage':name,'state':'entered'})
    try:
        result=operation(*args,**kwargs)
    except BaseException:
        if sink:sink({'stage':name,'state':'failed','seconds':time.monotonic()-started})
        raise
    if sink:sink({'stage':name,'state':'completed','seconds':time.monotonic()-started})
    return result

def require(name,reason,operation,*args,**kwargs):
    def checked():
        if not operation(*args,**kwargs):raise RuntimeError(reason)
        return True
    return call(name,checked)
