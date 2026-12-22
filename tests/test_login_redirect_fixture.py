import unittest
from bench.login_fixture import LoginFixture


class RedirectFixtureTests(unittest.TestCase):
    def test_real_redirect_chain_and_account_form(self):
        from playwright.sync_api import sync_playwright
        with LoginFixture('redirect-chain') as fixture, sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page(ignore_https_errors=True)
                page.goto(fixture.origin+'/login')
                page.get_by_label('Password').fill(fixture.password)
                page.get_by_role('button',name='Login').click()
                self.assertEqual(page.url,fixture.origin+'/landing')
                page.get_by_role('button',name='View account').click()
                self.assertEqual(page.url,fixture.origin+'/account')
                self.assertEqual(page.locator('h1').inner_text(),'Signed in: fixture-user')
                self.assertEqual(fixture.events[-1],{'event':'account_read','authenticated':True})
                self.assertTrue(any(e['event']=='redirect_hop' for e in fixture.events))
            finally:browser.close()
