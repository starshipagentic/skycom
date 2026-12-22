import contextlib,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from skycom.native_console import capture
from skycom.procedures import parameters_for

class ConsoleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'out.json'
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        def mock(name,**kw):return self.stack.enter_context(patch('skycom.native_console.'+name,**kw))
        mock('ui_pid',return_value=42);mock('selected',return_value='P');mock('activate_pid')
        self.focus=SimpleNamespace(processIdentifier=lambda:42)
        mock('frontmost_application',side_effect=lambda:self.focus)
        self.snapshot={'windows':[{'id':'1','active_tab_index':1,'tabs':[{'id':'7','url':'https://example.test/'}]}]}
        mock('chrome.snapshot',side_effect=lambda pid:self.snapshot);mock('chrome.front_window');mock('chrome.event')
        mock('menu_items',return_value=[('JavaScript Console',False,None)])
        self.commands=mock('process_script');self.devtools=mock('devtools',side_effect=[[],[object()],[]])
        mock('console_lines',return_value=['actual observed error'])
        self.decider=SimpleNamespace(select=lambda a,g,**k:k['direct'])

    def test_private_capture_closes_console_and_accepts_string_native_ids(self):
        result=capture('P',7,str(self.path),self.decider)
        self.assertTrue(result['console_closed']);self.assertTrue(result['tab_preserved'])
        self.assertEqual(json.loads(self.path.read_text())['lines'],['actual observed error'])
        self.assertEqual(self.path.stat().st_mode&0o777,0o600);self.assertEqual(self.commands.call_count,2)

    def test_existing_console_is_not_toggled(self):
        self.devtools.side_effect=None;self.devtools.return_value=[object()]
        with self.assertRaisesRegex(ValueError,'Existing DevTools'):capture('P',7,str(self.path),self.decider)
        self.commands.assert_not_called();self.assertFalse(self.path.exists())

    def test_focus_drift_during_model_selection_never_types_shortcut(self):
        def choose(*a,**k):self.focus=None;return k['direct']
        with self.assertRaisesRegex(RuntimeError,'foreground'):
            capture('P',7,str(self.path),SimpleNamespace(select=choose))
        self.commands.assert_not_called()

    def test_existing_file_never_overwritten(self):
        self.path.write_text('keep')
        with self.assertRaises(FileExistsError):capture('P',7,str(self.path),self.decider)
        self.commands.assert_not_called();self.assertEqual(self.path.read_text(),'keep')

    def test_tab_switch_during_selection_prevents_shortcut(self):
        def choose(*a,**k):self.snapshot['windows'][0]['tabs'][0]['id']='8';return k['direct']
        with self.assertRaisesRegex(RuntimeError,'target tab'):
            capture('P',7,str(self.path),SimpleNamespace(select=choose))
        self.commands.assert_not_called()

    def test_parameters_reject_commands_and_boolean_tab_id(self):
        for params in [dict(profile='P',tab_id=True,output_path='x'),dict(profile='P',tab_id=7,output_path='x',command='alert(1)')]:
            with self.assertRaises(ValueError):parameters_for('chrome-console-capture-v1',params)

    def test_wrong_menu_choice_is_model_failure_and_never_dispatches(self):
        from skycom.bench_errors import WrongSelection
        def choose(actions,goal,**kwargs):
            self.assertIn('named exactly JavaScript Console',kwargs['criteria'])
            return 'CLICK:other'
        with self.assertRaises(WrongSelection):
            capture('P',7,str(self.path),SimpleNamespace(select=choose))
        self.commands.assert_not_called()
