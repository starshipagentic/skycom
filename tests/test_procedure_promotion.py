import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from skycom import procedure_promotion as p
from skycom.procedures import CATALOG

class PromotionTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.root=Path(self.tmp.name)/'receipts';self.key='keychain-disposable-roundtrip-v1';self.procedure=CATALOG[self.key];self.qid='a'*32
  folder=p.qualifications(self.root);folder.mkdir(parents=True);self.evidence=folder/(self.qid+'.json');self.evidence.write_text('{"qualified":true}')
  self.review=Path(self.tmp.name)/'review.json';self.review.write_text(json.dumps(dict(procedure=self.key,version=1,source_fingerprint='source',qualification_id=self.qid,decision='approve',reviewer='test',rationale='fixture review')));self.review.chmod(0o600)
  for name,value in [('fingerprint','source'),('suite_identity','suite'),('qualification_status',{'qualified':True,'qualification_id':self.qid}),('health',{'quarantined':False})]:
   mock=patch.object(p,name,return_value=value);mock.start();self.addCleanup(mock.stop)
 def test_reviewed_release_is_immutable_and_evidence_changes_invalidate(self):
  result=p.promote(self.key,self.review,root=self.root);self.assertTrue(result['promoted'])
  with self.assertRaisesRegex(ValueError,'higher reviewed version'):p.promote(self.key,self.review,root=self.root)
  self.evidence.write_text('changed');self.assertFalse(p.status(self.procedure,self.root)['promoted'])
 def test_failed_admission_and_wrong_review_never_promote(self):
  with patch.object(p,'qualification_status',return_value={'qualified':False}):
   with self.assertRaises(ValueError):p.promote(self.key,self.review,root=self.root)
  review=json.loads(self.review.read_text());review['source_fingerprint']='old';self.review.write_text(json.dumps(review))
  with self.assertRaises(ValueError):p.promote(self.key,self.review,root=self.root)
  self.assertFalse(p.directory(self.root).exists())
 def test_changed_source_or_quarantine_revokes_dispatch_eligibility(self):
  p.promote(self.key,self.review,root=self.root)
  with patch.object(p,'fingerprint',return_value='new'):self.assertFalse(p.status(self.procedure,self.root)['promoted'])
  with patch.object(p,'health',return_value={'quarantined':True}):self.assertFalse(p.status(self.procedure,self.root)['promoted'])
 def test_changed_review_is_not_accepted(self):
  p.promote(self.key,self.review,root=self.root)
  path=next(p.directory(self.root).glob('*.json'));record=json.loads(path.read_text());record['review']['decision']='reject';path.write_text(json.dumps(record))
  self.assertFalse(p.status(self.procedure,self.root)['promoted'])

 def test_console_release_is_profile_scoped_but_other_profile_is_not_admitted(self):
  key='chrome-console-capture-v1';procedure=CATALOG[key]
  review=json.loads(self.review.read_text());review.update(procedure=key,version=procedure['version']);self.review.write_text(json.dumps(review))
  result=p.promote(key,self.review,root=self.root,parameters={'profile':'Travis'})
  self.assertTrue(result['promoted'])
  actual={'profile':'Travis','tab_id':123,'output_path':'/unused/new-private-file'}
  self.assertTrue(p.status(procedure,self.root,parameters=actual)['promoted'])
  self.assertFalse(p.status(procedure,self.root,parameters=dict(actual,profile='Other'))['promoted'])
 def test_same_recipe_new_suite_requires_fresh_review_but_can_renew(self):
  old=p.promote(self.key,self.review,root=self.root)
  with patch.object(p,'suite_identity',return_value='new-suite'):
   renewed=p.promote(self.key,self.review,root=self.root)
   self.assertTrue(renewed['promoted']);self.assertNotEqual(old['promotion_id'],renewed['promotion_id'])
  self.assertEqual(len(list(p.directory(self.root).glob('*.json'))),2)
