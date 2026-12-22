import unittest
from skycom.bench_mfa_site import Account
from skycom.bench_totp import totp

class EnrollmentTests(unittest.TestCase):
    def test_complete_enrollment_then_password_and_fresh_code(self):
        a=Account();token=a.login(a.username,a.password)
        self.assertTrue(a.setup(token));seed=a.state(token)['setup_key'];now=1234567890
        code=totp(seed,now)
        self.assertFalse(a.confirm(token,'invalid',now))
        self.assertTrue(a.confirm(token,code,now))
        self.assertNotIn('setup_key',a.state(token))
        a.logout(token);self.assertEqual(a.state(token)['phase'],'anonymous')
        new=a.login(a.username,a.password)
        self.assertEqual(a.state(new)['phase'],'challenge')
        self.assertNotIn('setup_key',a.state(new))
        self.assertFalse(a.verify(new,code,now))
        self.assertFalse(a.verify(new,totp(seed,now-120),now))
        self.assertTrue(a.verify(new,totp(seed,now+30),now+30))
        self.assertEqual(a.state(new)['phase'],'authenticated')
        self.assertEqual((a.enrollments,a.mfa_logins),(1,1))

    def test_anonymous_or_wrong_password_cannot_enroll(self):
        a=Account()
        self.assertIsNone(a.login(a.username,'wrong'))
        self.assertFalse(a.setup('unbound'))
        self.assertFalse(a.confirm('unbound','123456'))
        self.assertFalse(a.verify('unbound','123456'))
        self.assertNotIn('setup_key',a.state('unbound'))
