from unittest.mock import patch
import unittest
from skycom.terminal_intent import validate
from skycom.terminal_interaction import finish_cmux
from skycom.terminal_engine import execute

def intent(**kw):
    return dict(app='cmux',scope='new_workspace',directory='/tmp',argv=['navcom','--tui'],completion='running',reason='',workspace_title='prod-syrenity',tab_title='prod-syrenity',interaction='navcom_recent',interaction_request='show recent conversations and leave open',**kw)

class Client:
    def __init__(self,title='prod-syrenity'):self.calls=[];self.title=title;self.sent=False
    def call(self,method,params):
        self.calls.append((method,params))
        if method=='workspace.list':return {'workspaces':[{'id':'ws','title':self.title}]}
        if method=='surface.list':return {'surfaces':[{'id':'tab','title':self.title}]}
        if method=='surface.send_text':self.sent=True;return {}
        if method=='surface.read_text':return {'text':'RECENT SESSIONS\nparents only navcom --sessions esc back' if self.sent else 'RECENT SESSIONS LEARN NAVCOM'}
        raise AssertionError(method)

class TerminalIntentTests(unittest.TestCase):
    def test_preserve_complete_request(self):
        assert validate(intent(),{'safety':'on'})['tab_title']=='prod-syrenity'

    def test_no_silent_interaction_loss(self):
        p=intent();p['interaction']='none'
        with self.assertRaisesRegex(ValueError,'discarded'):validate(p,{})

    def test_no_recents_without_tui(self):
        p=intent();p['argv']=['navcom','--sessions']
        with self.assertRaisesRegex(ValueError,'requires'):validate(p,{})

    def test_unknown_interaction_blocks_before_creating_terminal(self):
        import tempfile
        from pathlib import Path
        self.addCleanup(tempfile.TemporaryDirectory.cleanup, temp := tempfile.TemporaryDirectory())
        tmp_path=Path(temp.name)
        p=intent();p.update(interaction='unsupported',interaction_request='perform unknown TUI operation')
        with patch('skycom.terminal_engine.ROOT',tmp_path),patch('skycom.terminal_engine.create_native') as create:
            result=execute(p)
        assert not result['complete'] and not result['execute']
        create.assert_not_called()

    def test_bound_navigation_and_readback(self):
        c=Client();binding={'workspace_id':'ws','surface_id':'tab'}
        result=finish_cmux(c,binding,intent())
        assert 'observed' in result['interaction']
        assert ('surface.send_text',dict(binding,text='j\r')) in c.calls

    def test_title_mismatch_does_not_navigate(self):
        c=Client('wrong')
        with self.assertRaisesRegex(RuntimeError,'title readback'):finish_cmux(c,{'workspace_id':'ws','surface_id':'tab'},intent())
        assert not c.sent

    def test_invalid_model_output_is_preserved_for_learning(self):
        import json,tempfile
        from pathlib import Path
        from skycom.terminal_intent import plan,PlanValidationError
        broken=intent();broken['interaction']='none'
        raw=json.dumps(broken)
        with tempfile.TemporaryDirectory() as folder, patch('skycom.terminal_intent.ROOT',Path(folder)), patch('skycom.cli._chat',return_value=raw):
            with self.assertRaises(PlanValidationError) as failure:
                plan('terminal task',{'compute_model':'test'},allow_cache=False,patch='')
        self.assertEqual(failure.exception.evidence['response'],raw)
        self.assertEqual(failure.exception.evidence['plan']['interaction_request'],broken['interaction_request'])

    def test_no_action_sentinel_is_not_a_lost_requirement(self):
        p=intent();p.update(interaction='none',interaction_request='none')
        self.assertEqual(validate(p,{})['interaction_request'],'')
        p=intent();p.update(interaction='unsupported',interaction_request='none')
        self.assertEqual(validate(p,{})['interaction'],'unsupported')

    def test_cache_uses_execution_fields_not_explanatory_prose(self):
        import tempfile
        from pathlib import Path
        from skycom.terminal_intent import plan,write,key,SCHEMA_VERSION,runtime_fingerprint
        first=intent();second=intent();first['reason']='one explanation';second['reason']='another explanation'
        with tempfile.TemporaryDirectory() as folder,patch('skycom.terminal_intent.ROOT',Path(folder)),patch('skycom.cli._chat') as model:
            write(Path(folder)/'tasks'/(key('task')+'.json'),{'task':'task','attempts':[{'plan':p,'complete':True,'schema_version':SCHEMA_VERSION,'runtime_fingerprint':runtime_fingerprint(p)} for p in [first,second]]})
            result=plan('task',{})
            self.assertEqual(result['model_calls'],0)
            model.assert_not_called()

    def test_cache_does_not_survive_runtime_change(self):
        import tempfile,json
        from pathlib import Path
        from skycom.terminal_intent import plan,write,key,SCHEMA_VERSION
        p=intent()
        with tempfile.TemporaryDirectory() as folder,patch('skycom.terminal_intent.ROOT',Path(folder)),patch('skycom.terminal_intent.runtime_fingerprint',return_value='new-runtime'),patch('skycom.cli._chat',return_value=json.dumps(p)) as model:
            write(Path(folder)/'tasks'/(key('task')+'.json'),{'task':'task','attempts':[{'plan':p,'complete':True,'schema_version':SCHEMA_VERSION,'runtime_fingerprint':'old-runtime'}]*2})
            result=plan('task',{},patch='')
            self.assertEqual(result['model_calls'],1)
            model.assert_called_once()
