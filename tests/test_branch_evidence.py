import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
import branch_evidence as logic


class BranchEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.plan={'branches':[{'facts':[{'statement':'Primary saved','task_quote':'primary'}]},
                               {'facts':[{'statement':'Primary unavailable','task_quote':'unavailable'},
                                         {'statement':'Fallback saved','task_quote':'fallback'}]}]}
        self.obs=['primary saved','primary unavailable','fallback saved']

    def answer(self,states):
        return json.dumps({key:{'state':state,'evidence_index':None if state=='unknown' else i,
                               'quote':'' if state=='unknown' else self.obs[i]}
                           for i,(key,state) in enumerate(zip(logic.facts(self.plan),states))})

    def test_fallback_requires_both_condition_and_result(self):
        self.assertFalse(logic.evaluate(self.plan,self.obs,self.answer(['unknown','unknown','supported']))['complete'])
        self.assertFalse(logic.evaluate(self.plan,self.obs,self.answer(['unknown','supported','unknown']))['complete'])
        self.assertTrue(logic.evaluate(self.plan,self.obs,self.answer(['unknown','supported','supported']))['complete'])
        self.assertTrue(logic.evaluate(self.plan,self.obs,self.answer(['supported','unknown','unknown']))['complete'])

    def test_missing_or_fabricated_evidence_cannot_complete(self):
        answer=json.loads(self.answer(['unknown','supported','supported']))
        answer['b1f1']['quote']='fabricated success'
        with self.assertRaises(ValueError):logic.evaluate(self.plan,self.obs,json.dumps(answer))
        answer.pop('b1f1')
        with self.assertRaises(ValueError):logic.evaluate(self.plan,self.obs,json.dumps(answer))

    def test_empty_branch_and_unanchored_fact_are_rejected(self):
        with self.assertRaises(ValueError):logic.validate_plan('task',json.dumps({'branches':[{'facts':[]}]}))
        with self.assertRaises(ValueError):logic.validate_plan('unrelated task',json.dumps(self.plan))
        self.assertEqual(logic.validate_plan('primary unavailable fallback',json.dumps(self.plan)),self.plan)

    def test_separate_requests_expose_only_one_fact_and_restore_original_keys(self):
        requests=[]; recorded=[]
        def chat(cfg,messages):
            request=json.loads(messages[-1]['content']);requests.append(request)
            self.assertEqual(list(request['facts']),['b0f0'])
            self.assertEqual(request['task'],'original task')
            return json.dumps({'b0f0':{'state':'unknown','evidence_index':None,'quote':''}})
        raw=logic.read_facts_separately('original task',self.plan,self.obs,{},chat,
                                       lambda key,value:recorded.append((key,value)))
        self.assertEqual(len(requests),3)
        self.assertEqual([r['facts']['b0f0'] for r in requests],list(logic.facts(self.plan).values()))
        self.assertEqual(list(json.loads(raw)),list(logic.facts(self.plan)))
        self.assertFalse(logic.evaluate(self.plan,self.obs,raw)['complete'])
        self.assertEqual(len(recorded),3)

    def test_invalid_individual_response_is_recorded_before_rejection(self):
        recorded=[]
        def chat(cfg,messages):
            return json.dumps({'b0f0':{'state':'supported','evidence_index':0,'quote':'invented'}})
        with self.assertRaises(ValueError):
            logic.read_facts_separately('original task',self.plan,self.obs,{},chat,
                                        lambda key,value:recorded.append((key,value)))
        self.assertEqual(len(recorded),1)
