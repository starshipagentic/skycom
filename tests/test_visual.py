import struct
import io
import json
import unittest
from unittest.mock import Mock,patch
from skycom import visual


class VisualTests(unittest.TestCase):
    def page(self):
        page=Mock();page.url='https://fixture.test'
        page.screenshot.return_value=b'0123456789012345'+struct.pack('>II',1000,700)+b'pixels'
        return page

    def test_one_use_after_valid_capture(self):
        page=self.page();shot=visual.capture(page)
        proposal={'capture_id':shot['id'],'x':800,'y':200}
        visual.click(page,proposal)
        page.mouse.click.assert_called_once_with(800,200)
        with self.assertRaises(ValueError):visual.click(page,proposal)

    def test_changed_page_or_url_never_dispatches(self):
        for change in ('image','url'):
            page=self.page();shot=visual.capture(page)
            if change=='image':page.screenshot.return_value+=b'changed'
            else:page.url+='?changed'
            with self.assertRaises(ValueError):visual.click(page,{'capture_id':shot['id'],'x':20,'y':20})
            page.mouse.click.assert_not_called()

    def test_invalid_and_superseded_coordinates(self):
        page=self.page();shot=visual.capture(page)
        for x,y in [(1000,1),(1,700),(-1,0),(True,0),(float('nan'),0)]:
            with self.assertRaises(ValueError):visual.click(page,{'capture_id':shot['id'],'x':x,'y':y})
        visual.capture(page)
        with self.assertRaises(ValueError):visual.click(page,{'capture_id':shot['id'],'x':1,'y':1})
        page.mouse.click.assert_not_called()

    def test_dispatch_exception_still_consumes_proposal(self):
        page=self.page();shot=visual.capture(page);page.mouse.click.side_effect=RuntimeError('uncertain')
        proposal={'capture_id':shot['id'],'x':10,'y':10}
        with self.assertRaises(RuntimeError):visual.click(page,proposal)
        with self.assertRaises(ValueError):visual.click(page,proposal)
        self.assertEqual(page.mouse.click.call_count,1)

    def test_bridge_reports_proven_non_dispatch_but_not_mouse_errors(self):
        from skycom.structured_browser import dispatch
        page=self.page();page.evaluate.return_value='https://fixture.test'
        shot=visual.capture(page);proposal={'capture_id':shot['id'],'x':10,'y':10}
        page.screenshot.return_value+=b'changed'
        result=dispatch(page,'https://fixture.test','visual_click',proposal)
        self.assertEqual(result['effect'],'none');self.assertFalse(result['dispatched'])
        page.mouse.click.assert_not_called()
        shot=visual.capture(page);proposal['capture_id']=shot['id'];page.mouse.click.side_effect=RuntimeError('unknown input effect')
        with self.assertRaises(RuntimeError):dispatch(page,'https://fixture.test','visual_click',proposal)

    def test_client_requires_loopback_endpoint(self):
        for value in ['https://api.example.com','http://192.168.1.2:80','http://user:pass@localhost','http://localhost/path']:
            with self.assertRaises(ValueError):visual.endpoint(value)
        self.assertEqual(visual.endpoint('http://127.0.0.1:123/'),'http://127.0.0.1:123')

    def test_client_rejects_wrong_capture_and_invalid_point(self):
        shot=visual.capture(self.page())
        good={'capture_id':shot['id'],'sha256':shot['sha256'],'width':1000,'height':700,'x':100,'y':200,'found':True}
        for response in [dict(good,capture_id='other'),dict(good,sha256='wrong'),dict(good,width=1),dict(good,x=1000),dict(good,y=True),dict(good,found=False)]:
            opener=Mock();opener.open.return_value=io.BytesIO(json.dumps(response).encode())
            with patch.object(visual.urllib.request,'build_opener',return_value=opener):
                with self.assertRaises(ValueError):visual.locate('http://localhost:1',shot,'search')
        opener=Mock();opener.open.return_value=io.BytesIO(json.dumps(good).encode())
        with patch.object(visual.urllib.request,'build_opener',return_value=opener):
            self.assertEqual(visual.locate('http://localhost:1',shot,'search')['x'],100)
