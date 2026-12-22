import contextlib
import io
import shlex
import subprocess
import sys
import time
import unittest
from unittest.mock import patch
from skycom import cli
from skycom.process import excerpt


class BoundedOutputTests(unittest.TestCase):
    def test_large_stdout_and_stderr_keep_both_ends_and_exit_status(self):
        code = ('import os; os.write(1,b"STDOUT START\\n");os.write(2,b"STDERR START\\n");'
                '[(os.write(1,b"x"*65536),os.write(2,b"y"*65536)) for _ in range(1024)];'
                'os.write(1,b"\\nSTDOUT END");os.write(2,b"\\nSTDERR END");raise SystemExit(7)')
        result=cli.execute_command(shlex.join([sys.executable,'-c',code]),timeout=10)
        self.assertEqual(result.returncode,7)
        for text, stream in ((result.stdout,'STDOUT'),(result.stderr,'STDERR')):
            self.assertTrue(text.startswith(stream+' START\n'))
            self.assertTrue(text.endswith(stream+' END'))
            self.assertIn('bytes omitted',text)
            self.assertLess(len(text),66000)

    def test_unicode_and_binary_output_do_not_crash_capture(self):
        value='héllo 世界\n'
        result=cli.execute_command(shlex.join([sys.executable,'-c','import sys;print('+repr(value)+',end="")']))
        self.assertEqual(result.stdout,value)
        result=cli.execute_command(shlex.join([sys.executable,'-c','import os;os.write(1,b"\\xffbinary")']))
        self.assertEqual(result.stdout,'\ufffdbinary')

    def test_continuous_output_cannot_extend_timeout(self):
        code='import os\nwhile True: os.write(1,b"x"*65536);os.write(2,b"y"*65536)'
        start=time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired) as raised:
            cli.execute_command(shlex.join([sys.executable,'-c',code]),timeout=.2)
        self.assertLess(time.monotonic()-start,3)
        self.assertLess(len(raised.exception.output),66000)
        self.assertLess(len(raised.exception.stderr),66000)

    def test_closed_output_does_not_disable_process_timeout(self):
        code='import os,time;os.close(1);os.close(2);time.sleep(30)'
        start=time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            cli.execute_command(shlex.join([sys.executable,'-c',code]),timeout=.2)
        self.assertLess(time.monotonic()-start,3)

    def test_model_receives_tail_of_long_observation(self):
        output='Header\n'+'x'*200000+'\nFinal status: incomplete, save failed'
        prompts=[]
        def answer(cfg,messages):
            prompts.append(messages[-1]['content'])
            return 'RUN: inspect fixture' if len(prompts)==1 else 'FAIL: save failed'
        cfg=dict(cli.DEFAULTS,compute_provider='ollama',compute_model='test')
        with patch.object(cli,'ollama_info',return_value={'up':True}), \
             patch.object(cli,'_chat',side_effect=answer), \
             patch.object(cli,'execute_command',return_value=subprocess.CompletedProcess([],0,output,'')), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('inspect result',cfg=cfg,max_steps=2),1)
        self.assertIn('Final status: incomplete, save failed',prompts[-1])
        self.assertIn('middle omitted',prompts[-1])
        self.assertLessEqual(len(prompts[-1]),16008)
        self.assertEqual(excerpt('small'),'small')
