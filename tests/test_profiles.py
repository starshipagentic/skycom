import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import cli


class ProfileTests(unittest.TestCase):
    def invoke(self, args):
        with patch.object(cli.sys, 'argv', ['skycom']+args), \
             contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            try:cli.main()
            except SystemExit as result:return result.code
        return 0

    def test_verified_profile_is_private_and_shared_config_unchanged(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{'HOME':root}):
            shared=Path(root)/'shared.toml';shared.write_text('owner content')
            with patch.object(cli,'CFG_PATH',shared), patch.dict(os.environ,{'SKYCOM_CONFIG':str(shared)}), \
                 patch.object(cli,'openai_model_available',return_value=True), \
                 patch.object(cli,'_chat',return_value='DONE: ready'):
                self.assertEqual(self.invoke(['--profile','winnow','configure','--provider','openai-local',
                                              '--model','Winnow-12B','--endpoint','http://localhost:18092']),0)
                profile=Path(root)/'.config/skycom/profiles/winnow.toml'
                self.assertIn('Winnow-12B',profile.read_text())
                self.assertEqual(profile.stat().st_mode&0o777,0o600)
                self.assertEqual(shared.read_text(),'owner content')
                self.assertEqual(cli.CFG_PATH,shared)
                self.assertEqual(os.environ['SKYCOM_CONFIG'],str(shared))

    def test_failed_validation_cannot_create_profile(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{'HOME':root}), \
             patch.object(cli,'openai_model_available',return_value=False):
            self.assertEqual(self.invoke(['--profile','new','configure','--provider','openai-local',
                                          '--model','missing','--endpoint','http://localhost:1']),1)
            self.assertFalse((Path(root)/'.config/skycom/profiles').exists())

    def test_profile_selection_reaches_task_and_child_environment(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{'HOME':root}):
            profile=Path(root)/'.config/skycom/profiles/winnow.toml'
            profile.parent.mkdir(parents=True)
            with patch.object(cli,'CFG_PATH',profile):
                cli.save_cfg(dict(cli.DEFAULTS,compute_provider='openai-local',compute_model='selected'))
            seen=[]
            def run(task, **kwargs):
                seen.append((kwargs['cfg']['compute_model'],os.environ['SKYCOM_CONFIG']))
                return 0
            with patch.object(cli,'do_task',side_effect=run):
                self.assertEqual(self.invoke(['--profile','winnow','do','inspect']),0)
            self.assertEqual(seen,[('selected',str(profile))])

    def test_missing_and_invalid_names_never_infer_or_create(self):
        with tempfile.TemporaryDirectory() as root, patch.dict(os.environ,{'HOME':root}), \
             patch.object(cli,'do_task') as run:
            for name in ('missing','../shared','/absolute','bad.name','', 'a'*65):
                with self.subTest(name=name):
                    self.assertEqual(self.invoke(['--profile',name,'do','inspect']),1)
            run.assert_not_called()
            self.assertEqual(list(Path(root).iterdir()),[])
