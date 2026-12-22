import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from skycom import agent_checkpoint as checkpoints

class CheckpointTests(unittest.TestCase):
    def test_private_roundtrip_does_not_store_credentials_from_config(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(checkpoints,'ROOT',Path(folder)):
            ident=checkpoints.save('open calendar',[{'role':'user','content':'open calendar'}],[],{'compute_model':'local','api_key':'NEVER_STORE'})
            path=Path(folder)/(ident+'.json')
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            self.assertNotIn('NEVER_STORE',path.read_text())
            self.assertEqual(checkpoints.load(ident)['task'],'open calendar')
    def test_no_path_traversal(self):
        with self.assertRaises(ValueError):checkpoints.load('../secret')
