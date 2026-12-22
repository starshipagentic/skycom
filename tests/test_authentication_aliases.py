import unittest
from types import SimpleNamespace
from unittest.mock import patch
from skycom import native_authentication as native

class PasswordAliases(unittest.TestCase):
    def exercise(self,label,purpose):
        app=SimpleNamespace(localizedName=lambda:'coreautha',bundleIdentifier=lambda:'com.apple.LocalAuthentication.UIAgent',processIdentifier=lambda:42)
        workspace=SimpleNamespace(runningApplications=lambda:[],frontmostApplication=lambda:app)
        rows=[dict(label=label,subrole='',node='0'),dict(label='Cancel',subrole='',node='1')]
        with patch('AppKit.NSWorkspace',SimpleNamespace(sharedWorkspace=lambda:workspace)),patch.object(native,'observe',return_value=(rows,{},['Ente Auth',label,'Cancel'])),patch.object(native,'select_native',side_effect=RuntimeError('selection boundary')) as select:
            with self.assertRaises(RuntimeError) as error:native.unlock({},None,purpose=purpose)
            return str(error.exception),select.call_args

    def test_enter_password_alias_reaches_selection(self):
        error,call=self.exercise('Enter password','Ente Auth')
        self.assertEqual(error,'selection boundary')
        self.assertEqual(call.args[2],'Enter password')

    def test_wrong_requesting_app_never_selects(self):
        error,call=self.exercise('Enter password','Google Chrome')
        self.assertIn('purpose not verified',error)
        self.assertIsNone(call)

    def test_rebinding_refuses_changed_purpose(self):
        app=SimpleNamespace(bundleIdentifier=lambda:'com.apple.LocalAuthentication.UIAgent')
        front=SimpleNamespace(processIdentifier=lambda:42)
        rows=[dict(node='0',label='Password',subrole='AXSecureTextField'),dict(node='1',label='OK'),dict(node='2',label='Cancel')]
        with patch('AppKit.NSRunningApplication',SimpleNamespace(runningApplicationWithProcessIdentifier_=lambda pid:app)),patch.object(native,'frontmost_application',return_value=front),patch.object(native,'observe',return_value=(rows,{},['Unrelated app'])):
            with self.assertRaisesRegex(RuntimeError,'purpose or controls changed'):native.current_dialog(42,'Ente Auth')

    def test_rebinding_rejects_lost_foreground_before_reading_controls(self):
        app=SimpleNamespace(bundleIdentifier=lambda:'com.apple.LocalAuthentication.UIAgent')
        with patch('AppKit.NSRunningApplication',SimpleNamespace(runningApplicationWithProcessIdentifier_=lambda pid:app)),patch.object(native,'frontmost_application',return_value=SimpleNamespace(processIdentifier=lambda:9)),patch.object(native,'observe') as observe:
            with self.assertRaisesRegex(RuntimeError,'foreground'):native.current_dialog(42,'Ente Auth')
            observe.assert_not_called()
