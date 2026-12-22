import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from skycom.benchmark import schedule, summarize, verdict, write_json, read_results, lease
from skycom.native_app import interactive_candidates
from skycom.benchmark import run, source_identity


class BenchmarkContracts(unittest.TestCase):
    def test_wrong_profile_cannot_be_passed_by_model_claim(self):
        self.assertEqual(verdict({'claimed_done':True,'verified':False,'status':'passed'}),'false_success')
        self.assertEqual(verdict({'verified':True,'restored':False}),'restoration_failed')
        self.assertEqual(verdict({'status':'running','verified':False}),'failed')

    def test_headless_namesakes_never_selected_even_when_only_candidate(self):
        commands={1:'Chrome --headless=new',2:'Chrome --profile-directory=Default',3:'Chrome --headless'}
        self.assertEqual(interactive_candidates(commands,commands.get),{2})
        self.assertEqual(interactive_candidates({1},commands.get),set())

    def test_rotating_order_preserves_same_case_and_trial_denominators(self):
        rows=list(schedule([{'id':'a'},{'id':'b'},{'id':'c'}],['form-save'],3))
        self.assertEqual([r['model'] for r in rows],list('abcbcac ab'.replace(' ','')))
        self.assertEqual(len({r['key'] for r in rows}),9)

    def test_failed_slow_attempts_are_visible_but_not_success_latency(self):
        rows=[{'model':'a','case':'form-save','status':'passed','total_seconds':2},
              {'model':'a','case':'form-save','status':'failed','total_seconds':120},
              {'model':'a','case':'form-save','status':'not_run'}]
        r=summarize(rows)[0]
        self.assertEqual((r['passed'],r['attempts'],r['median_seconds']),(1,3,2))
        self.assertEqual(r['statuses'],['passed','failed','not_run'])
        self.assertFalse(r['regression_candidate'])

    def test_private_atomic_receipt_and_missing_attempt_visibility(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);item={'key':'abc','case':'form-save','model':'a','trial':1}
            write_json(root/'manifest.json',{'schedule':[item]})
            self.assertEqual((root/'manifest.json').stat().st_mode & 0o777,0o600)
            self.assertEqual(read_results(root)[1][0]['status'],'not_run')
            write_json(root/'attempts/abc/result.json',dict(item,status='interrupted'))
            self.assertEqual(read_results(root)[1][0]['status'],'interrupted')

    def test_exclusive_desktop_lease(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'desktop.lock'
            with lease(path):
                with self.assertRaises(RuntimeError):
                    with lease(path):pass
            with lease(path):pass

    def test_resume_records_uncertain_attempt_without_replaying_submission(self):
        from skycom import benchmark
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);output=root/'run'
            item={'key':'uncertain','case':'form-save','model':'direct','trial':1}
            write_json(output/'manifest.json',{'source':source_identity(),'models':[{'id':'direct'}],
                'cases':['form-save'],'host':'bertha','schedule':[item],'mode':'direct'})
            write_json(output/'attempts/uncertain/result.json',dict(item,status='running'))
            args=SimpleNamespace(output=output,resume=True,host='bertha',live=False,say=False)
            with patch.object(benchmark,'STATE',root/'state'),patch.object(benchmark.subprocess,'Popen') as launch:
                self.assertEqual(run(args),1)
                launch.assert_not_called()
            self.assertEqual(read_results(output)[1][0]['status'],'interrupted')

    def test_memory_admission_blocks_before_model_process_start(self):
        from skycom import bench_remote
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);model=root/'candidate.gguf';model.write_bytes(b'fake')
            with patch.object(bench_remote,'STATE',root/'state'),patch.object(bench_remote,'ROOTS',[str(root)]), \
                 patch.object(bench_remote,'memory',return_value={'available_estimate':0}), \
                 patch.object(bench_remote.subprocess,'Popen') as start,self.assertRaises(RuntimeError):
                bench_remote.supervise({'path':str(model)})
            start.assert_not_called()

    def test_real_profile_adapter_requires_selected_mark_not_successful_click(self):
        from skycom import bench_cases
        record={}
        with patch('skycom.native_app.ui_pid',return_value=42), \
             patch.object(bench_cases,'activate'),patch.object(bench_cases,'click_profile'), \
             patch.object(bench_cases,'profile_labels',return_value=['Travis','starship (starshipagentic@gmail.com)']), \
             patch.object(bench_cases,'selected_profile',side_effect=['Travis','wrong profile','wrong profile','Travis']), \
             patch.object(bench_cases,'capture_app',return_value={}):
            bench_cases.profiles({'case':'chrome-travis-warm','directory':'/unused'},record,
                                 SimpleNamespace(select=lambda *args,**kw:'CLICK:0'))
        self.assertFalse(record['verified'])
        self.assertTrue(record['restored'])


if __name__=='__main__':unittest.main()

class RemoteStartupTests(unittest.TestCase):
    def test_dead_startup_worker_is_terminal_not_preparing(self):
        from skycom import bench_remote as worker
        with tempfile.TemporaryDirectory() as tmp,patch.object(worker,'STATE',Path(tmp)):
            token='a'*32;Path(tmp,token+'.pid').write_text('42')
            Path(tmp,token+'.worker.log').write_text('startup refused')
            with patch.object(worker.subprocess,'run',return_value=SimpleNamespace(returncode=1,stdout='')):
                result=worker.main({'op':'status','token':token})
            self.assertEqual(result['status'],'stopped');self.assertTrue(result['startup_failed'])
            with patch.object(worker.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='python '+token)):
                self.assertEqual(worker.main({'op':'status','token':token})['status'],'preparing')

    def test_remote_start_uses_immutable_caller_source(self):
        from skycom import bench_remote as worker
        with tempfile.TemporaryDirectory() as tmp,patch.object(worker,'STATE',Path(tmp)),patch.object(worker.subprocess,'Popen',return_value=SimpleNamespace(pid=42)) as spawn:
            worker.main({'op':'start','token':'b'*32,'path':'model','id':'model'})
            self.assertEqual(spawn.call_args.args[0][1],str(Path(worker.__file__).resolve()))
            self.assertFalse(Path(tmp,'worker.py').exists())
