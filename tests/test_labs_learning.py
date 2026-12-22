import unittest
from skycom.labs_learning import retain


def trial(case, complete, clean=None):
    return {'variant':case,'status':'finished','result':{'metrics':{'complete':complete,'clean':complete if clean is None else clean}}}


class RetentionTests(unittest.TestCase):
    def test_gain_cannot_hide_lost_ability(self):
        self.assertFalse(retain([trial('a',True),trial('b',False)], [trial('a',False),trial('b',True)]))
    def test_equal_is_not_learning(self):
        rows=[trial('a',True),trial('b',False)]
        self.assertFalse(retain(rows,rows))
    def test_recovery_improvement_can_be_retained(self):
        self.assertTrue(retain([trial('a',True,False)], [trial('a',True,True)]))
    def test_missing_or_blocked_evidence_cannot_be_retained(self):
        self.assertFalse(retain([trial('a',False)],[]))
        self.assertFalse(retain([dict(trial('a',False),status='blocked')],[trial('a',True)]))
    def test_repeat_counts_must_match_per_task(self):
        self.assertFalse(retain([trial('a',False),trial('a',False),trial('b',False)],
                                [trial('a',True),trial('b',True),trial('b',True)]))

class NoChangeTests(unittest.TestCase):
    def test_repeated_baseline_cannot_claim_learning(self):
        from skycom.labs_compare import compare
        def row(arm, clean):
            return {'model':'gemma4','arm':arm,'variant':'v','repeat':0,'status':'finished',
                    'result':{'seconds':1,'metrics':{'complete':True,'clean':clean}}}
        report={'trials':[row('lab1-fixed',False),row('lab1-learning',True)],
                'development':[{'model':'gemma4','arm':'lab1-learning','instruction_changed':False}]}
        result=compare(report)[0]
        self.assertFalse(result['provisional_signal'])
        self.assertFalse(result['instruction_changed'])

class PairedEvidenceTests(unittest.TestCase):
    def test_small_gains_are_not_certain(self):
        from skycom.labs_compare import paired_tail
        self.assertEqual(paired_tail(0,0),1)
        self.assertEqual(paired_tail(3,0),.125)
        self.assertEqual(paired_tail(2,2),.6875)

class RuntimeProposalTests(unittest.TestCase):
    def test_only_qualified_settings_are_accepted(self):
        from unittest.mock import patch
        from skycom.labs_learning import runtime_proposal
        import json
        cfg={'compute_model':'test'}
        good={'hypothesis':'test','abstain':False,'runtime':{'enable_thinking':'off','response_tokens':1024}}
        with patch('skycom.cli._chat',return_value=json.dumps(good)):
            self.assertEqual(runtime_proposal(cfg,[],[],None,[])['runtime'],good['runtime'])
        bad={**good,'runtime':dict(good['runtime'],safety='off')}
        with patch('skycom.cli._chat',return_value=json.dumps(bad)):
            with self.assertRaises(ValueError):runtime_proposal(cfg,[],[],None,[])

class TransportEvidenceTests(unittest.TestCase):
    def test_usage_does_not_log_response_or_credentials(self):
        import tempfile,json
        from pathlib import Path
        from skycom.labs_transport import measured
        with tempfile.TemporaryDirectory() as root:
            dest=Path(root)/'usage.jsonl'
            response={'choices':[{'finish_reason':'length','message':{'content':'secret text','reasoning_content':'private reasoning'}}],
                      'usage':{'prompt_tokens':100,'completion_tokens':512}}
            wrapped=measured(lambda *a,**kw:response,dest)
            self.assertIs(wrapped('http://localhost/v1/chat/completions'),response)
            text=dest.read_text();self.assertNotIn('secret text',text);self.assertNotIn('private reasoning',text)
            row=json.loads(text);self.assertEqual(row['completion_tokens'],512);self.assertEqual(row['finish_reason'],'length')

class QualificationTests(unittest.TestCase):
    def test_no_confirmation_or_incomplete_matrix_never_qualifies(self):
        import tempfile
        from pathlib import Path
        from skycom.labs_learning import qualify_confirmation
        with tempfile.TemporaryDirectory() as root:
            plan={'route':{'compute_model':'test'},'checkpoint':'test'}
            report={'trials':[],'confirmation_source':{'sha256':'test'}}
            self.assertFalse(qualify_confirmation(Path(root),report,plan)['confirmed_on_known_templates'])

class CumulativeLearningTests(unittest.TestCase):
    def test_new_instruction_keeps_learned_runtime(self):
        from skycom.labs_learning import combine_strategy
        old={'instruction':'old','runtime':{'enable_thinking':'off','response_tokens':1024}}
        new=combine_strategy(old,{'instruction':'new'},'instruction')
        self.assertEqual(new['runtime'],old['runtime']);self.assertEqual(new['instruction'],'new');self.assertEqual(old['instruction'],'old')
    def test_new_runtime_keeps_learned_instruction(self):
        from skycom.labs_learning import combine_strategy
        new=combine_strategy({'instruction':'keep fields','runtime':{}},{'runtime':{'enable_thinking':'off','response_tokens':1024}},'runtime')
        self.assertEqual(new['instruction'],'keep fields')
