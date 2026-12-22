"""Named macOS appearance operation with separate system-preference readback."""
import subprocess
import time


def script(source):
    return subprocess.run(['osascript','-e',source],capture_output=True,text=True,check=True,timeout=10).stdout.strip()


def read_dark():
    value=script('tell application "System Events" to get dark mode of appearance preferences')
    if value not in ('true','false'):
        raise RuntimeError('macOS appearance could not be read')
    return value=='true'


def set_dark(target):
    if type(target) is not bool:
        raise ValueError('Appearance target must be boolean')
    initial=read_dark()
    if initial != target:
        script('tell application "System Events"\ntell appearance preferences\nset dark mode to '+str(target).lower()+'\nend tell\nend tell')
    deadline=time.monotonic()+3
    while True:
        actual=read_dark()
        if actual==target or time.monotonic()>=deadline:break
        time.sleep(.1)
    return {'target_verified':actual==target,'verified':actual==target,
            'initial_dark':initial,'final_dark':actual,'changed':initial!=actual}
