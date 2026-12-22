import copy
import unittest
from skycom.structured import completion_pages

class CompletionPagesTests(unittest.TestCase):
    def page(self,ident,text,**extra):
        return dict(id=ident,text=text,actions=[],**extra)

    def test_repetition_does_not_evict_earlier_error_and_keeps_latest_identity(self):
        observations=[self.page('error','Rejected input')]+[self.page(str(i),'Saved') for i in range(12)]
        before=copy.deepcopy(observations)
        self.assertEqual([o['id'] for o in completion_pages(observations)],['error','11'])
        self.assertEqual(observations,before)

    def test_identical_text_does_not_hide_changed_control_or_profile(self):
        a=self.page('a','Preferences');a['actions']=[{'ref':'r0','checked':False}]
        b=copy.deepcopy(a);b['id']='b';b['actions'][0]['checked']=True
        c=copy.deepcopy(b);c['id']='c';c['browser_scope']={'chrome_profile':'Work'}
        self.assertEqual([o['id'] for o in completion_pages([a,b,c])],['a','b','c'])

    def test_revisited_state_is_retained_and_limit_applies_to_changes(self):
        self.assertEqual([o['id'] for o in completion_pages([self.page('a','A'),self.page('b','B'),self.page('c','A')])],['a','b','c'])
        observations=[self.page(str(i),str(i)) for i in range(8)]
        self.assertEqual([o['id'] for o in completion_pages(observations)],['2','3','4','5','6','7'])

    def test_runtime_receipts_are_not_mistaken_for_pages(self):
        self.assertEqual(completion_pages([{'id':'runtime','source':'skycom-runtime-execution','tool_result':{}},
                                           self.page('page','Saved'),{'id':'token','source':'verified-token-transfer'}]),
                         [self.page('page','Saved')])
