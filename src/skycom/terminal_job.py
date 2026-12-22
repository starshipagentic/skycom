"""Runs inside a newly bound terminal. Writes process/exit evidence, not a model verdict."""
import json,os,subprocess,sys,time,shutil,pty
from pathlib import Path

def write(path,data):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data));tmp.chmod(0o600);tmp.replace(path)
def main():
    job=Path(sys.argv[1]);request=json.loads(job.read_text());out=job.with_name('job-result.json')
    result={'job_id':request['job_id'],'cwd':str(Path.cwd().resolve()),'terminal':os.isatty(0),'tty':os.ttyname(0) if os.isatty(0) else None,'runner_pid':os.getpid(),'state':'starting'}
    try:
        argv=request['plan']['argv']
        if argv:
            resolved=shutil.which(argv[0])
            result['resolved_executable']=str(Path(resolved).resolve()) if resolved else None
            if request.get('capture_output'):
                # A child PTY preserves terminal behavior while teeing finite
                # benchmark output to the real app and a private evidence file.
                if request['plan'].get('completion')!='exit_zero':raise ValueError('Output capture is for finite tasks only')
                captured=bytearray();truncated=False
                def read(fd):
                    nonlocal truncated
                    data=os.read(fd,4096)
                    remaining=max(0,65536-len(captured));captured.extend(data[:remaining])
                    if len(data)>remaining:truncated=True
                    return data
                status=pty.spawn(argv,master_read=read)
                code=os.waitstatus_to_exitcode(status)
                result.update(captured_output=captured.decode('utf-8',errors='replace'),output_truncated=truncated,output_transport='child PTY mirrored to destination terminal')
            else:
                child=subprocess.Popen(argv)
                result.update(state='running',pid=child.pid,argv=argv,started=time.time());write(out,result)
                code=child.wait()
        else:code=0
        result.update(state='exited',exit_code=code,finished=time.time())
    except Exception as exc:result.update(state='failed',reason=str(exc))
    write(out,result)
if __name__=='__main__':main()
