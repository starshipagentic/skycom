import io
import json
from pathlib import Path
import threading
import time
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from skycom import menu


class MenuTest(unittest.TestCase):
    def test_session_protection_and_cli_dispatch(self):
        opened=[]
        original=menu.ThreadingHTTPServer.serve_forever
        calls=[]
        class Process:
            stdout=io.StringIO('Fixture result: completed\n')
            def wait(self): return 0
        def popen(argv, **kwargs):
            calls.append((argv,kwargs))
            return Process()
        def exercise(server):
            thread=threading.Thread(target=original,args=(server,),daemon=True)
            thread.start()
            try:
                base,token=opened[0].split('/#')
                def request(path, data=None, headers=None):
                    return urlopen(Request(base+path,data=data,headers=headers or {}))
                for headers in ({},{'X-Skycom-Token':token,'Origin':'https://foreign.test'}, {'X-Skycom-Token':token,'Host':'foreign.test'}):
                    with self.assertRaises(HTTPError) as error:
                        request('/run',b'{"task":"fixture"}',headers)
                    self.assertEqual(error.exception.code,403)
                headers={'X-Skycom-Token':token}
                self.assertEqual(request('/run',b'{"task":"fixture task"}',headers).status,202)
                for _ in range(100):
                    state=json.load(request('/state',headers=headers))
                    if not state['running']: break
                    time.sleep(.01)
                self.assertEqual(state['exit_code'],0)
                self.assertIn('Fixture result',state['output'])
                self.assertEqual(calls[0][0], [menu.sys.executable,'-m','skycom','do','--','fixture task'])
                self.assertEqual(calls[0][1]['env']['SKYCOM_CONFIG'],'/test/profile.toml')
                self.assertNotIn('shell',calls[0][1])
            finally:
                server.shutdown()
                thread.join()
        with patch.object(menu.webbrowser,'open',side_effect=opened.append), patch.object(menu.subprocess,'Popen',side_effect=popen), patch.object(menu.ThreadingHTTPServer,'serve_forever',exercise):
            self.assertEqual(menu.serve(Path('/test/profile.toml')),0)
