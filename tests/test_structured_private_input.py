import json
import unittest
from skycom.structured import action_schema,parse
from skycom.tasks import private_scope,register_private_value,redact


class StructuredPrivateInputTests(unittest.TestCase):
    def setUp(self):
        self.obs={'id':'fresh','actions':[{'ref':'r0','tag':'input','type':'password'},{'ref':'r1','tag':'input','type':'text'}]}

    def test_private_action_only_with_runtime_channel(self):
        self.assertNotIn('private_fill',json.dumps(action_schema(self.obs,{})))
        variants=action_schema(self.obs,{'_private_input_available':True})['anyOf']
        private=[v for v in variants if v['properties']['op']['enum']==['private_fill']]
        self.assertEqual(len(private),1)
        self.assertEqual(private[0]['properties']['ref']['enum'],['r0'])
        self.assertNotIn('value',private[0]['properties'])

    def test_no_secret_value_or_nonpassword_target(self):
        self.assertEqual(parse('{"op":"private_fill","ref":"r0"}',self.obs)['observation_id'],'fresh')
        for action in [{'op':'private_fill','ref':'r1'},{'op':'private_fill','ref':'r0','value':'not-permitted'}]:
            with self.assertRaises(ValueError):parse(json.dumps(action),self.obs)

    def test_runtime_redaction_scope_is_not_persistent(self):
        secret='SYNTHETIC_PRIVATE_SENTINEL'
        with private_scope():
            register_private_value(secret)
            self.assertNotIn(secret,json.dumps(redact({'text':'Echo '+secret,'actions':[{'label':secret}]})))
        self.assertEqual(redact(secret),secret)
