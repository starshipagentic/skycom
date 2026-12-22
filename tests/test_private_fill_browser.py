"""Real isolated Chromium tests; no personal Chrome session or credentials."""
import unittest
from skycom.private_fill import fill_script


class PrivateFillBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch(headless=True)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.page.route('https://login.example.test/**', lambda route: route.fulfill(body='''
        <form><input name="company" value="test-company"><input name="username" value="test-user">
        <input type="password" data-rbref="r3"><button>Login</button></form>''', content_type='text/html'))
        self.page.goto('https://login.example.test/login')

    def tearDown(self):
        self.context.close()

    def test_fills_only_password_with_special_characters(self):
        secret = 'fixture-only-"\\<>&'
        result = self.page.evaluate(fill_script('https://login.example.test','r3',secret))
        self.assertEqual(result,'filled')
        self.assertEqual(self.page.locator('[name=company]').input_value(),'test-company')
        self.assertEqual(self.page.locator('[name=username]').input_value(),'test-user')
        self.assertEqual(self.page.locator('[type=password]').input_value(),secret)
        self.assertNotIn(secret,result)
        self.assertTrue(self.page.url.endswith('/login'))

    def test_wrong_origin_does_not_fill(self):
        self.assertEqual(self.page.evaluate(fill_script('https://wrong.example.test','r3','synthetic')), 'origin_mismatch')
        self.assertEqual(self.page.locator('[type=password]').input_value(),'')

    def test_browser_normalization_is_not_reported_as_exact_fill(self):
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r3','line1\nline2')), 'fill_not_retained')

    def test_ref_must_be_password(self):
        self.page.locator('[name=username]').evaluate('(e)=>e.dataset.rbref="r4"')
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r4','synthetic')), 'field_not_writable_password')
        self.assertEqual(self.page.locator('[name=username]').input_value(),'test-user')

    def test_page_handler_changing_username_is_not_success(self):
        self.page.evaluate('document.querySelector("[type=password]").addEventListener("input",()=>document.querySelector("[name=username]").value="changed")')
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r3','synthetic')), 'other_fields_changed')

    def test_ambiguous_reference_does_not_fill(self):
        self.page.locator('[name=username]').evaluate('(e)=>e.dataset.rbref="r3"')
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r3','synthetic')), 'field_missing_or_ambiguous')
        self.assertEqual(self.page.locator('[type=password]').input_value(),'')

    def login_fixture(self):
        from urllib.parse import parse_qs
        self.page.locator('form').evaluate('(e)=>{e.action="/session";e.method="post";}')
        self.page.locator('[type=password]').evaluate('(e)=>e.name="password"')
        self.page.route('https://login.example.test/account', lambda route: route.fulfill(body='<h1>Signed in: test-user</h1>', content_type='text/html'))
        def submit(route):
            data = parse_qs(route.request.post_data or '')
            if data == {'username':['test-user'],'company':['test-company'],'password':['synthetic-valid']}:
                route.fulfill(status=200,content_type='text/html',body='<script>location.replace("/account")</script>')
            else:
                route.fulfill(status=401,body='<h1>Login rejected</h1>',content_type='text/html')
        self.page.route('https://login.example.test/session', submit)

    def test_real_submit_and_client_redirect_with_preserved_fields(self):
        self.login_fixture()
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r3','synthetic-valid')), 'filled')
        self.page.get_by_role('button',name='Login').click()
        self.page.wait_for_url('https://login.example.test/account')
        self.assertEqual(self.page.get_by_role('heading').inner_text(),'Signed in: test-user')

    def test_fill_success_does_not_mean_login_success(self):
        self.login_fixture()
        self.assertEqual(self.page.evaluate(fill_script('https://login.example.test','r3','synthetic-wrong')), 'filled')
        self.page.get_by_role('button',name='Login').click()
        self.page.wait_for_url('https://login.example.test/session')
        self.assertEqual(self.page.get_by_role('heading').inner_text(),'Login rejected')
