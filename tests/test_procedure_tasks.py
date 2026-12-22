import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom import procedure_tasks as tasks
from skycom.procedures import CATALOG, execute
from skycom.tasks import read


class DurableProcedureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.env = patch.dict(os.environ, SKYCOM_STATE_DIR=str(self.root))
        self.env.start(); self.addCleanup(self.env.stop)
        self.key = 'keychain-disposable-roundtrip-v1'
        self.recipe = CATALOG[self.key]
        self.facts = dict.fromkeys(self.recipe['requires'], True)
        self.checks = dict.fromkeys(self.recipe['success'], True)

    def task_id(self):
        return next((self.root/'tasks').iterdir()).name

    def test_unpromoted_execution_never_dispatches(self):
        with patch('skycom.procedure_promotion.status',return_value={'promoted':False}),patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(tasks.start(self.key,self.facts,receipt_root=self.root/'receipts',promoted_only=True),2)
            action.assert_not_called()
        self.assertFalse(any(e['kind']=='procedure_dispatch' for e in read(self.task_id())))

    def test_promoted_dispatch_is_linked_and_resume_does_not_need_new_action(self):
        with patch('skycom.procedure_promotion.status',return_value={'promoted':True,'promotion_id':'release'}),patch('skycom.native_keychain.roundtrip',return_value=self.checks) as action:
            self.assertEqual(tasks.start(self.key,self.facts,receipt_root=self.root/'receipts',promoted_only=True),0)
            self.assertEqual(action.call_count,1)
        with patch('skycom.procedure_promotion.status',return_value={'promoted':False}),patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(tasks.resume(self.task_id()),0);action.assert_not_called()
        self.assertTrue(any(e['kind']=='procedure_promotion_checked' for e in read(self.task_id())))

    def test_success_and_resume_never_repeat(self):
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            self.assertEqual(tasks.start(self.key, self.facts, receipt_root=self.root/'receipts'), 0)
            self.assertEqual(tasks.resume(self.task_id()), 0)
            self.assertEqual(action.call_count, 1)
        self.assertTrue(any(e['kind']=='procedure_recovered' for e in read(self.task_id())))

    def test_lost_task_ack_recovers_adapter_receipt(self):
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            tasks.start(self.key, self.facts, receipt_root=self.root/'receipts')
            path = self.root/'tasks'/self.task_id()/'events.jsonl'
            events = read(self.task_id())
            cut = next(e['seq'] for e in events if e['kind']=='operation_finished')
            path.write_text(''.join(json.dumps(e)+'\n' for e in events[:cut]))
            self.assertEqual(tasks.resume(self.task_id()), 0)
            self.assertEqual(action.call_count, 1)

    def test_interrupted_adapter_never_replays(self):
        with patch('skycom.native_keychain.roundtrip', side_effect=KeyboardInterrupt) as action:
            with self.assertRaises(KeyboardInterrupt):
                tasks.start(self.key, self.facts, receipt_root=self.root/'receipts')
            self.assertEqual(tasks.resume(self.task_id()), 2)
            self.assertEqual(action.call_count, 1)

    def test_missing_receipt_cannot_be_inferred_from_completed_task(self):
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            tasks.start(self.key, self.facts, receipt_root=self.root/'receipts')
            next((self.root/'receipts').glob('*.json')).unlink()
            self.assertEqual(tasks.resume(self.task_id()), 2)
            self.assertEqual(action.call_count, 1)

    def test_mismatched_receipt_is_rejected(self):
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            tasks.start(self.key, self.facts, receipt_root=self.root/'receipts')
            path = next((self.root/'receipts').glob('*.json'))
            receipt = json.loads(path.read_text()); receipt['source_fingerprint']='wrong'
            path.write_text(json.dumps(receipt))
            self.assertEqual(tasks.resume(self.task_id()), 2)
            self.assertEqual(action.call_count, 1)

    def test_duplicate_receipt_id_cannot_overwrite(self):
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            execute(self.recipe, self.facts, root=self.root/'receipts', receipt_id='a'*32)
            with self.assertRaises(FileExistsError):
                execute(self.recipe, self.facts, root=self.root/'receipts', receipt_id='a'*32)
            self.assertEqual(action.call_count, 1)

    def test_missing_authority_prevents_dispatch(self):
        with patch('skycom.native_keychain.roundtrip') as action:
            self.facts['owner_authorized']=False
            self.assertEqual(tasks.start(self.key, self.facts, receipt_root=self.root/'receipts'), 2)
            action.assert_not_called()

    def route(self, decider):
        return tasks.start_route('Test disposable Keychain', self.facts, [self.key],
                                 'http://127.0.0.1:1', 'test-model',
                                 receipt_root=self.root/'receipts', decider=decider)

    def test_selected_procedure_is_durable_and_not_reselected(self):
        from types import SimpleNamespace
        decisions=[]
        def choose(*args, **kwargs):
            decisions.append(1); return 'CLICK:'+self.key
        with patch('skycom.native_keychain.roundtrip', return_value=self.checks) as action:
            self.assertEqual(self.route(SimpleNamespace(select=choose)), 0)
            self.assertEqual(tasks.resume(self.task_id()), 0)
            self.assertEqual(action.call_count, 1)
            self.assertEqual(len(decisions), 1)
            receipt=json.loads(next((self.root/'receipts').glob('*.json')).read_text())
            self.assertEqual(receipt['selection'], 'JEV')

    def test_out_of_scope_model_choice_does_not_dispatch(self):
        from types import SimpleNamespace
        with patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(self.route(SimpleNamespace(select=lambda *a, **k:'CLICK:macos-appearance-dark-v1')), 2)
            self.assertEqual(tasks.resume(self.task_id()), 2)
            action.assert_not_called()

    def test_source_change_during_selection_does_not_dispatch(self):
        from types import SimpleNamespace
        original=CATALOG[self.key]['task']
        def choose(*args, **kwargs):
            CATALOG[self.key]['task']='changed'
            return 'CLICK:'+self.key
        try:
            with patch('skycom.native_keychain.roundtrip') as action:
                self.assertEqual(self.route(SimpleNamespace(select=choose)), 2)
                action.assert_not_called()
        finally:
            CATALOG[self.key]['task']=original

    def test_qualified_only_blocks_unadmitted_execution(self):
        with patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(tasks.start(self.key,self.facts,receipt_root=self.root/'receipts',qualified_only=True),2)
            action.assert_not_called()

    def test_profile_admission_receives_frozen_target_and_blocks_other_target(self):
        key='chrome-profile-select-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        def admission(procedure,root,*,parameters=None):
            return {'qualified':parameters=={'profile':'Admitted Profile'}}
        with patch('skycom.procedure_qualification.status',side_effect=admission) as check,patch('skycom.native_chrome_profile.select') as native:
            result=tasks.start(key,facts,receipt_root=self.root/'receipts',qualified_only=True,parameters={'profile':'Other Profile'})
            self.assertEqual(result,2);native.assert_not_called()
            self.assertEqual(check.call_args.kwargs['parameters'],{'profile':'Other Profile'})
