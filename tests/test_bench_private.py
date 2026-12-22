import unittest
from unittest.mock import patch
from types import SimpleNamespace
from skycom import browser_journey as bp


class PrivateJourneyGuards(unittest.TestCase):
    def test_phone_authenticator_is_external_device_not_model_failure(self):
        from skycom import bench_private_native as native
        record={}
        with patch.object(native,'bindings',return_value={'authenticator_device':'phone'}), patch('subprocess.run') as run:
            native.authenticator({},record,None)
        self.assertEqual(record['status'],'external_device_required')
        run.assert_not_called()

    def test_password_receipt_masks_short_secrets(self):
        from skycom.bench_private_native import masked_password
        for value in ('', 'x', 'xy', 'xyz'):
            self.assertEqual(masked_password(value),'***')
        self.assertEqual(masked_password('example-secret'), 'ex***t')

    def test_cached_vault_access_does_not_claim_fresh_unlock(self):
        import contextlib
        from skycom import native_password_manager as native
        rows=[{'label':'Search passwords'},{'label':'huggingface.co, see details'}]
        js=SimpleNamespace(pid=1,window_id=2,tab_id=3)
        snapshot={'windows':[{'id':2,'active_tab_index':1,'tabs':[{'id':3,'url':'chrome://password-manager/passwords'}]}]}
        with patch.object(native,'owned_tab',return_value=contextlib.nullcontext(js)), \
             patch('skycom.native_chrome_profile.selected',return_value='owner'), \
             patch('skycom.native_chrome.snapshot',return_value=snapshot), \
             patch.object(native,'observe',return_value=(rows,{},['Copy password'])), \
             patch.object(native,'select_native'),patch.object(native,'unlock') as unlock:
            record=native.inspect_saved('owner','huggingface.co',None,lookup=False)
        self.assertEqual(record['status'],'already_unlocked')
        self.assertTrue(record['credential_details_open'])
        self.assertFalse(record['verified'])
        self.assertFalse(record['unlock_exercised'])
        unlock.assert_not_called()

    def test_tab_close_waits_for_async_completion(self):
        snapshots=iter([{'windows':[{'id':1,'tabs':[{'id':2},{'id':3}]}]},
                        {'windows':[{'id':1,'tabs':[{'id':2}]}]}])
        with patch.object(bp.time,'sleep'):
            restored,actual=bp.wait_for_restoration(lambda:next(snapshots),{1:[2]})
        self.assertTrue(restored)
        self.assertEqual(actual,{1:[2]})

    def test_native_observation_never_reads_password_values(self):
        from skycom import bench_private_native as native
        attributes={'root':{'AXWindows':['field']},'field':{'AXRole':'AXTextField',
                    'AXSubrole':'AXSecureTextField','AXDescription':'Password'}}
        def read(element,name):
            if name=='AXValue':raise AssertionError('Private value was read')
            return attributes[element].get(name)
        with patch('ApplicationServices.AXUIElementCreateApplication',return_value='root'), \
             patch('skycom.lanes.dlaya.attr',side_effect=read):
            rows,_,_=native.observe(1)
        self.assertEqual(rows[0]['subrole'],'AXSecureTextField')
        self.assertNotIn('value',rows[0])

    def test_untrusted_authentication_namesake_is_not_touched(self):
        from skycom import bench_private_native as native
        app=SimpleNamespace(localizedName=lambda:'coreautha',bundleIdentifier=lambda:'example.impostor')
        workspace=SimpleNamespace(runningApplications=lambda:[app])
        with patch('AppKit.NSWorkspace',SimpleNamespace(sharedWorkspace=lambda:workspace)),patch.object(native,'observe') as observe:
            native.cancel_owned_authentication()
        observe.assert_not_called()

    def test_unlock_rejects_frontmost_authentication_namesake(self):
        from skycom import bench_private_native as native
        app=SimpleNamespace(localizedName=lambda:'coreautha',
            bundleIdentifier=lambda:'example.impostor',processIdentifier=lambda:42)
        workspace=SimpleNamespace(runningApplications=lambda:[],frontmostApplication=lambda:app)
        with patch('AppKit.NSWorkspace',SimpleNamespace(sharedWorkspace=lambda:workspace)), \
             patch.object(native,'observe') as observe, self.assertRaisesRegex(RuntimeError,'bundle identity'):
            native.unlock({},None)
        observe.assert_not_called()

    def test_string_false_is_not_success(self):
        with patch.object(bp.time,'sleep'):
            self.assertFalse(bp.wait_for(lambda _: 'false','false',timeout=.001))
            self.assertTrue(bp.wait_for(lambda _: 'true','true',timeout=.01))

    def test_wrong_model_choice_never_dispatches(self):
        calls=[]
        controls=[{'node':'1','label':'Compose','kind':'click','role':'button'},
                  {'node':'2','label':'Send','kind':'click','role':'button'}]
        with patch.object(bp,'controls',return_value=controls):
            with self.assertRaises(RuntimeError):
                bp.step(calls.append,SimpleNamespace(select=lambda *a,**k:'CLICK:2'),
                        'Compose a draft','Compose')
        self.assertEqual(calls,[])

    def test_supplied_content_does_not_enter_model_request(self):
        requests=[];execution=[]
        def select(*args,**kw):requests.append((args,kw));return 'TYPE_TEXT:1'
        with patch.object(bp,'controls',return_value=[{'node':'1','label':'Message Body','kind':'fill','role':'textbox'}]):
            bp.step(execution.append,SimpleNamespace(select=select),'Fill Message Body',
                    'Message Body','fill','owner-private-test-text')
        self.assertNotIn('owner-private-test-text',repr(requests))
        self.assertIn('owner-private-test-text',execution[0])


if __name__=='__main__':unittest.main()
