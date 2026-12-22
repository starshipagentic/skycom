import unittest
from unittest.mock import patch
from skycom.bench_cold import profile_bindings, profile_signature, quit_gracefully


class ColdContracts(unittest.TestCase):
    def test_profile_bindings_reject_ambiguous_or_escaping_directories(self):
        good={'Profile 1':{'name':'Travis'},'Profile 2':{'name':'starshipagentic@gmail.com'}}
        self.assertEqual(profile_bindings(good)['Travis'],'Profile 1')
        for bad in [dict(good,duplicate={'name':'Travis'}),{'../outside':{'name':'Travis'},'Profile 2':good['Profile 2']},{}]:
            with self.assertRaises(RuntimeError):profile_bindings(bad)

    def test_restoration_signature_checks_profile_tab_order_and_multiplicity(self):
        one={'profile':'Travis','tabs':[{'url':'a'},{'url':'b'}]}
        two={'profile':'Starship','tabs':[{'url':'c'}]}
        sig=lambda windows:profile_signature({'windows':windows})
        self.assertEqual(sig([one,two]),sig([two,one]))
        self.assertNotEqual(sig([one,two]),sig([one,one,two]))
        self.assertNotEqual(sig([one]),sig([dict(one,tabs=list(reversed(one['tabs'])))]))
        self.assertNotEqual(sig([one]),sig([dict(one,profile='Other')]))

    def test_nonblank_session_blocks_before_quit(self):
        import json,tempfile
        from pathlib import Path
        from skycom import bench_cold
        with tempfile.TemporaryDirectory() as tmp:
            qualification=Path(tmp)/'qualification.json'
            qualification.write_text(json.dumps({'passed':True,'launcher':'launch-services-v1','chrome_version':'v'}))
            snap={'windows':[{'profile':'Travis','mode':'normal','tabs':[{'url':'https://example.test/work'}]}]}
            record={}
            with patch.object(bench_cold,'QUALIFICATION',qualification),patch('skycom.native_app.ui_pid',return_value=42), \
                 patch.object(bench_cold.chrome,'get',return_value='v'),patch('skycom.bench_cases.activate'), \
                 patch('skycom.bench_cases.selected_profile',return_value='Travis'),patch('skycom.bench_cases.profile_labels',return_value=['Travis']), \
                 patch.object(bench_cold,'profile_snapshot',return_value=snap),patch('skycom.bench_cases.click_profile'), \
                 patch.object(bench_cold,'quit_gracefully') as quit:
                bench_cold.run_cold({},record,None)
                quit.assert_not_called()
            self.assertEqual(record['status'],'blocked')
            self.assertIn('nonblank',record['error'])

    def test_quit_error_with_process_alive_is_not_followed_by_force_quit(self):
        with patch('skycom.bench_cold.chrome.event',side_effect=RuntimeError('unsaved prompt')) as send, \
             patch('skycom.bench_cold.running',return_value=True):
            with self.assertRaisesRegex(RuntimeError,'unsaved prompt'):quit_gracefully(123)
            send.assert_called_once_with(123,'aevt','quit',interact=True)
