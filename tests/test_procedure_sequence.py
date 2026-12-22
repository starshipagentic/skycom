import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import procedure_sequence as sequence, procedure_tasks, tasks
from skycom.procedures import CATALOG

ID='keychain-disposable-roundtrip-v1'

class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.facts=dict.fromkeys(CATALOG[ID]['requires'],True)
        self.checks=dict.fromkeys(CATALOG[ID]['success'],True)
        self.env=patch.dict(os.environ,SKYCOM_STATE_DIR=str(self.root));self.env.start();self.addCleanup(self.env.stop)
        self.output=contextlib.redirect_stdout(io.StringIO());self.output.__enter__();self.addCleanup(self.output.__exit__,None,None,None)
    def parent(self):
        return next(p.name for p in (self.root/'tasks').iterdir() if tasks.read(p.name)[0]['task_kind']=='procedure_sequence')
    def start(self):return sequence.start([ID,ID],self.facts,receipt_root=self.root/'receipts')
    def test_complete_then_resume_has_exactly_two_effects(self):
        with patch('skycom.native_keychain.roundtrip',return_value=self.checks) as action:
            self.assertEqual(self.start(),0);self.assertEqual(sequence.resume(self.parent()),0)
            self.assertEqual(action.call_count,2)
        self.assertEqual(sum(e['kind']=='sequence_verified' for e in tasks.read(self.parent())),2)
    def test_crash_after_child_effect_resumes_next_step_without_repeating(self):
        real=procedure_tasks.run
        def interrupted(child):
            result=real(child)
            raise SystemExit('parent interrupted before recording verification')
        with patch('skycom.native_keychain.roundtrip',return_value=self.checks) as action:
            with patch.object(procedure_tasks,'run',side_effect=interrupted):
                with self.assertRaises(SystemExit):self.start()
            self.assertEqual(action.call_count,1)
            self.assertEqual(sequence.resume(self.parent()),0)
            self.assertEqual(action.call_count,2)
    def test_uncertain_child_is_not_replayed_and_later_step_does_not_run(self):
        with patch('skycom.native_keychain.roundtrip',side_effect=KeyboardInterrupt) as action:
            with self.assertRaises(KeyboardInterrupt):self.start()
            self.assertEqual(sequence.resume(self.parent()),2)
            self.assertEqual(action.call_count,1)
    def test_missing_receipt_invalidates_parent_completion(self):
        with patch('skycom.native_keychain.roundtrip',return_value=self.checks):self.start()
        next((self.root/'receipts').glob('*.json')).unlink()
        with patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(sequence.resume(self.parent()),2);action.assert_not_called()

    def test_cli_binds_private_parameters_and_rejects_extra_scope(self):
        import json
        import os
        bindings=self.root/'bindings.json'
        payload={'chrome-profile-select-v1':{'profile':'Travis'},'gmail-search-v1':{'profile':'Travis','account':'owner@example.test','query':'private query','output_path':str(self.root/'result.json')}}
        bindings.write_text(json.dumps(payload));bindings.chmod(0o600)
        with patch.object(sequence,'start',return_value=0) as start:
            self.assertEqual(sequence.main(['chrome-profile-select-v1','gmail-search-v1','--bindings-file',str(bindings)]),0)
            self.assertEqual(start.call_args.kwargs['parameters'],payload)
        with patch.object(sequence,'start') as start,contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):sequence.main([ID,'--bindings-file',str(bindings)])
            start.assert_not_called()
        bindings.chmod(0o644)
        with patch.object(sequence,'start') as start,contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):sequence.main(['chrome-profile-select-v1','gmail-search-v1','--bindings-file',str(bindings)])
            start.assert_not_called()

    def test_jev_no_match_is_persisted_and_never_dispatches(self):
        with patch('skycom.native_decision.choose',return_value=(('CLICK:none',.9),{})) as choose,patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(sequence.start([ID],self.facts,receipt_root=self.root/'receipts',goal='Send an email',decision_endpoint='http://127.0.0.1:1',model='fixture'),2)
            self.assertEqual(sequence.resume(self.parent()),2)
            self.assertEqual(choose.call_count,1);action.assert_not_called()
        self.assertFalse(any(e['kind']=='sequence_child' for e in tasks.read(self.parent())))

    def test_jev_selects_once_and_resume_uses_recorded_choice(self):
        with patch('skycom.native_decision.choose',return_value=(('CLICK:execute',.9),{})) as choose,patch('skycom.native_keychain.roundtrip',return_value=self.checks) as action:
            self.assertEqual(sequence.start([ID,ID],self.facts,receipt_root=self.root/'receipts',goal='Run two disposable Keychain checks',decision_endpoint='http://127.0.0.1:1',model='fixture'),0)
            self.assertEqual(sequence.resume(self.parent()),0)
            self.assertEqual(choose.call_count,1);self.assertEqual(action.call_count,2)
            self.assertEqual(choose.call_args.kwargs['model'],'fixture')
            self.assertEqual(choose.call_args.kwargs['instructions'],sequence.SELECTION_INSTRUCTIONS)

    def test_jev_offered_sequence_excludes_bound_private_values(self):
        key='gmail-search-v1';params={key:dict(profile='PRIVATE_PROFILE',account='private@example.test',query='PRIVATE_QUERY',output_path='/tmp/PRIVATE_OUTPUT')}
        with patch('skycom.native_decision.choose',return_value=(('CLICK:none',.9),{})) as choose:
            sequence.start([key],dict.fromkeys(CATALOG[key]['requires'],True),parameters=params,goal='Search bound mail',decision_endpoint='http://127.0.0.1:1',model='fixture')
            import json
            offered=json.dumps(choose.call_args.args[1:])
            self.assertNotIn('PRIVATE_',offered);self.assertNotIn('private@example.test',offered)

    def test_managed_failed_selection_restarts_once_then_reuses_decision(self):
        proof={'evidence_path':'/fixture','model':'fixture','order':[ID], 'report_sha256':'proof'}
        with patch('skycom.native_decision.choose',side_effect=RuntimeError('offline')):
            self.assertEqual(sequence.start([ID],self.facts,receipt_root=self.root/'receipts',goal='Run check',decision_endpoint='http://127.0.0.1:1',model='fixture',selection_qualification=proof),2)
        @contextlib.contextmanager
        def runtime(actual):
            self.assertEqual(actual,proof)
            yield 'http://127.0.0.1:2'
        with patch('skycom.sequence_qualification.qualified_runtime',side_effect=runtime) as restart,patch('skycom.native_decision.choose',return_value=(('CLICK:execute',.9),{})) as choose,patch('skycom.native_keychain.roundtrip',return_value=self.checks) as action:
            self.assertEqual(sequence.resume(self.parent()),0)
            self.assertEqual(sequence.resume(self.parent()),0)
            self.assertEqual(restart.call_count,1);self.assertEqual(choose.call_count,1);self.assertEqual(action.call_count,1)
            self.assertEqual(choose.call_args.args[0],'http://127.0.0.1:2')

    def test_managed_recovery_failure_does_not_dispatch_or_change_binding(self):
        proof={'evidence_path':'/fixture','model':'fixture','order':[ID], 'report_sha256':'proof'}
        with patch('skycom.native_decision.choose',side_effect=RuntimeError('offline')):
            sequence.start([ID],self.facts,receipt_root=self.root/'receipts',goal='Run check',decision_endpoint='http://127.0.0.1:1',model='fixture',selection_qualification=proof)
        with patch('skycom.sequence_qualification.qualified_runtime',side_effect=ValueError('stale')) as restart,patch('skycom.native_keychain.roundtrip') as action:
            self.assertEqual(sequence.resume(self.parent()),2);action.assert_not_called()
        events=tasks.read(self.parent())
        self.assertFalse(any(e['kind']=='sequence_child' for e in events))
        self.assertEqual(events[0]['selection_qualification'],proof)

    def test_private_input_reaches_only_auth_children_and_is_not_persisted(self):
        auth='macos-fresh-authentication-v1';order=[auth,ID,auth]
        facts={key:True for ident in order for key in CATALOG[ident]['requires']}
        reader,writer=os.pipe();os.write(writer,b'synthetic-sequence-secret');os.close(writer)
        received=[]
        def authenticate(*args):
            fd=int(os.environ.pop('SKYCOM_BENCH_UNLOCK_FD'));received.append(os.read(fd,4096));os.close(fd)
            return dict.fromkeys(CATALOG[auth]['success'],True)
        def ordinary():
            self.assertNotIn('SKYCOM_BENCH_UNLOCK_FD',os.environ)
            return self.checks
        with patch.dict(os.environ,SKYCOM_BENCH_UNLOCK_FD=str(reader)),patch('skycom.native_authentication.check',side_effect=authenticate),patch('skycom.native_keychain.roundtrip',side_effect=ordinary):
            self.assertEqual(sequence.start(order,facts,receipt_root=self.root/'receipts'),0)
        with patch('skycom.native_authentication.check') as again:
            self.assertEqual(sequence.resume(self.parent()),0);again.assert_not_called()
        self.assertEqual(received,[b'synthetic-sequence-secret']*2)
        for path in self.root.rglob('*.json*'):
            self.assertNotIn('synthetic-sequence-secret',path.read_text())

    def test_missing_fresh_input_can_resume_without_marking_auth_dispatched(self):
        auth='macos-fresh-authentication-v1';facts=dict.fromkeys(CATALOG[auth]['requires'],True)
        with patch.dict(os.environ,{},clear=False):
            os.environ.pop('SKYCOM_BENCH_UNLOCK_FD',None)
            self.assertEqual(sequence.start([auth],facts,receipt_root=self.root/'receipts'),2)
        parent=self.parent();child=next(e['child_id'] for e in tasks.read(parent) if e['kind']=='sequence_child')
        self.assertFalse(any(e['kind']=='procedure_dispatch' for e in tasks.read(child)))
        reader,writer=os.pipe();os.write(writer,b'synthetic-input');os.close(writer)
        def authenticate(*args):
            fd=int(os.environ.pop('SKYCOM_BENCH_UNLOCK_FD'));os.read(fd,4096);os.close(fd)
            return dict.fromkeys(CATALOG[auth]['success'],True)
        with patch.dict(os.environ,SKYCOM_BENCH_UNLOCK_FD=str(reader)),patch('skycom.native_authentication.check',side_effect=authenticate):
            self.assertEqual(sequence.resume(parent),0)
        self.assertEqual(sum(e['kind']=='procedure_dispatch' for e in tasks.read(child)),1)
