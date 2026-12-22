"""Execute the packaged Chrome bridge scripts in real Chromium, without Apple Events."""
import importlib.util
import json
import unittest

from skycom.lanes.realbrowse import OBSERVE_JS, CLICK_JS, TYPE_JS


@unittest.skipUnless(importlib.util.find_spec('playwright'), 'optional Playwright is not installed')
class ChromeDOMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def setUp(self):
        self.page = self.browser.new_page()

    def tearDown(self):
        self.page.close()

    def test_insertion_does_not_redirect_reference_to_another_button(self):
        self.page.set_content('<button onclick="window.chosen=\'original\'">Original</button>')
        observation = json.loads(self.page.evaluate(OBSERVE_JS))
        ref = observation['actions'][0]['node']
        self.page.evaluate("html => document.body.insertAdjacentHTML('afterbegin', html)",
                           '<button onclick="window.chosen=\'wrong\'">Inserted</button>')
        self.assertEqual(self.page.evaluate(CLICK_JS % ref), 'CLICKED')
        self.assertEqual(self.page.evaluate('window.chosen'), 'original')

    def test_replaced_element_is_gone_instead_of_reusing_its_position(self):
        self.page.set_content('<input aria-label="Name">')
        observation = json.loads(self.page.evaluate(OBSERVE_JS))
        ref = observation['actions'][0]['node']
        self.page.set_content('<input aria-label="Different field">')
        result = self.page.evaluate(TYPE_JS % (ref, json.dumps('Mira Vale')))
        self.assertEqual(result, 'GONE')
        self.assertEqual(self.page.locator('input').input_value(), '')

    def test_disabled_controls_are_not_offered_or_acted_on_after_discovery(self):
        self.page.set_content('<button disabled>Disabled</button><button onclick="window.chosen=1">Ready</button><input aria-label="Name">')
        observation = json.loads(self.page.evaluate(OBSERVE_JS))
        self.assertEqual(len(observation['actions']), 2)
        button, field = [r['node'] for r in observation['actions']]
        self.page.locator('button').nth(1).evaluate('(el)=>el.disabled=true')
        self.page.locator('input').evaluate('(el)=>el.disabled=true')
        self.assertEqual(self.page.evaluate(CLICK_JS % button), 'BLOCKED')
        self.assertEqual(self.page.evaluate(TYPE_JS % (field, json.dumps('should not type'))), 'BLOCKED')
        self.assertIsNone(self.page.evaluate('window.chosen'))
        self.assertEqual(self.page.locator('input').input_value(), '')

    def run_freeform(self, decision, judge='DONE | verified', extra=(), js=None):
        import contextlib
        import io
        from unittest.mock import patch
        from skycom.lanes import realbrowse as rb
        with patch.object(rb.sys, 'argv', ['realbrowse','--tab','1','--steps','1',*extra,'Click the chosen control']), \
             patch.object(rb, 'judge_config', return_value={}), \
             patch.object(rb, 'agent_chromes_running', return_value=[]), \
             patch.object(rb, 'observe', side_effect=lambda _:json.loads(self.page.evaluate(OBSERVE_JS))), \
             patch.object(rb, 'run_js', side_effect=js or (lambda _,script:self.page.evaluate(script))), \
             patch.object(rb, 'wait_ready', return_value=0), \
             patch.object(rb, 'tabs', return_value=[]), \
             patch.object(rb, 'laya_decide', return_value=decision), \
             patch.object(rb, 'flash', return_value=judge), \
             contextlib.redirect_stdout(io.StringIO()):
            return rb.main()

    @staticmethod
    def choice(op='CLICK', target='1', confidence=.9):
        return {'answers':{'operation':{'choice':op,'confidence':confidence},
                           op.lower()+'_target':{'choice':target}}}

    def test_destructive_labels_and_judge_redirects_never_click_without_opt_in(self):
        for label in ('Delete item','Remove item','Archive item','Unsubscribe','Send message'):
            with self.subTest(label=label):
                self.page.set_content('<button onclick="window.chosen=1">'+label+'</button>')
                with self.assertRaisesRegex(ValueError, 'destructive browser target refused'):
                    self.run_freeform(self.choice())
                self.assertIsNone(self.page.evaluate('window.chosen'))
        self.page.set_content('<button>Inspect</button><button onclick="window.chosen=1">Delete item</button>')
        with self.assertRaisesRegex(ValueError, 'destructive browser target refused'):
            self.run_freeform(self.choice(confidence=.1), judge='INDEX 2')
        self.assertIsNone(self.page.evaluate('window.chosen'))

    def test_allowed_click_and_explicit_destructive_opt_in_execute(self):
        for label, extra in (('Inspect',()),('Delete item',('--allow-destructive',))):
            with self.subTest(label=label):
                self.page.set_content('<button onclick="window.chosen=1">'+label+'</button>')
                self.assertEqual(self.run_freeform(self.choice(), extra=extra),0)
                self.assertEqual(self.page.evaluate('window.chosen'),1)
                self.page.evaluate('delete window.chosen')

    def test_invalid_operation_confidence_or_target_cannot_execute(self):
        self.page.set_content('<button onclick="window.chosen=1">Inspect</button><input aria-label="Name">')
        for choice in (self.choice(op='SELECT'), self.choice(target='999'),
                       self.choice(target='2'), self.choice(confidence=float('nan')),
                       self.choice(confidence=True), {'answers':{}}):
            with self.subTest(choice=choice), self.assertRaisesRegex(ValueError,'invalid browser decision'):
                self.run_freeform(choice)
        self.assertIsNone(self.page.evaluate('window.chosen'))
        with self.assertRaisesRegex(ValueError,'unoffered click target'):
            self.run_freeform(self.choice(confidence=.1), judge='INDEX 2')

    def test_stale_label_with_multiple_replacements_never_picks_first(self):
        self.page.set_content('<button>Inspect</button>')
        calls=[]
        def js(_,script):
            calls.append(script)
            self.page.set_content('<button onclick="window.chosen=1">Inspect</button><button onclick="window.chosen=2">Inspect</button>')
            return 'GONE'
        with self.assertRaisesRegex(ValueError,'no unique replacement'):
            self.run_freeform(self.choice(),js=js)
        self.assertEqual(len(calls),1)
        self.assertIsNone(self.page.evaluate('window.chosen'))
