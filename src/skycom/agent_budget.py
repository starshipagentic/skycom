"""Bounded adaptive effort. Novel successful output is progress, not completion."""
import shlex
import time


def command_key(command):
    try:return tuple(shlex.split(command))
    except ValueError:return (command,)


class Budget:
    def __init__(self, explicit=None, ceiling=60, seconds=600):
        self.adaptive=explicit is None
        self.limit=12 if self.adaptive else explicit
        self.ceiling=ceiling if self.adaptive else explicit
        self.seconds=seconds;self.started=time.monotonic()
        self.last_progress=0;self.seen=set();self.failures={}

    def observe(self,step,command,code,output):
        key=command_key(command)
        if code:
            self.failures[key]=self.failures.get(key,0)+1
            return False
        self.failures.pop(key,None)
        evidence=(key,output)
        if evidence in self.seen:return False
        self.seen.add(evidence);self.last_progress=step
        return True

    def allowed(self,step):
        if time.monotonic()-self.started>=self.seconds:return False,'Elapsed-time limit reached'
        if step>self.ceiling:return False,'Hard step limit reached'
        if step<=self.limit:return True,''
        if self.adaptive and self.last_progress>=step-8:
            self.limit=min(self.ceiling,self.limit+6)
            return True,f'Recent new successful observation; continuing through step {self.limit}'
        return False,'No recent new successful observation; save progress rather than spin'


def tool_correction(command):
    parts=command_key(command)
    if parts[:2]==('ax','run') and len(parts)==3 and parts[2]!='-':
        from pathlib import Path
        try:exists=Path(parts[2]).expanduser().is_file()
        except (OSError,ValueError):exists=False
        if not exists:
            return 'ax run takes an existing script FILE or stdin (-), not inline AppleScript. For inline AppleScript use osascript -e with one quoted script argument. No script file was found at the supplied path.'
    if parts[:2]==('ax','keys') and len(parts)==4:
        value=parts[3].lower()
        if '+' in value and value.split('+')[0] in ('cmd','command','ctrl','control','alt','option','shift'):
            return 'ax keys types literal text; it does not press shortcut combinations. Use ax key APP KEYCODE MODIFIERS, or discover and click a named menu item with ax menu / ax click. Do not type this shortcut string.'
    if parts[:2]==('ax','menus') and len(parts)>3:
        return 'ax menus APP lists menu names. To inspect one menu use ax menu APP "MENU" (singular).'
    return None
