import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from skycom.native_app import activate_pid, menu_items


class ExactProcessTests(unittest.TestCase):
    def test_headless_alert_helper_and_dead_process_are_not_regular_chrome(self):
        from skycom.native_app import interactive_candidates
        commands={1:'Google Chrome --headless=new',2:'Google Chrome Helper (Alerts) --type=utility',
                  3:'',4:'Google Chrome --profile-directory=Default'}
        self.assertEqual(interactive_candidates(commands,commands.get),{4})
        self.assertEqual(interactive_candidates({1,2,3},commands.get),set())

    def test_activation_uses_live_ax_readback_without_cached_appkit_state(self):
        api=SimpleNamespace(AXUIElementCreateApplication=lambda pid:('app',pid),
            AXUIElementSetAttributeValue=lambda *args:0,
            AXUIElementCopyAttributeValue=lambda *args:(0,True))
        with patch.dict(sys.modules,{'ApplicationServices':api}):activate_pid(33827)

    def test_failed_activation_stops_before_any_menu_action(self):
        api=SimpleNamespace(AXUIElementCreateApplication=lambda pid:pid,
            AXUIElementSetAttributeValue=lambda *args:-25202)
        with patch.dict(sys.modules,{'ApplicationServices':api}),self.assertRaises(ValueError):activate_pid(42)

    def test_duplicate_menu_names_cannot_silently_pick_first(self):
        item={'AXTitle':'Profiles'}
        root={'AXMenuBar':{'AXChildren':[item,item]}}
        api=SimpleNamespace(AXUIElementCreateApplication=lambda pid:root,
            AXUIElementCopyAttributeValue=lambda obj,key,_:(0,obj.get(key)))
        with patch.dict(sys.modules,{'ApplicationServices':api}),self.assertRaises(ValueError):menu_items(42,['Profiles'])


if __name__=='__main__':unittest.main()
