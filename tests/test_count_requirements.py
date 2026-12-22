import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'bench'))
import count_requirements as counts


class CountRequirementTests(unittest.TestCase):
    def test_selection_cannot_see_outcomes_or_receipts(self):
        records=[{'operation':'click','observed_target':['Commit','button','submit'],
                  'observed_after':'SECRET OUTCOME','receipt_sequences':[32]}]
        def chat(cfg,messages):
            self.assertNotIn('SECRET OUTCOME',json.dumps(messages))
            self.assertNotIn('receipt_sequences',json.dumps(messages))
            return '{"a0":"unknown"}'
        result=counts.select({'event_quote':'Save'},records,{},chat)
        self.assertFalse(result['selection_complete']);self.assertEqual(result['selected'],[])

    def test_every_action_must_be_classified(self):
        records=[{'operation':'click','observed_target':['Save']}]
        with self.assertRaises(ValueError):counts.select({},records,{},lambda *_:'{}')

    def test_identical_visible_targets_share_relevance_but_keep_every_attempt(self):
        records=[{'operation':'click','observed_target':['Commit','button','submit'],'receipt_sequences':[2]},
                 {'operation':'fill','observed_target':['Slug','input','text']},
                 {'operation':'click','observed_target':['Commit','button','submit'],'receipt_sequences':[]}]
        def chat(cfg,messages):
            inventory=json.loads(messages[-1]['content'])['actions']
            self.assertEqual(len(inventory),2)
            return '{"a0":"relevant","a1":"irrelevant"}'
        result=counts.select({},records,{},chat)
        self.assertEqual(result['selected'],[records[0],records[2]])
        self.assertEqual(result['groups'],{'a0':[0,2],'a1':[1]})
        self.assertTrue(result['selection_complete'])

    def test_source_quote_and_bounds_are_validated(self):
        item={'task_quote':'Save once','event_quote':'Save','unit':'successful_effect','minimum':1,'maximum':1,'condition_quote':''}
        raw=lambda:json.dumps({'constraints':[item]})
        self.assertEqual(len(counts.validate('Save once',raw())),1)
        with self.assertRaises(ValueError):counts.validate('Save twice',raw())
        item['event_quote']='invented action'
        with self.assertRaises(ValueError):counts.validate('Save once',raw())
        item['event_quote']='Save'
        item['minimum']=True
        with self.assertRaises(ValueError):counts.validate('Save once',raw())


if __name__=='__main__':unittest.main()
