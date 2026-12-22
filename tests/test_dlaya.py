import contextlib
import importlib.util
import io
import json
import os
from types import SimpleNamespace as S
import unittest
from unittest.mock import patch

if importlib.util.find_spec('ApplicationServices'):
    from skycom.lanes import dlaya


@unittest.skipUnless(importlib.util.find_spec('ApplicationServices'), 'optional native extra not installed')
class DesktopDecisionTests(unittest.TestCase):
    def answer(self, operation, target=None, confidence=.9):
        answers = {'operation': {'choice': operation, 'confidence': confidence}}
        if target is not None:
            answers[operation.lower() + '_target'] = {'choice': target}
        return io.BytesIO(json.dumps({'answers': answers}).encode())

    def test_unoffered_and_wrong_operation_targets_are_rejected(self):
        actions = [{'node': 'a', 'kind': 'click', 'label': 'Button'},
                   {'node': 'b', 'kind': 'fill', 'label': 'Input'}]
        for response in [self.answer('SCROLL_DOWN'), self.answer('CLICK', '2'),
                         self.answer('TYPE_TEXT', '1'), self.answer('CLICK', '99'),
                         self.answer('CLICK', '1', float('nan'))]:
            with patch.object(dlaya.urllib.request, 'urlopen', return_value=response), self.assertRaises(ValueError):
                dlaya.decide(actions, 'select')

    def test_wait_cannot_carry_a_speculative_target_into_execution(self):
        response = self.answer('WAIT', '1')
        with patch.object(dlaya.urllib.request, 'urlopen', return_value=response):
            op, _, row, _ = dlaya.decide([{'node':'a','kind':'click','label':'Button'}], 'wait')
        self.assertEqual(op, 'WAIT')
        self.assertIsNone(row)

    def run_main(self, op, label, operations, text=None):
        row = S(label=label, handle='e0', operations=operations)
        args = ['dlaya', 'fixture goal', '--pid', '123']
        if text is not None:
            args += ['--text', text]
        appkit = S(NSRunningApplication=S(runningApplicationWithProcessIdentifier_=lambda _: S(isTerminated=lambda: False)))
        with patch.object(dlaya.sys, 'argv', args), patch.dict(dlaya.sys.modules, {'AppKit': appkit}), \
             patch.dict(os.environ, {}, clear=True), patch.object(dlaya.AS, 'AXIsProcessTrusted', return_value=True), \
             patch.object(dlaya, 'enumerate_app', return_value=([{}], {'e0': object()})), \
             patch.object(dlaya, 'decide', return_value=(op,.9,row,1)), \
             patch.object(dlaya, 'signature', side_effect=['before','after']), \
             patch.object(dlaya, 'attr', return_value=True), patch.object(dlaya.time, 'sleep'), \
             patch.object(dlaya, 'act', return_value=True) as act, \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as result:
            dlaya.main()
        return result.exception.code, act

    def test_guard_defaults_on_without_environment_flag(self):
        code, act = self.run_main('CLICK', 'Erase archive', ['CLICK'])
        self.assertEqual(code, 4)
        act.assert_not_called()

    def test_selected_click_does_not_fill_a_multi_operation_element(self):
        code, act = self.run_main('CLICK', 'Recipient', ['CLICK','TYPE_TEXT'], text='Mira')
        self.assertEqual(code, 0)
        self.assertIsNone(act.call_args.kwargs['fill_text'])

    def test_explicit_empty_text_can_clear_a_field(self):
        code, act = self.run_main('TYPE_TEXT', 'Recipient', ['TYPE_TEXT'], text='')
        self.assertEqual(code, 0)
        self.assertEqual(act.call_args.kwargs['fill_text'], '')
