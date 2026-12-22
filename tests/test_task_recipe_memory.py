import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from skycom import task_recipe_memory as memory

class RecipeMemoryTests(unittest.TestCase):
    def test_only_verified_procedure_is_retained_and_source_checked(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(memory,'ROOT',Path(folder)):
            command='skycom procedure run chrome-outlook-calendar-v1 --profile-label "Travis (Person 2)" --durable'
            failed=json.dumps({'task_id':'fixture','status':'unfinished'})
            self.assertFalse(memory.remember('task',command,failed,0))
            self.assertIsNone(memory.recall('task'))
            passed=json.dumps({'task_id':'fixture','status':'verified'})
            self.assertTrue(memory.remember('task',command,passed,0))
            self.assertEqual(memory.recall('task')['profile'],'Travis (Person 2)')
            self.assertIsNone(memory.recall('different task'))
            with patch('skycom.procedure_history.fingerprint',return_value='changed'):
                self.assertIsNone(memory.recall('task'))
    def test_arbitrary_command_cannot_seed_memory(self):
        self.assertFalse(memory.remember('task','echo fake',json.dumps({'status':'verified','task_id':'fake'}),0))
