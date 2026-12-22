"""Live DOM mutations during decision latency must not redirect private input."""
import importlib.util
from types import SimpleNamespace
import unittest
from skycom.browser_journey import step

@unittest.skipUnless(importlib.util.find_spec('playwright'),'requires optional browser extra')
class JourneyRebindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw=sync_playwright().start();cls.browser=cls.pw.chromium.launch()
    @classmethod
    def tearDownClass(cls):cls.browser.close();cls.pw.stop()
    def setUp(self):
        self.page=self.browser.new_page()
        self.page.set_content('<body data-account="owner"><input aria-label="Search mail"></body>')
    def tearDown(self):self.page.close()

    def test_account_change_during_selection_prevents_fill(self):
        def choose(*args,**kwargs):
            self.page.evaluate('document.body.dataset.account="other"');return kwargs['direct']
        with self.assertRaisesRegex(Exception,'precondition changed'):
            step(self.page.evaluate,SimpleNamespace(select=choose),'Search','Search mail','fill','private-query',precondition='document.body.dataset.account==="owner"')
        self.assertEqual(self.page.locator('input').input_value(),'')

    def test_new_ambiguous_target_is_not_clicked_or_filled(self):
        def choose(*args,**kwargs):
            self.page.evaluate('document.body.append(document.querySelector("input").cloneNode())');return kwargs['direct']
        with self.assertRaisesRegex(RuntimeError,'target changed'):
            step(self.page.evaluate,SimpleNamespace(select=choose),'Search','Search mail','fill','private-query')
        self.assertEqual(self.page.locator('input').evaluate_all('(es)=>es.map(e=>e.value)'),['',''])

    def test_replaced_control_rebinds_by_exact_current_label(self):
        def choose(*args,**kwargs):
            self.page.evaluate('document.querySelector("input").outerHTML="<input aria-label=\\\"Search mail\\\" id=new>"');return kwargs['direct']
        step(self.page.evaluate,SimpleNamespace(select=choose),'Search','Search mail','fill','requested-query')
        self.assertEqual(self.page.locator('#new').input_value(),'requested-query')

    def test_recipient_guard_checks_hidden_fields_cc_bcc_and_chips(self):
        from skycom.gmail_draft import recipient_guard
        self.page.set_content('<form><input name="subjectbox"><div><input aria-label="To recipients" style="display:none"></div><input aria-label="Cc recipients"><input aria-label="Bcc recipients"></form>')
        self.assertTrue(self.page.evaluate(recipient_guard()))
        self.page.locator('[aria-label="Cc recipients"]').fill('someone@example.test')
        self.assertFalse(self.page.evaluate(recipient_guard()))
        self.page.locator('[aria-label="Cc recipients"]').fill('')
        self.page.locator('[aria-label="Bcc recipients"]').fill('someone@example.test')
        self.assertFalse(self.page.evaluate(recipient_guard()))
        self.page.locator('[aria-label="Bcc recipients"]').fill('')
        self.page.evaluate("document.querySelector('form').insertAdjacentHTML('beforeend','<span email=person@example.test>chip</span>')")
        self.assertFalse(self.page.evaluate(recipient_guard()))
        self.page.locator('[email]').evaluate('(e)=>e.remove()')
        self.page.evaluate("document.body.insertAdjacentHTML('beforeend','<form><input name=subjectbox><input aria-label=\"To recipients\"></form>')")
        self.assertFalse(self.page.evaluate(recipient_guard()))
