import unittest
from skycom.structured_browser import dispatch, private_dispatch


class BrowserPrivateTests(unittest.TestCase):
    def test_fresh_password_only_and_fixed_error_text(self):
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.route('https://fixture.test/**',lambda route:route.fulfill(content_type='text/html',body='<label>Username<input value="existing"></label><label>Password<input type="password"></label>'))
                page.goto('https://fixture.test/login')
                observation=dispatch(page,'https://fixture.test','observe',None)
                password=next(a for a in observation['actions'] if a.get('type')=='password')
                username=next(a for a in observation['actions'] if a.get('type')!='password')
                proposal={'op':'private_fill','ref':password['ref'],'observation_id':observation['id']}
                result=private_dispatch(page,'https://fixture.test',proposal,'synthetic-only')
                self.assertEqual(result,{'filled':True,'submitted':False})
                self.assertEqual(page.locator('input').first.input_value(),'existing')
                for wrong in (dict(proposal,ref=username['ref']),dict(proposal,observation_id='stale')):
                    with self.assertRaisesRegex(ValueError,'^Private browser fill failed$'):
                        private_dispatch(page,'https://fixture.test',wrong,'never-echo-this')
                with self.assertRaisesRegex(ValueError,'^Private browser fill failed$'):
                    private_dispatch(page,'https://wrong.test',proposal,'never-echo-this')
            finally:browser.close()
