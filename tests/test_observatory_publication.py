import importlib.util,json,os,tempfile,threading,unittest
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
class PublicationTests(unittest.TestCase):
 def test_authenticated_atomic_update_and_heartbeat(self):
  with tempfile.TemporaryDirectory() as tmp:
   os.environ['DATA_DIR']=tmp;os.environ['PUBLISH_TOKEN']='unit-test-only'
   spec=importlib.util.spec_from_file_location('public_server',Path(__file__).resolve().parents[1]/'sites/skycom-observatory/service/server.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
   server=ThreadingHTTPServer(('127.0.0.1',0),m.Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start();url='http://127.0.0.1:'+str(server.server_port)
   data=json.loads((m.BASE/'data/stats.json').read_text())
   def post(value,token='unit-test-only'):
    return urlopen(Request(url+'/api/publish',data=json.dumps(value).encode(),headers={'Authorization':'Bearer '+token},method='POST'))
   try:
    with self.assertRaises(HTTPError) as e:post({},'wrong')
    self.assertEqual(e.exception.code,401);self.assertFalse((Path(tmp)/'stats.json').exists())
    with post(data) as r:self.assertEqual(r.status,200)
    with urlopen(url+'/data/stats.json') as r:self.assertEqual(json.load(r)['revision'],data['revision'])
    before=(Path(tmp)/'stats.json').read_bytes()
    bad=dict(data);bad['campaigns']=[{'password':'must-never-be-published'}]
    with self.assertRaises(HTTPError) as e:post(bad)
    self.assertEqual(e.exception.code,400);self.assertEqual(before,(Path(tmp)/'stats.json').read_bytes())
    with post({'heartbeat':True,'revision':data['revision']}) as r:self.assertEqual(r.status,200)
    with self.assertRaises(HTTPError) as e:post({'heartbeat':True,'revision':'f'*64})
    self.assertEqual(e.exception.code,409)
    with urlopen(url+'/api/status') as r:self.assertEqual(json.load(r)['state'],'connected')
   finally:server.shutdown();server.server_close();thread.join();os.environ.pop('PUBLISH_TOKEN');os.environ.pop('DATA_DIR')
if __name__=='__main__':unittest.main()
