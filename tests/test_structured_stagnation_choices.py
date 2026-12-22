import json
import unittest
from skycom import structured, tasks
from test_structured import Bridge, CFG, SPEC, chat
import test_structured as base

class ChoiceTests(unittest.TestCase):
    setUp=base.StructuredTests.setUp
    tearDown=base.StructuredTests.tearDown
    task_id=base.StructuredTests.task_id

    def test_only_exhausted_value_is_removed_and_read_remains(self):
        obs={'id':'1','actions':[{'ref':'r9','label':'Orientation','tag':'select','type':'select-one','role':'', 'options':[{'value':'Landscape'},{'value':'Portrait'}]}]}
        key=structured.identity({'op':'select','ref':'r9','value':'Landscape'},obs)
        choices=structured.action_schema(obs,{},[key])['anyOf']
        select=next(c for c in choices if c['properties']['op']['enum']==['select'])
        self.assertEqual(select['properties']['value']['enum'],['Portrait'])
        self.assertTrue(any(c['properties']['op']['enum']==['read'] for c in choices))
        self.assertEqual(structured.action_schema(obs,{})['anyOf'][-1]['properties']['value']['enum'],['Landscape','Portrait'])

    def test_loop_moves_to_other_action_after_stagnation(self):
        class SelectBridge(Bridge):
            def __init__(self):super().__init__();self.selections=0
            def observe(self):
                obs=super().observe()
                obs['actions'].append({'ref':'r1','label':'Orientation','tag':'select','type':'select-one','role':'','options':[{'value':'Landscape','selected':True}]})
                return obs
            def execute(self,p):
                if p['op']=='select':self.selections+=1;return {'matched':True}
                return super().execute(p)
        bridge=SelectBridge()
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'observations' in state:return chat(cfg,messages)
            choices=cfg['response_schema']['anyOf']
            if any(c['properties']['op']['enum']==['select'] for c in choices):return json.dumps({'op':'select','ref':'r1','value':'Landscape'})
            return json.dumps({'op':'click','ref':'r0'})
        self.assertEqual(structured.start('Save details',CFG,8,SPEC,bridge,model),0)
        self.assertEqual(bridge.selections,2)
        self.assertEqual(bridge.writes,1)
        self.assertTrue(any(e['kind']=='action_choice_exhausted' for e in tasks.read(self.task_id())))

    def test_changed_page_restores_exhausted_choice(self):
        from unittest.mock import patch
        class ChangingBridge(Bridge):
            def __init__(self):super().__init__();self.selections=0;self.changed=False
            def observe(self):
                obs=super().observe()
                if self.changed and not self.saved:obs['text']='New page state permits another selection'
                obs['actions'].append({'ref':'r1','label':'Orientation','tag':'select','type':'select-one','role':'','options':[{'value':'Landscape','selected':True}]})
                return obs
            def execute(self,p):
                if p['op']=='select':
                    self.selections+=1
                    if self.changed:self.saved=True
                    return {'matched':True}
                return super().execute(p)
        bridge=ChangingBridge()
        original=tasks.Journal.append
        def append(journal,kind,**data):
            result=original(journal,kind,**data)
            if kind=='action_choice_exhausted':bridge.changed=True
            return result
        def model(cfg,messages):
            if len(messages)==1:return chat(cfg,messages)
            state=json.loads(messages[-1]['content'])
            if 'observations' in state:return chat(cfg,messages)
            self.assertTrue(any(c['properties']['op']['enum']==['select'] for c in cfg['response_schema']['anyOf']))
            return json.dumps({'op':'select','ref':'r1','value':'Landscape'})
        with patch.object(tasks.Journal,'append',append):
            self.assertEqual(structured.start('Save details',CFG,8,SPEC,bridge,model),0)
        self.assertEqual(bridge.selections,3)
        self.assertTrue(any(e['kind']=='action_choice_restored' for e in tasks.read(self.task_id())))
