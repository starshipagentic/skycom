import unittest
from skycom.outlook_calendar import calendar_url
from skycom.outcomes import validate
from skycom.procedures import parameters_for

class CalendarTests(unittest.TestCase):
    def test_calendar_host_is_exact(self):
        self.assertTrue(calendar_url('https://outlook.office.com/calendar/view/week'))
        self.assertFalse(calendar_url('https://outlook.office.com.evil.invalid/calendar'))
        self.assertFalse(calendar_url('https://outlook.office.com/mail'))
    def test_profile_required(self):
        with self.assertRaises(ValueError):parameters_for('chrome-outlook-calendar-v1',{})
        self.assertEqual(parameters_for('chrome-outlook-calendar-v1',{'profile':'Observed'}),{'profile':'Observed'})
    def test_visible_outcome_requires_profile_and_controls(self):
        valid={'kind':'chrome_visible','profile':'Observed','origin':'https://outlook.office.com','path_prefix':'/calendar/','labels':['New event','Week']}
        validate({'checks':[valid]})
        with self.assertRaises(ValueError):validate({'checks':[dict(valid,labels=[])]})
