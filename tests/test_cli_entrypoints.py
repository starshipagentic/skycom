import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from skycom import cli, preferences


class Entrypoints(unittest.TestCase):
    def test_browser_target_selects_structured_lane(self):
        from skycom import browser, structured
        replies=[{'ok':True,'result':{'session_id':'owned-session'}},
                 {'ok':True,'result':{'tabs':[{'id':1,'url':'https://example.test/login'}]}}]
        with patch.object(cli,'load_cfg',return_value={}), patch.object(browser,'request',side_effect=replies), patch.object(structured,'start',return_value=0) as start:
            self.assertEqual(cli.task_main(['--browser-tab','1','--password-prompt','Log in']),0)
            values=start.call_args.kwargs
            self.assertEqual(values['cfg']['browser_session'],'owned-session')
            self.assertEqual(values['cfg']['browser_origin'],'https://example.test')
            self.assertTrue(callable(values['private_input']))

    def test_browser_target_rejects_ambiguous_invalid_and_resume(self):
        for args in (['--browser-tab','0','test'],['--browser-tab','1','--chrome-tab','2','test'],
                     ['--browser-tab','1','--resume','saved-task'],['--password-prompt','test']):
            with self.subTest(args=args), self.assertRaises(SystemExit) as end:
                cli.task_main(args)
            self.assertEqual(end.exception.code,2)

    def test_bare_task_uses_same_parser(self):
        with patch.object(cli, 'task_main', return_value=0) as task:
            with self.assertRaises(SystemExit) as end:
                cli._main(['Open Calculator'])
            self.assertEqual(end.exception.code, 0)
            task.assert_called_once_with(['--', 'Open Calculator'])

    def test_tui_uses_current_terminal(self):
        with patch.object(cli, 'run', return_value=0) as run:
            with self.assertRaises(SystemExit):
                cli._main(['--tui'])
            run.assert_called_once_with()

    def test_default_and_overrides(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path, 'home', return_value=Path(tmp)):
            profiles = Path(tmp)/'.config/skycom/profiles'
            profiles.mkdir(parents=True)
            for name in ('winnow', 'gemma'):
                (profiles/(name+'.toml')).write_text('')
            with patch.object(preferences,'check_local_model',return_value='test-model'):
                preferences.default_main(['winnow'])
            self.assertEqual(preferences.default_profile(), 'winnow')
            for args, env, expected in [(['do','hi'],{},profiles/'winnow.toml'),
                 (['--profile','gemma','do','hi'],{},profiles/'gemma.toml')]:
                seen=[]
                with patch.dict(os.environ,env,clear=True), patch('sys.argv',['skycom']+args), patch.object(cli,'_main',side_effect=lambda a:seen.append(cli.CFG_PATH)):
                    cli.main()
                self.assertEqual(seen,[expected])
            with patch.dict(os.environ,{'SKYCOM_CONFIG':'/explicit.toml'},clear=True), patch('sys.argv',['skycom','do','hi']), patch.object(cli,'_main') as entry:
                original=cli.CFG_PATH
                cli.main()
                self.assertEqual(cli.CFG_PATH,original)
            preferences.default_main(['none'])
            self.assertIsNone(preferences.default_profile())

    def test_reject_missing_or_traversal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)):
            for name in ('missing','../winnow'):
                with self.assertRaises(ValueError):
                    preferences.default_main([name])
