import contextlib
import io
import unittest
from unittest.mock import patch
from skycom import cli


class ThinkingConfigurationTests(unittest.TestCase):
    def configure(self, options, answer='DONE: ready', model='gemma'):
        cfg=dict(cli.DEFAULTS,compute_provider='openai-local',compute_model=model,
                 compute_endpoint='http://127.0.0.1:9999',enable_thinking='off')
        with patch.object(cli,'load_cfg',return_value=cfg), \
             patch.object(cli,'openai_model_available',return_value=True), \
             patch.object(cli,'_chat',return_value=answer) as chat, \
             patch.object(cli,'save_cfg') as save, contextlib.redirect_stdout(io.StringIO()):
            result=cli.configure_main(['--provider','openai-local','--model','gemma',
                '--endpoint','http://127.0.0.1:9999']+options)
        return result,chat,save

    def test_option_is_verified_before_persistence(self):
        result,chat,save=self.configure(['--thinking','off'])
        self.assertEqual(result,0)
        self.assertEqual(chat.call_args.args[0]['enable_thinking'],'off')
        self.assertEqual(save.call_args.args[0]['enable_thinking'],'off')
        result,chat,save=self.configure(['--thinking','off'],answer='<|channel>thought')
        self.assertEqual(result,1);save.assert_not_called()

    def test_default_restores_runtime_and_model_change_drops_stale_option(self):
        for options,model in [(['--thinking','runtime'],'gemma'),([], 'different-model')]:
            with self.subTest(options=options,model=model):
                result,chat,save=self.configure(options,model=model)
                self.assertEqual(result,0)
                self.assertNotIn('enable_thinking',chat.call_args.args[0])
                self.assertNotIn('enable_thinking',save.call_args.args[0])

    def test_same_route_preserves_existing_option(self):
        result,chat,save=self.configure([])
        self.assertEqual(result,0)
        self.assertEqual(save.call_args.args[0]['enable_thinking'],'off')

    def test_saved_setting_survives_real_config_round_trip(self):
        import tempfile,json
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory, patch.object(cli,'CFG_PATH',Path(directory)/'skycom.conf'):
            cli.save_cfg(dict(cli.DEFAULTS,compute_provider='openai-local',compute_model='gemma',enable_thinking='off'))
            loaded=cli.load_cfg()
            with patch.object(cli,'http_json',return_value={'choices':[{'message':{'content':'DONE: ready'}}]}) as request:
                cli._chat_once(loaded,[])
            self.assertIs(json.loads(request.call_args.kwargs['data'])['chat_template_kwargs']['enable_thinking'],False)
