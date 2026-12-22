import contextlib
import io
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from skycom import structured


class CompletionReport(unittest.TestCase):
    def test_only_current_supported_page_quotes_are_reported_once(self):
        def finding(obs,text,state='supported'):
            return {'kind':'finding','finding':{'observation_id':obs,'evidence':text,'state':state}}
        journal=SimpleNamespace(id='test',append=Mock(),events=[
            finding('old','Signed in'),finding('now','Login rejected'),
            finding('now','Login rejected'),finding('now','Invented'),
            finding('now','Other text','unresolved')])
        observations=[{'id':'old','text':'Signed in'}, {'id':'now','text':'Login rejected\nOther text'}]
        with patch.object(structured,'retained_evidence',return_value=observations), patch.object(structured.native_procedures,'ready',return_value=True), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(structured.finish(journal,'observed','Reviewed.'),0)
        reason=journal.append.call_args.kwargs['reason']
        self.assertEqual(reason,'Reviewed. Observed page: "Login rejected"')
