import contextlib
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from skycom import cli, procedure_completion as pc

IDENT='keychain-disposable-roundtrip-v1'

class ProcedureCompletionTests(unittest.TestCase):
    def test_capabilities_and_verified_evidence_distinguish_reopen_from_create(self):
        ident='gmail-unsent-draft-v1'
        gate=pc.RequiredProcedures([ident],{ident:{'profile':'PRIVATE_PROFILE','account':'private@example.test','subject':'PRIVATE_SUBJECT','body':'PRIVATE_BODY'}})
        self.assertIn('reopens saved draft',gate.instructions())
        self.assertEqual(gate.verified_evidence()['verified_procedures'],[])
        gate.completed.append(ident)
        evidence=gate.verified_evidence()
        self.assertIn('saved_content_verified',evidence['verified_procedures'][0]['checks'])
        for secret in ('PRIVATE_PROFILE','private@example.test','PRIVATE_SUBJECT','PRIVATE_BODY'):
            self.assertNotIn(secret,json.dumps(evidence))
    def test_premature_done_cannot_pass(self):
        cfg=dict(cli.DEFAULTS,compute_provider='ollama',compute_model='fixture',required_procedures=[IDENT])
        with patch.object(cli,'ollama_info',return_value={'up':True}),patch.object(cli,'_chat',return_value='DONE: finished'),patch.object(cli,'execute_command') as execute,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('Check Keychain',cfg=cfg,max_steps=2),1)
            execute.assert_not_called()

    def test_order_and_durable_mode_are_required_before_dispatch(self):
        gate=pc.RequiredProcedures(['macos-appearance-light-v1',IDENT])
        with self.assertRaises(ValueError):gate.before(['skycom','procedure','run',IDENT,'--durable'])
        with self.assertRaises(ValueError):gate.before(['skycom','procedure','run','macos-appearance-light-v1'])

    def test_linked_receipt_verifies_frozen_contract_and_cannot_be_reused(self):
        gate=pc.RequiredProcedures([IDENT,IDENT]);contract=gate.contracts[IDENT]
        argv=['skycom','procedure','run',IDENT,'--durable'];task='a'*32;receipt_id='b'*32
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            events=[{'task_kind':'procedure','procedure':IDENT,'source_fingerprint':contract['fingerprint'],'procedure_version':contract['version'],'parameters':{},'receipt_root':directory}, {'kind':'procedure_dispatch','receipt_id':receipt_id}]
            events[0]['kind']='start'
            receipt={'procedure':IDENT,'version':contract['version'],'source_fingerprint':contract['fingerprint'],'parameters':{},'status':'passed','verified':True,'checks':dict.fromkeys(contract['checks'],True)}
            (root/(receipt_id+'.json')).write_text(json.dumps(receipt))
            with patch.object(pc,'root_path',return_value=root),patch.object(pc,'read',return_value=events):
                gate.record(argv,'SKYCOM procedure task: '+task,0)
                self.assertEqual(gate.pending(),[IDENT])
                with self.assertRaisesRegex(ValueError,'reused'):gate.record(argv,'SKYCOM procedure task: '+task,0)
                gate2=pc.RequiredProcedures([IDENT]);receipt['checks'][contract['checks'][0]]=False
                (root/(receipt_id+'.json')).write_text(json.dumps(receipt))
                with self.assertRaisesRegex(ValueError,'verified receipt'):gate2.record(argv,'SKYCOM procedure task: '+task,0)

    def test_wrong_order_model_action_is_not_executed(self):
        cfg=dict(cli.DEFAULTS,compute_provider='ollama',compute_model='fixture',required_procedures=['macos-appearance-light-v1',IDENT])
        with patch.object(cli,'ollama_info',return_value={'up':True}),patch.object(cli,'_chat',return_value='RUN: '+IDENT+' --durable'),patch.object(cli,'execute_command') as execute,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.do_task('Ordered task',cfg=cfg,max_steps=2),1)
            execute.assert_not_called()

    def test_durable_sequence_satisfies_ordinary_requirements_from_child_receipts(self):
        import os
        from skycom import procedure_sequence
        from skycom.procedures import CATALOG
        gate=pc.RequiredProcedures([IDENT,IDENT]);output=io.StringIO()
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ,SKYCOM_STATE_DIR=directory):
            root=Path(directory)/'receipts'
            with patch('skycom.native_keychain.roundtrip',return_value=dict.fromkeys(CATALOG[IDENT]['success'],True)),contextlib.redirect_stdout(output):
                result=procedure_sequence.start([IDENT,IDENT],dict.fromkeys(CATALOG[IDENT]['requires'],True),receipt_root=root)
            with patch.object(pc,'root_path',return_value=root):
                gate.record(['skycom','sequence',IDENT,IDENT],output.getvalue(),result)
            self.assertEqual(gate.pending(),[])
            self.assertEqual(len(gate.receipts),2)
            with self.assertRaises(ValueError):gate.before(['skycom','sequence',IDENT,IDENT])

    def test_sequence_instruction_is_compiled_only_for_supported_contracts(self):
        gate=pc.RequiredProcedures([IDENT,IDENT])
        self.assertIn('RUN: skycom sequence '+IDENT+' '+IDENT,gate.instructions())
        self.assertIn('takes no --durable flag',gate.instructions())
        self.assertNotIn('Prefer this one',pc.RequiredProcedures([IDENT]).instructions())
        self.assertNotIn('Prefer this one',pc.RequiredProcedures([IDENT,'macos-fresh-authentication-v1']).instructions())
        self.assertNotIn('Prefer this one',pc.RequiredProcedures([IDENT,'chrome-profile-select-v1'],{'chrome-profile-select-v1':{'profile':'Travis'}}).instructions())

    def test_bound_sequence_hides_values_and_rejects_file_drift_before_dispatch(self):
        from skycom.procedures import read_bindings
        ids=['chrome-profile-select-v1','gmail-search-v1']
        params={ids[0]:{'profile':'PRIVATE_PROFILE'},ids[1]:{'profile':'PRIVATE_PROFILE','account':'private@example.test','query':'PRIVATE_QUERY','output_path':'/tmp/PRIVATE_OUTPUT'}}
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'bindings.json';path.write_text(json.dumps(params));path.chmod(0o600)
            gate=pc.RequiredProcedures(ids,params,path)
            text=gate.instructions()
            for value in ('PRIVATE_PROFILE','private@example.test','PRIVATE_QUERY','PRIVATE_OUTPUT'):self.assertNotIn(value,text)
            argv=gate.sequence_argv();gate.before(argv)
            self.assertIn('--bindings-sha256',argv)
            params[ids[1]]['query']='changed'
            path.write_text(json.dumps(params))
            with self.assertRaisesRegex(ValueError,'changed'):gate.before(argv)
            with self.assertRaisesRegex(ValueError,'changed'):read_bindings(path,ids,gate.binding_digest)
            with self.assertRaisesRegex(ValueError,'prepared bound'):gate.before(['skycom','procedure','run',ids[0],'--durable'])
