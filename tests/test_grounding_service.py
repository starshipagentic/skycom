import base64
from http.server import HTTPServer
import importlib.util
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock
import urllib.error
import urllib.request

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
from grounding_server import decode_request,handler


@unittest.skipUnless(importlib.util.find_spec('PIL'),'optional Pillow dependency unavailable')
class GroundingServiceTests(unittest.TestCase):
    def setUp(self):
        png=(Path(__file__).resolve().parents[1]/'evidence/grounding-fixtures-v1/layout-0.png').read_bytes()
        self.body={'capture_id':'sample','instruction':'Click search','image_base64':base64.b64encode(png).decode()}
        self.model=Mock();self.model.predict.return_value={'response':'<tool_call>{"name":"computer_use","arguments":{"action":"left_click","coordinate":[130,375]}}</tool_call>','seconds':1}
        self.server=HTTPServer(('127.0.0.1',0),handler(self.model))
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join()
    def request(self,body,headers=None):
        req=urllib.request.Request(f'http://127.0.0.1:{self.server.server_port}/ground',data=json.dumps(body).encode(),headers=headers or {'Content-Type':'application/json'})
        with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
    def test_response_binds_capture_and_image_and_maps_coordinates(self):
        result=self.request(self.body)
        self.assertEqual(result['capture_id'],'sample');self.assertEqual([result['x'],result['y']],[130,262.5])
        self.assertEqual([result['width'],result['height']],[1000,700]);self.assertEqual(len(result['sha256']),64)
        self.model.predict.assert_called_once()
    def test_bad_images_and_extra_fields_never_reach_model(self):
        for body in [dict(self.body,image_base64='bad!'),dict(self.body,command='click'),dict(self.body,instruction='')]:
            with self.assertRaises(urllib.error.HTTPError) as error:self.request(body)
            self.assertEqual(error.exception.code,400)
        self.model.predict.assert_not_called()
    def test_browser_origin_cannot_trigger_model(self):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(self.body,{'Content-Type':'application/json','Origin':'https://example.org'})
        self.assertEqual(error.exception.code,403);self.model.predict.assert_not_called()
    def test_invalid_prediction_returns_error_not_coordinates(self):
        self.model.predict.return_value={'response':'not a tool call','seconds':1}
        with self.assertRaises(urllib.error.HTTPError) as error:self.request(self.body)
        self.assertEqual(error.exception.code,503)

    def test_refusal_returns_no_executable_coordinates(self):
        self.model.predict.return_value={'response':'<tool_call>{"name":"computer_use","arguments":{"action":"refusal","coordinate":[500,500]}}</tool_call>','seconds':1}
        result=self.request(self.body)
        self.assertFalse(result['found']);self.assertNotIn('x',result);self.assertNotIn('y',result)
