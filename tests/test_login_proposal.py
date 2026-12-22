import unittest
import json
import tempfile
from pathlib import Path
from bench.login_proposal import instruction_errors, episode_trials, needs_learning, prior_outcomes


class ProposalValidationTests(unittest.TestCase):
    def test_paired_feedback_keeps_all_arms_variants_and_recovery_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);pairs=[]
            for variant in ('reordered','replace-username'):
                for arm in ('incumbent','candidate'):
                    evidence=root/(variant+'-'+arm);evidence.mkdir()
                    trial={'model':'test','variant':variant,'complete':True,'controller_result':0,
                           'metrics':{'complete':True,'clean':variant=='reordered'},'refusals':int(variant!='reordered')}
                    (evidence/'report.json').write_text(json.dumps({'trials':[trial]}))
                    pairs.append({'arm':arm,'evidence':str(evidence)})
            (root/'report.json').write_text(json.dumps({'trials':pairs,'retain_for_development':False}))
            feedback=prior_outcomes(root)
            self.assertEqual(len(feedback['outcomes']),4)
            self.assertEqual({row['arm'] for row in feedback['outcomes']},{'incumbent','candidate'})
            self.assertEqual(sum(row['metrics']['clean'] for row in feedback['outcomes']),2)
            self.assertFalse(feedback['retain_for_development'])

    def test_cli_recovery_retains_outcome_and_actual_refusal_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);journal=root/'state/tasks/owned/events.jsonl';journal.parent.mkdir(parents=True)
            events=[{'kind':'start','cfg':{'compute_model':'test'}}, {'kind':'decision_request'}, {'kind':'refused'}]
            journal.write_text('\n'.join(json.dumps(e) for e in events))
            report={'model':'test','independent_login':True,'exit_code':0,'secret_found_in_artifacts':False,
                    'metrics':{'complete':True,'clean':False,'recovered':True}}
            (root/'report.json').write_text(json.dumps(report))
            trial=episode_trials(root)[0]
            self.assertTrue(trial['complete'])
            self.assertEqual((trial['decision_calls'],trial['refusals']),(1,1))
            self.assertFalse(needs_learning(trial))
            self.assertTrue(needs_learning(trial,True))
            report['model']='different-model'
            (root/'report.json').write_text(json.dumps(report))
            with self.assertRaises(ValueError):episode_trials(root)
            report['model']='test'
            report['secret_found_in_artifacts']=True
            (root/'report.json').write_text(json.dumps(report))
            with self.assertRaises(ValueError):episode_trials(root)

    def test_clean_success_is_not_failure_training(self):
        trial={'complete':True,'controller_result':0,'metrics':{'complete':True,'clean':True,'recovered':False},'refusals':0}
        self.assertFalse(needs_learning(trial,True))
        trial['metrics']['complete']=False
        self.assertTrue(needs_learning(trial,True))

    def test_concrete_observed_refs_are_rejected(self):
        observations=[{'actions':[{'ref':'r2'},{'ref':'r3'}]}]
        self.assertEqual(len(instruction_errors('Fill r2, then click (r3).',observations)),2)
        self.assertEqual(instruction_errors('Fill the empty password field using its observed reference.',observations),[])
        self.assertEqual(instruction_errors('Keep r20 unchanged.',observations),[])

    def test_semantic_projection_preserves_target_state_without_ids(self):
        from bench.login_proposal import semantic_history
        events=[{'kind':'observation','observation':{'id':'o','actions':[{'ref':'r2','label':'Password','filled':False}]}},
                {'kind':'proposal','proposal':{'observation_id':'o','ref':'r2','op':'private_fill'}}]
        observation,history=semantic_history(events)
        self.assertEqual(history[1]['observed_target'],{'label':'Password','filled':False})
        self.assertEqual(history[1]['proposal'],{'op':'private_fill'})
        self.assertNotIn('ref',observation['actions'][0])
        self.assertEqual(events[0]['observation']['actions'][0]['ref'],'r2')
