"""Real POSIX terminal execution checks; these are not native-app benchmark passes."""
import json,os,pty,select,subprocess,sys,tempfile,time,unittest
from pathlib import Path
RUNNER=Path(__file__).resolve().parents[1]/'src/skycom/terminal_job.py'

class TerminalJobTests(unittest.TestCase):
 def run_job(self,argv,capture=False):
  with tempfile.TemporaryDirectory(prefix='skycom shell space ') as folder:
   root=Path(folder).resolve();job=root/'job.json'
   job.write_text(json.dumps({'job_id':'test-job','plan':{'argv':argv,'completion':'exit_zero'},'capture_output':capture}))
   master,slave=pty.openpty()
   try:
    process=subprocess.Popen([sys.executable,str(RUNNER),str(job)],cwd=root,stdin=slave,stdout=slave,stderr=slave)
    output=b'';deadline=time.monotonic()+8
    while time.monotonic()<deadline:
     ready,_,_=select.select([master],[],[],.1)
     if ready:output+=os.read(master,4096)
     elif process.poll() is not None:break
    process.wait(timeout=1)
    result=json.loads((root/'job-result.json').read_text())
    self.assertTrue(result['terminal']);self.assertEqual(result['cwd'],str(root))
    self.assertEqual(result['job_id'],'test-job')
    return result,output.decode()
   finally:
    os.close(master)
    if slave is not None:os.close(slave)
 def test_literal_argument_not_shell_evaluated(self):
  value='hello world; $(printf WRONG)'
  result,output=self.run_job(['/usr/bin/printf','%s',value])
  self.assertEqual(result['exit_code'],0);self.assertIn(value,output)
  self.assertEqual(result['resolved_executable'],str(Path('/usr/bin/printf').resolve()))
 def test_explicit_bash_pipeline_really_runs(self):
  result,output=self.run_job(['/bin/bash','-lc',"printf 'alpha\\nbeta\\n' | /usr/bin/wc -l"])
  self.assertEqual(result['exit_code'],0);self.assertEqual(output.strip(),'2')
 def test_nonzero_is_preserved(self):
  result,_=self.run_job(['/bin/bash','-lc','exit 7'])
  self.assertEqual(result['state'],'exited');self.assertEqual(result['exit_code'],7)
 def test_missing_program_is_failure(self):
  result,_=self.run_job(['/nonexistent/skycom-test-command'])
  self.assertEqual(result['state'],'failed')
 def test_capture_keeps_child_terminal_and_mirrors_output(self):
  result,output=self.run_job([sys.executable,'-c','import os; print("terminal:",os.isatty(0),os.isatty(1)); print(17*23)'],capture=True)
  self.assertEqual(result['exit_code'],0)
  self.assertIn('terminal: True True',result['captured_output'])
  self.assertIn('391',output)
  self.assertIn('391',result['captured_output'])
  self.assertFalse(result['output_truncated'])
