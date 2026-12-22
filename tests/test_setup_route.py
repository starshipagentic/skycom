import unittest
from unittest.mock import patch
from skycom import cli


class SetupRoute(unittest.TestCase):
    cfg=dict(cli.DEFAULTS,compute_provider='ollama',compute_model='remote-model',compute_endpoint='http://localhost:18099')

    def test_keep_verifies_original_route_without_install_or_save(self):
        cfg=dict(self.cfg)
        with patch.object(cli,'wiz_pick',return_value=0),patch.object(cli,'_setup_screen'),patch.object(cli.os,'read',return_value=b'x'),patch.object(cli,'wiz_wait',side_effect=lambda w,s,label,worker:worker({})),patch('skycom.preferences.check_local_model',return_value='remote-model'),patch.object(cli,'_chat',return_value='DONE: ready') as chat,patch.object(cli,'save_cfg') as save,patch.object(cli.shutil,'which',side_effect=AssertionError('must not enter local install')):
            cli.wizard(cfg,0,None)
        self.assertEqual(cfg,self.cfg)
        self.assertEqual(chat.call_args.args[0]['compute_endpoint'],'http://localhost:18099')
        save.assert_not_called()

    def test_failed_route_is_not_replaced_with_starter_model(self):
        cfg=dict(self.cfg)
        with patch.object(cli,'wiz_pick',return_value=0),patch.object(cli,'_setup_screen'),patch.object(cli.os,'read',return_value=b'x'),patch.object(cli,'wiz_wait',side_effect=lambda w,s,label,worker:worker({})),patch('skycom.preferences.check_local_model',side_effect=ValueError('offline')),patch.object(cli,'_chat') as chat,patch.object(cli,'save_cfg') as save:
            cli.wizard(cfg,0,None)
        self.assertEqual(cfg,self.cfg);chat.assert_not_called();save.assert_not_called()

    def test_model_tile_cannot_mix_local_name_with_remote_endpoint(self):
        index=next(i for i,t in enumerate(cli.TILES) if t[0]=='local_model')
        cfg=dict(self.cfg)
        with patch.object(cli,'wizard') as wizard,patch.object(cli,'cycle') as cycle:
            cli.act(cfg,index,0,None)
        wizard.assert_called_once_with(cfg,0,None);cycle.assert_not_called()
