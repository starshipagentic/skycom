import json,os,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from skycom.procedures import CATALOG,read_bindings,select

class BindingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'bindings.json';self.key='gmail-unsent-draft-v1'
        self.params={'profile':'P','account':'a@b','subject':'private-subject','body':'private-body'}
    def write(self,data,mode=0o600):self.path.write_text(json.dumps(data));self.path.chmod(mode)
    def test_exact_typed_bindings_loaded(self):
        self.write({self.key:self.params});self.assertEqual(read_bindings(self.path,[self.key]),{self.key:self.params})
    def test_world_readable_bindings_rejected(self):
        self.write({self.key:self.params},0o644)
        with self.assertRaisesRegex(ValueError,'owner-only'):read_bindings(self.path,[self.key])
    def test_extra_scope_and_unsupported_parameter_rejected(self):
        for data in [{self.key:self.params,'other':{}},{self.key:dict(self.params,to='recipient')}]:
            self.write(data)
            with self.assertRaises(ValueError):read_bindings(self.path,[self.key])
    def test_model_never_receives_prepared_draft_text(self):
        observed=[]
        def choose(rows,goal,**kw):observed.append((rows,goal));return 'CLICK:'+self.key
        facts=dict.fromkeys(CATALOG[self.key]['requires'],True)
        result=select(facts,SimpleNamespace(select=choose),'Create the prepared unsent draft',allowed_ids=[self.key],root=Path(self.tmp.name)/'receipts',parameters={self.key:self.params})
        self.assertEqual(result['id'],self.key)
        self.assertNotIn('private-',json.dumps(observed));self.assertIn('a@b',json.dumps(observed))
    def test_model_never_receives_query_or_output_path(self):
        key='gmail-search-v1';observed=[]
        def choose(rows,goal,**kw):observed.append(rows);return 'CLICK:'+key
        facts=dict.fromkeys(CATALOG[key]['requires'],True)
        select(facts,SimpleNamespace(select=choose),'Search using prepared query',allowed_ids=[key],root=Path(self.tmp.name)/'receipts',parameters={key:dict(profile='P',account='a@b',query='private-query',output_path='/private-result-path')})
        self.assertNotIn('private-',json.dumps(observed))

    def test_requested_send_never_falls_through_to_search_recipe(self):
        key='gmail-search-v1';calls=[]
        def choose(rows,goal,**kwargs):
            calls.append(rows);return 'CLICK:gmail-send'
        facts=dict.fromkeys(CATALOG[key]['requires'],True)
        result=select(facts,SimpleNamespace(select=choose),'Send an email',allowed_ids=[key],root=Path(self.tmp.name)/'receipts',parameters={key:dict(profile='P',account='a@b',query='private-query',output_path='/private-path')})
        self.assertIsNone(result);self.assertEqual(len(calls),1)

    def test_installer_launch_intent_reaches_model_and_frozen_bindings(self):
        from skycom.procedures import parameters_for,decision_bindings,bindings_digest
        key='ente-auth-install-check-v1'
        baseline=parameters_for(key,{'download':False})
        launch=parameters_for(key,{'download':False,'launch':True})
        self.assertEqual(decision_bindings(key,baseline),{'download':False,'launch':False})
        self.assertEqual(decision_bindings(key,launch),{'download':False,'launch':True})
        self.assertNotEqual(bindings_digest({key:baseline}),bindings_digest({key:launch}))
        self.write({key:baseline});frozen=bindings_digest(read_bindings(self.path,[key]))
        self.write({key:launch})
        with self.assertRaisesRegex(ValueError,'changed'):read_bindings(self.path,[key],frozen)

    def test_installer_candidate_describes_bound_behavior_not_optional_capability(self):
        key='ente-auth-install-check-v1';facts=dict.fromkeys(CATALOG[key]['requires'],True)
        labels=[]
        def choose(rows,goal,**kw):labels.append(next(r['label'] for r in rows if r['node']==key));return 'CLICK:none'
        for launch in (False,True):
            select(facts,SimpleNamespace(select=choose),'Install Ente',allowed_ids=[key],root=Path(self.tmp.name)/'receipts',parameters={key:{'download':False,'launch':launch}})
        self.assertIn('does NOT launch',labels[0]);self.assertIn('verify a window, and close it',labels[1])
