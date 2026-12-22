import copy
import unittest
from bench.audit_official import check_receipt


class EvidenceAuditTests(unittest.TestCase):
    def test_pass_requires_actual_outcome_and_restoration(self):
        row={'case':'form-save','status':'passed','mode':'direct','verified':False,'restored':False,
             'server_receipt':{'name':'Mira Vale','count':2}}
        errors=check_receipt(row)
        self.assertEqual(len(errors),3)

    def test_click_receipt_cannot_substitute_for_correct_profile(self):
        row={'case':'chrome-travis-warm','status':'passed','mode':'direct','verified':True,'restored':True,
             'target_profile':'Travis','observed_profile':'wrong','pid':4,'proof':{'pid':9}}
        self.assertEqual(len(check_receipt(row)),2)

    def test_valid_native_response_and_gpu_proof(self):
        from skycom.native_decision import request_body
        req=request_body([{'node':'a','kind':'click','label':'Save'}],'Save',None,'m')
        response={'model':'m','usage':{'cached_tokens':0},'results':[{'fields':{'selection':{'value':'CLICK:a','probability':.8,'tree':True}}}]}
        row={'case':'replay-untrusted','status':'passed','mode':'jev-tree','model':'m','verified':True,'restored':True,
             'runtime':{'model_sha256':'a'*64,'runtime_sha256':'b'*64,'gpu_evidence':['offloaded 24/24 layers to GPU']},
             'events':[{'kind':'decision','choice':'CLICK:a','evidence':{'request':req,'response':response}}]}
        self.assertEqual(check_receipt(row),[])
        bad=copy.deepcopy(row);bad['events'][0]['evidence']['response']['model']='other'
        self.assertTrue(any('identity' in e for e in check_receipt(bad)))
        bad=copy.deepcopy(row);bad['events'][0]['evidence']['response']['results'][0]['fields']['selection']['tree']=False
        self.assertTrue(any('tree' in e for e in check_receipt(bad)))


if __name__=='__main__':unittest.main()
