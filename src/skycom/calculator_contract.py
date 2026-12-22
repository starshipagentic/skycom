"""Bounded native arithmetic contract and verified, per-model strategy retention.

The model still chooses every command. Code restricts app scope and reads the live
Calculator display independently. Unsupported task shapes are not auto-graded.
"""
import hashlib
import json
import re
import shlex
import subprocess
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

VERSION = 'calculator-native-v6'
STRATEGY = 'For Calculator arithmetic: activate Calculator; clear using app-targeted Escape (ax key Calculator 53; repeat if not zero); type the requested expression and equals with ax keys Calculator; read back with ax copy Calculator. Do not click global coordinates or search terminal text.'


def memory_path(cfg):
    identity = '|'.join(str(cfg.get(k, '')) for k in ('compute_provider','compute_model','compute_endpoint'))
    return Path.home()/'.local/state/skycom/strategies'/('calculator-'+hashlib.sha256(identity.encode()).hexdigest()[:16]+'.json')


def read_text():
    script = '''tell application "System Events"
 tell process "Calculator"
  set panel to last scroll area of group 1 of group 1 of splitter group 1 of group 1 of window 1
  return value of last static text of panel
 end tell
end tell'''
    p = subprocess.run(['/usr/bin/osascript','-e',script],capture_output=True,text=True,timeout=5)
    if p.returncode:
        raise ValueError('Calculator AX display unavailable: '+p.stderr.strip())
    text = ''.join(c for c in p.stdout.strip() if c not in '\u200e\u200f\u202a\u202c\u2066\u2069').replace(',','').replace('−','-')
    return text


def read_display():
    return str(Decimal(read_text()))


class Contract:
    def __init__(self, left, operator, right):
        self.expression = left+operator+right
        a,b=Decimal(left),Decimal(right)
        self.expected = str({'+':lambda:a+b,'-':lambda:a-b,'*':lambda:a*b}[operator]())
        self.memory_used = False

    def instructions(self,cfg):
        text='\nCalculator arithmetic is scoped to Calculator. Use named ax commands only. Clear the existing calculation with ax key Calculator 53 twice before typing (first Escape may clear only the last operand). Enter the complete expression ending with = using ax keys Calculator. For a separate Return use ax key Calculator 36 (singular key, not keys). Never type 36 to press Return. Do not use OCR or mouse clicks. An independent AX display check will verify your final result.\n'
        text += '\nTyped parameter for this request: ' + json.dumps(self.expression+'=') + '. Valid text-entry command: ax keys Calculator ' + shlex.quote(self.expression+'=') + '. This is a parameter binding, not an executed action. You must still choose actions, clear, enter, and verify.\n'
        if not cfg.get('disable_strategy_memory'):
            try:
                row=json.loads(memory_path(cfg).read_text())
                if row.get('version')==VERSION and row.get('verified_passes',0)>=2 and row.get('consecutive_failures',0)<2:
                    self.memory_used=True
                    text+='Previously independently verified strategy (parameters must come from this task): '+STRATEGY+'\n'
            except (OSError,ValueError,TypeError):
                pass
        return text

    def allowed(self,command):
        try: words=shlex.split(command)
        except ValueError: return False
        if words[:2]==['skycom','tool']: words=words[2:]
        if not words or words[0]!='ax': return False
        if len(words)<3 or words[2]!='Calculator': return False
        counts={'front':3,'key':4,'keys':4,'copy':3,'menus':3,'menu':4,'windows':3}
        if words[1] not in counts or len(words)!=counts[words[1]]: return False
        if any(c in command for c in (';','|','`','$','\n','>','<','&')): return False
        if words[1]=='keys' and not re.fullmatch(r'[0-9+*=/(). −-]+',words[3]): return False
        if words[1]=='key' and words[3] not in ('53','36','51'): return False
        return True

    def finished(self, observations):
        cleared=False
        typed=''
        for row in observations:
            if row.get('exit_code')!=0: return False
            try: parts=shlex.split(row['command'])
            except ValueError: return False
            if parts[:2]==['skycom','tool']:parts=parts[2:]
            if parts==['ax','key','Calculator','53'] and 'Calculator display (independent AX): 0' in row.get('output','').splitlines():
                cleared=True;typed=''
            elif parts[:3]==['ax','keys','Calculator'] and len(parts)==4:
                if not cleared:return False
                typed+=parts[3].replace(' ','')
        return cleared and typed.rstrip('=')==self.expression and self.verify()['passed']

    def verify(self):
        try:
            actual=read_display()
            return {'passed':Decimal(actual)==Decimal(self.expected),'actual':actual,'expected':self.expected,'source':'Calculator.window.display.AXValue'}
        except (ValueError,OSError,subprocess.TimeoutExpired,InvalidOperation) as exc:
            return {'passed':False,'actual':None,'expected':self.expected,'source':'Calculator.window.display.AXValue','error':str(exc)}


def contract_for(task):
    if not re.search(r'\bcalculator\b',task,re.I): return None
    if re.search(r'\b(gmail|email|browser|website|save|download|file|password|paste)\b',task,re.I): return None
    matches=re.findall(r'(?<![\d.])(\d{1,6}(?:\.\d{1,3})?)\s*([+*−-])\s*(\d{1,6}(?:\.\d{1,3})?)(?![\d.])',task)
    if len(matches)!=1: return None
    left,op,right=matches[0]
    return Contract(left,op.replace('−','-'),right)


def retain(cfg, receipt, passed):
    """Benchmark-only feedback: never promote a model's unsupported DONE claim."""
    path=memory_path(cfg);path.parent.mkdir(parents=True,exist_ok=True)
    try: row=json.loads(path.read_text())
    except (OSError,ValueError): row={}
    if row.get('version')!=VERSION: row={'version':VERSION,'verified_passes':0,'consecutive_failures':0,'history':[]}
    if passed:
        row['verified_passes']+=1;row['consecutive_failures']=0
    else: row['consecutive_failures']+=1
    row['history'].append({'receipt':receipt,'passed':passed,'at':time.time()})
    row['history']=row['history'][-100:]
    row['strategy']=STRATEGY
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(row,indent=2));temp.chmod(0o600);temp.replace(path)
    return {'verified_passes':row['verified_passes'],'consecutive_failures':row['consecutive_failures'],'eligible':row['verified_passes']>=2 and row['consecutive_failures']<2}
