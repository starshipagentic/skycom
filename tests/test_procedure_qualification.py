import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from skycom.procedures import CATALOG
from skycom.procedure_qualification import qualify, status

class QualificationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'receipts'
        self.key='keychain-disposable-roundtrip-v1';self.recipe=CATALOG[self.key]
        self.facts=dict.fromkeys(self.recipe['requires'],True)
        self.checks=dict.fromkeys(self.recipe['success'],True)
        self.success=SimpleNamespace(returncode=0,stdout=b'passed',stderr=b'')

    def test_regressions_and_three_live_checks_required(self):
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success) as regression, patch('skycom.native_keychain.roundtrip',return_value=self.checks) as adapter:
            record=qualify(self.key,self.facts,root=self.root)
            self.assertEqual(record['status'],'qualified');self.assertEqual(adapter.call_count,3)
            self.assertTrue(status(self.recipe,self.root)['qualified'])
            self.assertEqual(regression.call_args.args[0][-2:],['-p','test_*.py'])
        with patch('skycom.procedure_qualification.suite_identity',return_value='changed'):
            self.assertFalse(status(self.recipe,self.root)['qualified'])

    def test_failed_suite_never_dispatches(self):
        with patch('skycom.procedure_qualification.subprocess.run',return_value=SimpleNamespace(returncode=1,stdout=b'',stderr=b'private-error')), patch('skycom.native_keychain.roundtrip') as adapter:
            result=qualify(self.key,self.facts,root=self.root)
            adapter.assert_not_called();self.assertEqual(result['status'],'failed')
            self.assertNotIn('private-error',json.dumps(result))
            self.assertFalse(status(self.recipe,self.root)['qualified'])

    def test_failed_live_trial_prevents_admission(self):
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success), patch('skycom.native_keychain.roundtrip',side_effect=[self.checks,{}]) as adapter:
            result=qualify(self.key,self.facts,root=self.root)
            self.assertEqual(result['status'],'failed');self.assertEqual(adapter.call_count,2)
            self.assertFalse(status(self.recipe,self.root)['qualified'])

    def test_source_change_during_suite_prevents_execution(self):
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success), patch('skycom.procedure_qualification.suite_identity',side_effect=['before','after']), patch('skycom.native_keychain.roundtrip') as adapter:
            self.assertEqual(qualify(self.key,self.facts,root=self.root)['status'],'failed')
            adapter.assert_not_called()

    def test_quarantine_cannot_be_cleared_by_qualification(self):
        self.root.mkdir()
        for n in range(3):
            (self.root/(str(n)+'.json')).write_text(json.dumps({'procedure':self.key,'version':1,'status':'failed','started_at_ns':n}))
        with self.assertRaises(ValueError):qualify(self.key,self.facts,root=self.root)

    def test_appearance_admission_exercises_changes_and_restores_initial(self):
        key='macos-appearance-dark-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        state={'dark':False};targets=[]
        def set_dark(target):
            old=state['dark'];state['dark']=target;targets.append(target)
            return {'initial_dark':old,'final_dark':target,'changed':old!=target,'target_verified':True}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success), patch('skycom.native_appearance.read_dark',side_effect=lambda:state['dark']), patch('skycom.native_appearance.set_dark',side_effect=set_dark):
            result=qualify(key,facts,root=self.root)
        self.assertEqual(result['status'],'qualified');self.assertTrue(result['restored'])
        self.assertEqual(targets,[False,True,False,True,False,True,False]);self.assertFalse(state['dark'])

    def test_restoration_failure_denies_appearance_admission(self):
        key='macos-appearance-dark-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        state={'dark':False,'calls':0}
        def set_dark(target):
            state['calls']+=1;old=state['dark']
            if state['calls']!=7:state['dark']=target
            return {'initial_dark':old,'final_dark':state['dark'],'changed':old!=state['dark'],'target_verified':state['dark']==target}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success), patch('skycom.native_appearance.read_dark',side_effect=lambda:state['dark']), patch('skycom.native_appearance.set_dark',side_effect=set_dark):
            result=qualify(key,facts,root=self.root)
        self.assertEqual(result['status'],'failed');self.assertFalse(status(CATALOG[key],self.root)['qualified'])

    def test_profile_trials_change_restore_and_bind_admission_to_exact_target(self):
        key='chrome-profile-select-v1';procedure=CATALOG[key]
        facts=dict.fromkeys(procedure['requires'],True);state={'profile':'Original'};calls=[]
        def select(label,**kwargs):
            state['profile']=label;calls.append(label)
            return {'profile_verified':True,'visible_window_verified':True,'existing_tabs_windows_preserved':True}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.native_app.ui_pid',return_value=42),patch('skycom.native_chrome_profile.selected',side_effect=lambda pid:state['profile']),patch('skycom.native_chrome_profile.select',side_effect=select):
            result=qualify(key,facts,root=self.root,parameters={'profile':'Target'})
        self.assertEqual(result['status'],'qualified');self.assertEqual(state['profile'],'Original')
        self.assertEqual(calls,['Original','Target','Original','Target','Original','Target','Original'])
        self.assertTrue(status(procedure,self.root,parameters={'profile':'Target'})['qualified'])
        self.assertFalse(status(procedure,self.root,parameters={'profile':'Different'})['qualified'])
        self.assertFalse(status(procedure,self.root)['qualified'])

    def test_profile_noop_does_not_qualify_as_selection_change(self):
        key='chrome-profile-select-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.native_app.ui_pid',return_value=42),patch('skycom.native_chrome_profile.selected',return_value='Target'),patch('skycom.native_chrome_profile.select') as select:
            result=qualify(key,facts,root=self.root,parameters={'profile':'Target'})
        self.assertEqual(result['status'],'failed');self.assertEqual(len(result['trials']),0)

    def test_profile_failed_restore_prevents_admission(self):
        key='chrome-profile-select-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        state={'profile':'Original','calls':0}
        def select(label,**kwargs):
            state['calls']+=1
            if state['calls']!=7:state['profile']=label
            return {'profile_verified':True,'visible_window_verified':True,'existing_tabs_windows_preserved':True}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.native_app.ui_pid',return_value=42),patch('skycom.native_chrome_profile.selected',side_effect=lambda pid:state['profile']),patch('skycom.native_chrome_profile.select',side_effect=select):
            result=qualify(key,facts,root=self.root,parameters={'profile':'Target'})
        self.assertEqual(result['status'],'failed');self.assertFalse(result['restored'])
        self.assertFalse(status(CATALOG[key],self.root,parameters={'profile':'Target'})['qualified'])

    def test_mfa_trials_get_private_fresh_pipes_and_require_cleanup(self):
        import os
        key='website-ente-mfa-check-v1';recipe=CATALOG[key];facts=dict.fromkeys(recipe['requires'],True)
        reader,writer=os.pipe();os.write(writer,b'synthetic-qualification-input');os.close(writer)
        observed=[]
        def adapter(*args,**kwargs):
            fd=int(os.environ.pop('SKYCOM_BENCH_UNLOCK_FD'));observed.append(os.read(fd,4096)==b'synthetic-qualification-input');os.close(fd)
            return {'verified':True,'checks':dict.fromkeys(recipe['success'],True),'seconds':.01}
        with patch.dict(os.environ,SKYCOM_BENCH_UNLOCK_FD=str(reader)),patch('skycom.procedure_qualification.subprocess.run',return_value=self.success) as regression,patch('skycom.procedures.execute',side_effect=adapter):
            result=qualify(key,facts,root=self.root)
        self.assertEqual(observed,[True,True,True]);self.assertEqual(result['status'],'qualified');self.assertTrue(result['restored'])
        self.assertNotIn('SKYCOM_BENCH_UNLOCK_FD',regression.call_args.kwargs['env'])
        self.assertNotIn('synthetic-qualification-input',json.dumps(result))

    def test_mfa_missing_input_never_dispatches_live_trial(self):
        import os
        key='website-ente-mfa-check-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        env=dict(os.environ);env.pop('SKYCOM_BENCH_UNLOCK_FD',None)
        with patch.dict(os.environ,env,clear=True),patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.procedures.execute') as execute:
            result=qualify(key,facts,root=self.root)
            execute.assert_not_called();self.assertEqual(result['status'],'failed')

    def test_console_qualification_owns_three_fixtures_and_scopes_to_profile(self):
        from contextlib import contextmanager
        key='chrome-console-capture-v1';recipe=CATALOG[key]
        facts=dict.fromkeys(recipe['requires'],True);seen=[]
        @contextmanager
        def fixture(profile,directory,index,state):
            yield dict(profile=profile,tab_id=index+1,output_path=str(directory/(str(index)+'.json')))
            state['restored']=True
        def execute(procedure,facts,**kwargs):
            params=kwargs['parameters'];seen.append(params)
            path=Path(params['output_path']);path.write_text(json.dumps({'lines':['SKYCOM_BENCH_ERROR_7319']}));path.chmod(0o600)
            return {'verified':True,'checks':dict.fromkeys(recipe['success'],True),'seconds':.01}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.qualification_console.trial',side_effect=fixture),patch('skycom.procedures.execute',side_effect=execute):
            result=qualify(key,facts,root=self.root,parameters={'profile':'Travis'})
        self.assertEqual(result['status'],'qualified');self.assertTrue(result['restored'])
        self.assertEqual(len({p['output_path'] for p in seen}),3)
        self.assertTrue(status(recipe,self.root,parameters={'profile':'Travis','tab_id':99,'output_path':'/unused'})['qualified'])
        self.assertFalse(status(recipe,self.root,parameters={'profile':'Other','tab_id':99,'output_path':'/unused'})['qualified'])
        self.assertTrue(all(t['independent_readback'] for t in result['trials']))

    def test_console_receipt_alone_cannot_pass_missing_fixture_error(self):
        from contextlib import contextmanager
        key='chrome-console-capture-v1';recipe=CATALOG[key]
        @contextmanager
        def fixture(profile,directory,index,state):
            yield dict(profile=profile,tab_id=1,output_path=str(directory/'out.json'))
            state['restored']=True
        def execute(*args,**kwargs):
            path=Path(kwargs['parameters']['output_path']);path.write_text(json.dumps({'lines':['unrelated output']}));path.chmod(0o600)
            return {'verified':True,'checks':dict.fromkeys(recipe['success'],True),'seconds':.01}
        with patch('skycom.procedure_qualification.subprocess.run',return_value=self.success),patch('skycom.qualification_console.trial',side_effect=fixture),patch('skycom.procedures.execute',side_effect=execute):
            result=qualify(key,dict.fromkeys(recipe['requires'],True),root=self.root,parameters={'profile':'Travis'})
        self.assertEqual(result['status'],'failed');self.assertFalse(result['trials'][0]['verified'])

    def test_console_status_cli_passes_profile_scope(self):
        import contextlib,io
        from skycom.procedures import main
        with patch('skycom.procedure_qualification.status',return_value={'qualified':True}) as admission,contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['status','chrome-console-capture-v1','--profile-label','Travis']),0)
        self.assertEqual(admission.call_args.kwargs['parameters'],{'profile':'Travis'})
