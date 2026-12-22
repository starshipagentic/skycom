import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from http.server import ThreadingHTTPServer
from skycom.observatory import project_report, evidence, handler, mfa_evidence, durable_evidence


class ObservatoryTests(unittest.TestCase):
    def test_projection_excludes_private_payloads_and_runtime(self):
        raw={'run':'test','attempts':[{'model':'example','status':'passed',
             'password_masked':'private-mask','password':'private-secret',
             'runtime':{'token':'private-token'},'events':[{'text':'private-mail'}],
             'error':'private-path','password_lookup_verified':True}]}
        projected=project_report(raw)
        self.assertNotIn('private-',json.dumps(projected))
        self.assertTrue(projected['attempts'][0]['password_lookup_verified'])

    def test_mfa_error_overrides_premature_success_and_omits_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'mfa-enrollment-jev-v1'/'trial';folder.mkdir(parents=True)
            (folder/'result.json').write_text(json.dumps({'verified':True,'error_type':'RuntimeError','password':'private-value','decisions':[{'secret':'private-value'}]}))
            result=mfa_evidence(root)
            self.assertFalse(result[0]['verified'])
            self.assertNotIn('private-value',json.dumps(result))

    def test_durable_projection_omits_private_task_and_preserves_timing_scope(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/'procedure-durable-v1';folder.mkdir()
            raw={'model':'example','complete':True,'trials':[{'passed':False,
                 'goal':'private-goal','task_id':'private-id','selected':None,
                 'dispatches':0,'selections':1,'stats':{'operations':[
                    {'category':'model','seconds':0.4,'response':'private-response'}]}}]}
            (folder/'report.json').write_text(json.dumps(raw))
            result=durable_evidence(root)
            self.assertNotIn('private-',json.dumps(result))
            self.assertFalse(result['trials'][0]['passed'])
            self.assertEqual(result['trials'][0]['decision_seconds'],0.4)
            self.assertIsNone(result['trials'][0]['execution_seconds'])

    def test_draft_projection_omits_private_parameters_and_requires_all_checks(self):
        from skycom.observatory import gmail_draft_evidence
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            raw={'verified':True,'checks':dict.fromkeys(['account_verified','saved_content_verified','recipient_empty','composer_closed','draft_left_unsent','restored'],True),'parameters':{'body':'private-body','account':'private-account'},'seconds':4.6}
            (root/'gmail-draft-procedure-v1.json').write_text(json.dumps(raw))
            result=gmail_draft_evidence(root)
            self.assertTrue(result['verified']);self.assertNotIn('private-',json.dumps(result))
            raw['checks']['restored']=False
            (root/'gmail-draft-procedure-v1.json').write_text(json.dumps(raw))
            self.assertFalse(gmail_draft_evidence(root)['verified'])

    def test_missing_reports_are_explicit(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=evidence(Path(tmp))
        self.assertEqual(result['runs'],[])
        from skycom.observatory import FEATURED
        self.assertEqual(result['unavailable'],FEATURED)

    def test_http_allowlist_and_host_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'private-bindings.json').write_text('secret')
            server=ThreadingHTTPServer(('127.0.0.1',0),handler(root))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            base='http://127.0.0.1:'+str(server.server_port)
            try:
                with urlopen(base+'/api/evidence') as response:
                    self.assertEqual(response.status,200)
                    self.assertIn("frame-ancestors 'none'",response.headers['Content-Security-Policy'])
                for path in ('/private-bindings.json','/../private-bindings.json','/source/skycom'):
                    with self.assertRaises(HTTPError) as error:urlopen(base+path)
                    self.assertEqual(error.exception.code,404)
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(base+'/',headers={'Host':'untrusted.example'}))
                self.assertEqual(error.exception.code,403)
            finally:server.shutdown();server.server_close();thread.join()

if __name__=='__main__':unittest.main()
