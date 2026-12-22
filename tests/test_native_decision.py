import copy
import unittest
from skycom.native_decision import request_body, parse, choose


class NativeJEVTests(unittest.TestCase):
    def setUp(self):
        self.actions = [{'node':'e0','kind':'click','label':'Light','role':'AXButton'},
                        {'node':'e1','kind':'fill','label':'Search','role':'AXTextField'}]
        self.body = request_body(self.actions,'Select Light',None,'model')

    def raw(self, choice='CLICK:e0', probability=.8):
        return {'model':'model','usage':{'cached_tokens':0},'results':[{'fields':{'selection':{'value':choice,'probability':probability,'tree':True}}}]}

    def test_operation_and_target_are_one_compatible_choice(self):
        choices=self.body['schema']['selection']['choices']
        self.assertIn('CLICK:e0',choices)
        self.assertIn('TYPE_TEXT:e1',choices)
        self.assertNotIn('TYPE_TEXT:e0',choices)
        self.assertEqual(parse(self.raw(),self.body),('CLICK:e0',.8))

    def test_unoffered_operation_target_and_invalid_probability_rejected(self):
        for raw in [self.raw('CLICK:invented'),self.raw('TYPE_TEXT:e0'),self.raw(probability=float('nan')),
                    self.raw(probability=True),self.raw(probability=1.1)]:
            with self.assertRaises(ValueError):parse(raw,self.body)

    def test_generative_or_wrong_model_response_cannot_dispatch(self):
        for mutate in [lambda r:r.update(model='other'),
                       lambda r:r['results'][0]['fields']['selection'].update(tree=False),
                       lambda r:r['usage'].update(cached_tokens=1)]:
            raw=self.raw();mutate(raw)
            with self.assertRaises(ValueError):parse(raw,self.body)

    def test_no_silent_candidate_truncation_or_duplicate_handles(self):
        with self.assertRaises(ValueError):request_body(self.actions*2,'goal',None,'m')
        with self.assertRaises(ValueError):request_body([dict(self.actions[0],node=str(i)) for i in range(253)],'goal',None,'m')

    def test_no_remote_endpoint_or_implicit_model(self):
        for url in ['https://example.com','http://192.168.1.1:8080','http://user:password@localhost']:
            with self.assertRaises(ValueError):choose(url,self.actions,'goal',model='m')
        with self.assertRaises(ValueError):choose('http://127.0.0.1:9',self.actions,'goal')

    def test_unexpected_fields_and_multiple_context_results_rejected(self):
        raw=self.raw();raw['results'].append(copy.deepcopy(raw['results'][0]))
        with self.assertRaises(ValueError):parse(raw,self.body)
        raw=self.raw();raw['results'][0]['fields']['extra']={}
        with self.assertRaises(ValueError):parse(raw,self.body)


if __name__=='__main__':unittest.main()
