"""Explicit shell integration for same-terminal, finite foreground requests.

The shell consumes only a directory string, never model-generated shell code.
No startup file is changed by importing or installing Skycom.
"""
import json
import os
import shlex
import stat
import subprocess
import sys
import time
import uuid
from pathlib import Path


def initialization(shell):
    if shell not in ('bash','zsh'):
        raise ValueError('shell-init supports bash and zsh')
    executable=shlex.quote(sys.executable)
    return '''skycom() {
  local skycom_result skycom_status skycom_directory
  skycom_result=$(mktemp "${TMPDIR:-/tmp}/skycom-shell.XXXXXXXX") || return 1
  SKYCOM_SHELL_RESULT="$skycom_result" command skycom "$@"
  skycom_status=$?
  if [ "$skycom_status" -eq 0 ] && [ -s "$skycom_result" ]; then
    skycom_directory=$('''+executable+''' -m skycom.terminal_shell "$skycom_result")
    if [ $? -eq 0 ]; then
      if builtin cd -- "$skycom_directory"; then
        '''+executable+''' -m skycom.terminal_shell --ack "$skycom_result" || skycom_status=$?
      else
        skycom_status=$?
      fi
    else
      skycom_status=1
    fi
  fi
  rm -f -- "$skycom_result"
  return "$skycom_status"
}'''


def result_path():
    value=os.environ.get('SKYCOM_SHELL_RESULT')
    if not value:
        raise ValueError('Current-tab directory changes require shell integration: eval "$(skycom shell-init zsh)" (or bash)')
    path=Path(value)
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
        raise ValueError('Shell result must be an owner-only regular file')
    return path


def read_directory(path):
    value=json.loads(Path(path).read_text())
    directory=value.get('directory')
    if not isinstance(directory,str) or not os.path.isabs(directory) or '\n' in directory or '\r' in directory or not Path(directory).is_dir():
        raise ValueError('Invalid shell directory result')
    return directory


def execute_current(plan):
    from skycom.terminal_intent import ROOT,write
    started=time.monotonic();job_id=uuid.uuid4().hex
    root=ROOT/'runs'/job_id;root.mkdir(parents=True,mode=0o700)
    result=dict(job_id=job_id,plan=plan,choose=True,execute=False,complete=False,status='blocked')
    try:
        destination=result_path()
        if not os.isatty(0) or not os.isatty(1):
            raise ValueError('Current terminal requires an attached foreground TTY')
        if os.tcgetpgrp(0)!=os.getpgrp():
            raise ValueError('Skycom must own the terminal foreground process group')
        if plan.get('completion')!='exit_zero' or plan.get('interaction','none')!='none':
            raise ValueError('Current-terminal integration currently supports finite commands only')
        if plan.get('workspace_title') or plan.get('tab_title'):
            raise ValueError('Current-terminal title changes are not yet supported')
        # App identity is checked from the launching shell, not screen focus.
        app=('cmux' if os.environ.get('CMUX_SURFACE_ID') else
             {'ghostty':'ghostty','Apple_Terminal':'terminal'}.get(os.environ.get('TERM_PROGRAM')))
        if app!=plan['app']:
            raise ValueError('Requested current application does not match this terminal environment')
        directory=Path(plan['directory']).resolve()
        if not directory.is_dir() or '\n' in str(directory) or '\r' in str(directory):
            raise ValueError('Current directory must exist and contain no newline')
        job=root/'job.json';write(job,dict(job_id=job_id,plan=plan))
        runner=Path(__file__).with_name('terminal_job.py')
        result['binding']=dict(app=app,tty=os.ttyname(0),new_destination=False)
        result['execute']=True
        completed=subprocess.run([sys.executable,str(runner),str(job)],cwd=directory)
        evidence=json.loads((root/'job-result.json').read_text());result['process_evidence']=evidence
        if completed.returncode or evidence.get('exit_code')!=0 or evidence.get('state')!='exited':
            raise ValueError(evidence.get('reason','Command did not exit successfully'))
        if evidence.get('job_id')!=job_id or evidence.get('tty')!=os.ttyname(0) or evidence.get('cwd')!=str(directory):
            raise ValueError('Current-terminal identity/cwd verification failed')
        # A successful command is proven now. Parent cwd is applied afterward
        # by the wrapper; do not claim it has already happened in this receipt.
        destination.write_text(json.dumps(dict(directory=str(directory),receipt=str(root/'result.json'))))
        result.update(complete=False,status='awaiting_shell',verification='command exited 0 on current TTY; parent directory handoff prepared',parent_cwd='pending shell wrapper')
    except Exception as exc:
        result.update(status='failed' if result['execute'] else 'blocked',reason=str(exc))
    result.update(seconds=time.monotonic()-started,receipt=str(root/'result.json'))
    write(Path(result['receipt']),result)
    return result


def acknowledge(path):
    from skycom.terminal_intent import ROOT,write,retain
    directory=read_directory(path)
    if Path.cwd().resolve()!=Path(directory).resolve():
        raise ValueError('Shell did not enter the requested directory')
    receipt=Path(json.loads(Path(path).read_text())['receipt']).resolve()
    receipt.relative_to((ROOT/'runs').resolve())
    result=json.loads(receipt.read_text())
    if result['status']!='awaiting_shell':raise ValueError('No pending shell handoff')
    result.update(complete=True,status='passed',parent_cwd=str(Path.cwd().resolve()),verification='command exited 0 on original TTY and parent shell directory verified')
    write(receipt,result)
    if result.get('selection') and result.get('task'):retain(result['task'],result['selection'],result)
    print('VERIFIED: current terminal command and shell directory '+directory)


if __name__=='__main__':
    if sys.argv[1]=='--ack':acknowledge(sys.argv[2])
    else:print(read_directory(sys.argv[1]))
