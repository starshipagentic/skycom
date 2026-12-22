import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from bench.login_fixture import LoginFixture
from skycom.browser import request


class PrivateFillCLI(unittest.TestCase):
    def test_prepare_and_fill_preserve_fields_without_submission(self):
        with tempfile.TemporaryDirectory(prefix='private-cli-') as directory, LoginFixture() as fixture:
            socket=Path(directory)/'browser.sock'
            env=dict(os.environ,SKYCOM_BROWSER_SOCKET=str(socket))
            server=subprocess.Popen([sys.executable,'-c','import sys;from skycom.browser import serve;serve(sys.argv[1],context_options={"ignore_https_errors":True})',str(socket)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                deadline=time.monotonic()+20
                while True:
                    try:
                        if request(['status'],socket,timeout=1).get('ok'):break
                    except (OSError,ValueError):pass
                    self.assertIsNone(server.poll())
                    self.assertLess(time.monotonic(),deadline);time.sleep(.05)
                self.assertTrue(request(['navigate',fixture.origin+'/login'],socket)['ok'])
                base=[sys.executable,'-m','skycom','private-fill','--browser-tab','1','--origin',fixture.origin]
                prepared=subprocess.run(base+['--prepare'],env=env,capture_output=True,text=True,timeout=15)
                self.assertEqual(prepared.returncode,0,prepared.stderr)
                payload=json.loads(prepared.stdout)
                self.assertIn('private-fill --browser-tab 1',payload['next_command'])
                self.assertNotIn('skycom do',payload['next_command'])
                self.assertEqual(fixture.events,[])
                wrong=base.copy();wrong[-1]='https://wrong.example.test'
                denied=subprocess.run(wrong+['--prepare'],env=env,capture_output=True,text=True,timeout=15)
                self.assertNotEqual(denied.returncode,0)
                self.assertNotIn('next_command',denied.stdout)
                ambiguous=subprocess.run(base+['--field-label','Missing password','--prepare'],env=env,capture_output=True,text=True,timeout=15)
                self.assertNotEqual(ambiguous.returncode,0)
                self.assertEqual(fixture.events,[])
                reader,writer=os.pipe();os.write(writer,fixture.password.encode());os.close(writer)
                try:filled=subprocess.run(base+['--input-fd',str(reader)],env=env,pass_fds=(reader,),capture_output=True,text=True,timeout=15)
                finally:os.close(reader)
                self.assertEqual(filled.returncode,0,filled.stderr)
                self.assertEqual(json.loads(filled.stdout),{'filled':True,'submitted':False})
                self.assertNotIn(fixture.password,filled.stdout+filled.stderr)
                self.assertEqual(fixture.events,[])
                session=request(['status'],socket)['result']['session_id']
                observed=request(['structured',session,'1',fixture.origin,'observe','null'],socket)['result']
                self.assertTrue(next(a for a in observed['actions'] if a.get('type')=='password')['filled'])
                for field,value in [('username','fixture-user'),('company','fixture-company')]:
                    check={'kind':'browser','url':fixture.origin+'/login','selector':'input[name='+field+']','value':value}
                    result=request(['structured',session,'1',fixture.origin,'verify',json.dumps(check)],socket)
                    self.assertTrue(result['ok'],result)
            finally:
                try:request(['stop'],socket,timeout=5)
                except (OSError,ValueError):pass
                try:server.wait(timeout=10)
                except subprocess.TimeoutExpired:server.terminate();server.wait(timeout=10)
