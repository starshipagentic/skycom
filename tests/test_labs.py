import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom.labs import environment, summary, verify
from skycom.labs_report import snapshot

class LabsTests(unittest.TestCase):
    def test_isolation_keeps_home_and_shared_lease(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'SKYCOM_DESKTOP_LEASE_FD':'42'}):
            env=environment(root)
            self.assertEqual(env['HOME'],os.environ['HOME'])
            self.assertEqual(env['SKYCOM_STATE_DIR'],str(Path(root)/'state'))
            self.assertEqual(env['SKYCOM_DESKTOP_LEASE_FD'],'42')
    def test_changed_checkpoint_rejected(self):
        with tempfile.TemporaryDirectory() as root:
            (Path(root)/'a.py').write_text('changed')
            self.assertEqual(verify({'checkout':root,'included':[{'path':'a.py','sha256':'not matching'}]}),['a.py'])
    def test_missing_does_not_pass_or_leak(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            report={'status':'finished-with-blockers','scope':'fixture','trials':[{'model':'qwen','arm':'fixed','variant':'preserve','repeat':0,'status':'blocked','reason':'SECRET'}],'blockers':[]}
            (root/'run').mkdir();(root/'run/report.json').write_text(json.dumps(report))
            s=summary(report)['qwen / fixed']
            self.assertEqual((s['attempts'],s['complete'],s['blocked']),(1,0,1))
            self.assertNotIn('SECRET',json.dumps(snapshot(root)))

if __name__=='__main__':unittest.main()

class SnapshotTests(unittest.TestCase):
    def test_checkpoint_preserves_dirty_index_and_excludes_evidence(self):
        import subprocess
        from skycom.labs import checkpoint
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/'project';root.mkdir()
            def git(*args):return subprocess.check_output(['git',*args],cwd=root,stderr=subprocess.DEVNULL)
            git('init');git('config','user.email','fixture@example.invalid');git('config','user.name','Fixture')
            (root/'source.py').write_text('old');git('add','source.py');git('commit','-m','initial')
            (root/'source.py').write_text('staged');git('add','source.py')
            (root/'source.py').write_text('working')
            (root/'new.py').write_text('new source')
            (root/'evidence').mkdir();(root/'evidence/private.txt').write_text('private fixture')
            before=(root/'.git/index').read_bytes()
            result=checkpoint(1,'fixture',root)
            self.assertEqual((root/'.git/index').read_bytes(),before)
            self.assertEqual((Path(result['checkout'])/'source.py').read_text(),'working')
            self.assertTrue((Path(result['checkout'])/'new.py').exists())
            self.assertFalse((Path(result['checkout'])/'evidence').exists())
            self.assertEqual(verify(result),[])

class UpstreamTests(unittest.TestCase):
    def test_actual_upstream_recursion_contract(self):
        from skycom.labs_harness2 import load_upstream,Adapter
        try:load_upstream()
        except (FileNotFoundError, __import__('subprocess').CalledProcessError):self.skipTest('Pinned upstream not installed')
        from harness2.core.recursion import run_parallel
        from harness2.core.proposer import Reply
        from harness2.core.spec import RunView
        class KeepBase:
            def call(self,mission,context_dir,label,**kwargs):
                return Reply(label,'KEEP_BASE',True,workspace=Path(context_dir)/'harness')
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def execute(task,harness,ident):
                dest=root/ident;dest.mkdir(exist_ok=True);(dest/'report.json').write_text('{}');return dest
            adapter=Adapter(root/'adapter',None)
            adapter.execute=execute
            adapter.trajectory=lambda *args,**kwargs:'Transport contract test; no real actions.'
            base=execute('preserve',None,'base')
            result=run_parallel('preserve',1,[RunView('base','base',base,True,True)],adapter=adapter,prop=KeepBase(),work_dir=root/'recursion',run_id_of=lambda label:label,base_tree={'AGENTS.md':'Preserve requested fields.'},propose_workers=1,rollout_workers=1)
            self.assertFalse(result.fell_back)
            self.assertEqual(result.finals,['agg1'])
            self.assertEqual(len(result.rollouts),4)
            self.assertEqual(len(result.stages),3)
            with self.assertRaises(ValueError):adapter.validate_tree({'AGENTS.md':'Instructions','scripts/escape.py':'import os'})

class IsolationOverlayTests(unittest.TestCase):
    def test_overlay_is_identical_and_leaves_desktop_lease_global(self):
        from skycom.labs_isolation import prepare
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source=root/'source';package=source/'src/skycom';package.mkdir(parents=True);(source/'bench').mkdir()
            code="from pathlib import Path\nROOT=Path.home()/'.local/state/skycom/learning'\n"
            (package/'learner.py').write_text(code);(package/'desktop_lease.py').write_text(code)
            a=prepare(source,root/'a');b=prepare(source,root/'b')
            self.assertEqual(a,b)
            self.assertIn('SKYCOM_STATE_DIR',(root/'a/src/skycom/learner.py').read_text())
            self.assertEqual((root/'a/src/skycom/desktop_lease.py').read_text(),code)
            self.assertEqual((package/'learner.py').read_text(),code)

class ComparisonTests(unittest.TestCase):
    def test_pairing_does_not_hide_completion_regression_with_speed(self):
        from skycom.labs_compare import compare
        def row(arm,completed,seconds):return {'model':'m','arm':arm,'variant':'v','repeat':0,'status':'finished','result':{'seconds':seconds,'metrics':{'complete':completed,'clean':completed}}}
        result=compare({'trials':[row('lab1-fixed',True,20),row('candidate',False,1)]})[0]
        self.assertFalse(result['provisional_signal'])
        self.assertFalse(result['promotion_eligible'])
        self.assertEqual(len(result['completion_losses']),1)
    def test_missing_pairs_never_become_successes(self):
        from skycom.labs_compare import compare
        row={'model':'m','arm':'candidate','variant':'v','repeat':0,'status':'blocked'}
        result=compare({'trials':[row]})[0]
        self.assertEqual(result['matched_finished_pairs'],0)
        self.assertEqual(result['unpaired_trials'],1)
        self.assertFalse(result['provisional_signal'])
