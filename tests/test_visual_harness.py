import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest
import json
from unittest.mock import patch
from types import SimpleNamespace
from skycom import structured

spec=importlib.util.spec_from_file_location('visual_harness',Path(__file__).resolve().parents[1]/'bench/visual_controller_journey.py')
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)


class VisualHarnessTests(unittest.TestCase):
    def test_retry_review_preserves_legitimate_repetition_and_validates_evidence(self):
        class Journal:
            events=[]
            def append(self,kind,**data):self.events.append(dict(data,kind=kind))
        prior=[{'target_description':'zoom in','readback_id':'r1','dispatched':True}]
        obs={'id':'current','text':'Zoom 110%','actions':[]}
        cfg={'compute_model':'fixture'}
        with patch.object(structured,'acknowledged_visual_actions',return_value=prior),patch('skycom.cli.model_route',return_value='local'):
            for answer in [{'repeat':True,'evidence':'Zoom 110%','reason':'User requested two zoom steps'},
                           {'repeat':False,'evidence':'Zoom 110%','reason':'Requested zoom reached'}]:
                journal=Journal();journal.events=[]
                def model(*args):return json.dumps(answer)
                got=structured.review_visual_retry(journal,cfg,model,'Zoom twice',{'value':'ZOOM IN'},obs)
                self.assertEqual(got,answer)
                # A fresh observation ID does not erase the same-state decision.
                with patch.object(structured,'fingerprint',wraps=structured.fingerprint):
                    got=structured.review_visual_retry(journal,cfg,lambda *a: self.fail('repeated review'), 'Zoom twice',{'value':'zoom in'},dict(obs,id='new'))
                    self.assertEqual(got,answer)
            journal=Journal();journal.events=[]
            with self.assertRaisesRegex(ValueError,'exact current-page'):
                structured.review_visual_retry(journal,cfg,lambda *a:json.dumps({'repeat':True,'evidence':'Invented','reason':'retry'}),'Zoom twice',{'value':'zoom in'},obs)
    def test_assessor_action_context_requires_dispatched_receipt_and_readback(self):
        events=[{'kind':'dispatch','seq':1,'proposal':{'op':'visual_click','value':'save icon'}},
                {'kind':'receipt','dispatch':1,'result':{'dispatched':True}}]
        journal=SimpleNamespace(events=events)
        self.assertEqual(structured.acknowledged_visual_actions(journal),[])
        events.append({'kind':'settled','dispatch':1,'evidence':'obs2','method':'acknowledgement-and-readback'})
        self.assertEqual(structured.acknowledged_visual_actions(journal),[{'target_description':'save icon','readback_id':'obs2','dispatched':True}])
        events[1]['result']['dispatched']=False
        self.assertEqual(structured.acknowledged_visual_actions(journal),[])
    def test_named_repeat_requires_acknowledgement_readback_and_same_page(self):
        obs={'id':'readback','url':'http://fixture/editor','text':'Save failed','actions':[{'ref':'r0','label':'Save','tag':'button','type':'submit'}]}
        proposal={'op':'click','ref':'r0'}
        events=[{'kind':'dispatch','seq':1,'proposal':proposal,'identity':structured.identity(proposal,obs)},
                {'kind':'receipt','dispatch':1,'result':{'dispatched':True}},
                {'kind':'observation','observation':obs}]
        journal=SimpleNamespace(events=events)
        self.assertEqual(structured.acknowledged_named_clicks(journal,proposal,obs),[])
        events.append({'kind':'settled','dispatch':1,'evidence':'readback','method':'acknowledgement-and-readback'})
        self.assertEqual(len(structured.acknowledged_named_clicks(journal,proposal,obs)),1)
        self.assertEqual(structured.acknowledged_named_clicks(journal,proposal,dict(obs,url='http://fixture/other')),[])
        events[1]['result']['dispatched']=False
        self.assertEqual(structured.acknowledged_named_clicks(journal,proposal,obs),[])

    def test_named_retry_caches_same_state_but_rechecks_changed_evidence(self):
        class Journal:
            def __init__(self):self.events=[]
            def append(self,kind,**data):self.events.append(dict(data,kind=kind))
        prior=[{'target_description':['Save','button','submit',None],'readback_id':'prior','dispatched':True}]
        obs={'id':'now','url':'http://fixture/editor','text':'Read-only account','actions':[{'ref':'r0','label':'Save','tag':'button','type':'submit'}]}
        proposal={'op':'click','ref':'r0'}
        journal=Journal();cfg={'compute_model':'fixture'}
        with patch.object(structured,'acknowledged_named_clicks',return_value=prior),patch('skycom.cli.model_route',return_value='local'):
            no={'repeat':False,'evidence':'Read-only account','reason':'Permission must change first'}
            self.assertEqual(structured.review_named_retry(journal,cfg,lambda *a:json.dumps(no),'Save',proposal,obs),no)
            self.assertEqual(structured.review_named_retry(journal,cfg,lambda *a:self.fail('cached review repeated'),'Save',proposal,dict(obs,id='new')),no)
            yes={'repeat':True,'evidence':'Temporary error; retry now','reason':'The service invites a retry'}
            changed=dict(obs,id='later',text='Temporary error; retry now')
            self.assertEqual(structured.review_named_retry(journal,cfg,lambda *a:json.dumps(yes),'Save',proposal,changed),yes)
            with self.assertRaisesRegex(ValueError,'exact current-page'):
                structured.review_named_retry(Journal(),cfg,lambda *a:json.dumps(dict(yes,evidence='invented')),'Save',proposal,changed)

    def test_timeout_keeps_output_and_reaps_worker(self):
        result=harness.run_worker([sys.executable,'-u','-c',
            "import os,time; print(os.getpid(),flush=True); print('started',flush=True); time.sleep(30)"],os.environ.copy(),.5)
        self.assertTrue(result['timed_out'])
        self.assertIsNone(result['exit'])
        self.assertIn('started',result['transcript'])
        with self.assertRaises(ProcessLookupError):os.kill(int(result['transcript'].splitlines()[0]),0)

    def test_partial_journal_keeps_valid_events_and_reports_damage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/'state/tasks/example/events.jsonl'
            path.parent.mkdir(parents=True);path.write_text('{"kind":"dispatch"}\n{"partial":')
            paths,events,errors=harness.read_events(root)
            self.assertEqual(paths,[path]);self.assertEqual(events,[{'kind':'dispatch'}])
            self.assertEqual(errors,[{'task':'example','line':2,'error':'invalid JSON'}])
