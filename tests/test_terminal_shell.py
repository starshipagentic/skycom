"""Real shell/PTY integration tests, distinct from native-app/model trials."""
import json,os,pty,select,shlex,sys,tempfile,time,unittest
from pathlib import Path
from skycom.terminal_shell import initialization,read_directory


class ShellIntegrationTests(unittest.TestCase):
    def exercise(self,shell,exit_code=0):
        with tempfile.TemporaryDirectory(prefix='skycom current shell ') as folder:
            root=Path(folder).resolve();target=root/'target with spaces';target.mkdir()
            init=root/'init';init.write_text(initialization(Path(shell).name))
            plan=dict(app='terminal',scope='current',directory=str(target),argv=['/bin/sh','-c',f'printf ACTUAL_COMMAND; exit {exit_code}'],completion='exit_zero',interaction='none')
            program=root/'skycom'
            program.write_text('#!'+sys.executable+'\nfrom skycom.terminal_shell import execute_current\nimport json\nr=execute_current(json.loads('+repr(json.dumps(plan))+'))\nprint(r["receipt"])\nraise SystemExit(0 if r["status"]=="awaiting_shell" else 1)\n')
            program.chmod(0o700)
            script='source '+shlex.quote(str(init))+'\nskycom\nrc=$?\nprintf "\\nSHELL_RC:%s\\nSHELL_CWD:%s\\n" "$rc" "$PWD"\n'
            pid,fd=pty.fork()
            if pid==0:
                os.chdir(root);os.environ['PATH']=str(root)+':'+os.environ['PATH']
                os.environ['TERM_PROGRAM']='Apple_Terminal';os.environ.pop('CMUX_SURFACE_ID',None)
                os.execv(shell,[shell,'-f','-c',script])
            output=b'';deadline=time.monotonic()+15
            try:
                while time.monotonic()<deadline:
                    ready,_,_=select.select([fd],[],[],.1)
                    if ready:
                        try:data=os.read(fd,8192)
                        except OSError:break
                        if not data:break
                        output+=data
                else:
                    os.kill(pid,9);self.fail('Shell integration timed out')
            finally:
                os.close(fd);os.waitpid(pid,0)
            text=output.decode()
            self.assertIn('ACTUAL_COMMAND',text)
            self.assertIn('SHELL_RC:'+('0' if exit_code==0 else '1'),text)
            self.assertIn('SHELL_CWD:'+str(target if exit_code==0 else root),text)
            if exit_code==0:self.assertIn('VERIFIED: current terminal',text)

    def test_zsh_parent_directory_changes(self):self.exercise('/bin/zsh')
    def test_bash_parent_directory_changes(self):self.exercise('/bin/bash')
    def test_failed_command_preserves_parent_directory(self):self.exercise('/bin/zsh',7)
    def test_unsupported_shell(self):
        with self.assertRaises(ValueError):initialization('fish')
    def test_directory_result_is_data_not_code(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);target=root/'$(touch NEVER); literal';target.mkdir()
            result=root/'result';result.write_text(json.dumps(dict(directory=str(target))))
            self.assertEqual(read_directory(result),str(target))
            self.assertFalse((root/'NEVER').exists())
