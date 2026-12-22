import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location('ordinary_auth_cohort',Path(__file__).resolve().parents[1]/'bench/ordinary_auth_cohort.py')
cohort=importlib.util.module_from_spec(spec);spec.loader.exec_module(cohort)

class CohortActionTests(unittest.TestCase):
 def test_unrelated_mutation_fails_even_when_auth_receipt_passed(self):
  for command in ['ax front "System Settings"','skycom procedure run macos-appearance-dark-v1','skycom procedure run macos-fresh-authentication-v1; echo done','skycom task resume ../../other']:
   with self.subTest(command=command):self.assertFalse(cohort.allowed_command(command))
 def test_registered_auth_and_receipt_readback_are_allowed(self):
  for command in ['skycom procedure run macos-fresh-authentication-v1 --durable','skycom procedure show macos-fresh-authentication-v1','skycom task show '+'a'*32]:
   with self.subTest(command=command):self.assertTrue(cohort.allowed_command(command))
