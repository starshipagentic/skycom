"""Benchmark equivalence, separate from literal argv fidelity and UI execution.

Only a bounded printf format without substitutions has an equivalence oracle.
Other commands require the supplied expected argv; no arbitrary command probe.
"""
import subprocess
from pathlib import Path

def normalized(argv):
    result=list(argv)
    if result:result[0]=Path(result[0]).name
    return result

def equivalent_argv(actual,expected):
    a,b=normalized(actual),normalized(expected)
    if a==b:return True
    if len(a)!=2 or len(b)!=2 or a[0]!='printf' or b[0]!='printf':return False
    if any(len(value)>256 or '%' in value for value in (a[1],b[1])):return False
    def output(value):
        result=subprocess.run(['/usr/bin/printf',value],capture_output=True,timeout=2)
        return (result.returncode,result.stdout,result.stderr)
    return output(a[1])==output(b[1])
