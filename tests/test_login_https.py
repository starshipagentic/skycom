import unittest
from bench.login_fixture import LoginFixture
from skycom.private_fill import fill_script


class LoginHttpsTests(unittest.TestCase):
    def test_real_server_accept_reject_redirect_and_session(self):
        from playwright.sync_api import sync_playwright
        with LoginFixture() as fixture, sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                # Certificate exception belongs to this disposable context only.
                context = browser.new_context(ignore_https_errors=True)
                page = context.new_page()
                page.goto(fixture.origin+'/account')
                self.assertEqual(page.get_by_role('heading').inner_text(),'Not authenticated')
                page.goto(fixture.origin+'/login')
                self.assertEqual(page.evaluate(fill_script(fixture.origin,'r3','synthetic-wrong')),'filled')
                page.get_by_role('button',name='Login').click()
                self.assertEqual(page.get_by_role('heading').inner_text(),'Login rejected')
                page.goto(fixture.origin+'/login')
                self.assertEqual(page.evaluate(fill_script(fixture.origin,'r3',fixture.password)),'filled')
                page.get_by_role('button',name='Login').click()
                page.wait_for_url(fixture.origin+'/account')
                self.assertEqual(page.get_by_role('heading').inner_text(),'Signed in: fixture-user')
                self.assertEqual(fixture.events[-2:],[{'event':'submit','fields_preserved':True,'accepted':True},{'event':'account_read','authenticated':True}])
                self.assertNotIn(fixture.password,str(fixture.events))
                context.close()
            finally:browser.close()
