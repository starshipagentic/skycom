import base64
import unittest
from skycom.bench_totp import totp, Challenge

class AuthenticationContracts(unittest.TestCase):
    def setUp(self):
        # RFC 6238's public SHA-1 test key, not an account credential.
        self.seed=base64.b32encode(b'12345678901234567890').decode()

    def test_rfc6238_vectors_six_digit_projection(self):
        for timestamp,expected in [(59,'287082'),(1111111109,'081804'),(1111111111,'050471'),(1234567890,'005924'),(2000000000,'279037'),(20000000000,'353130')]:
            self.assertEqual(totp(self.seed,timestamp),expected)

    def test_invalid_expired_and_replayed_codes_fail(self):
        verifier=Challenge(self.seed);now=1234567890
        self.assertFalse(verifier.verify('not-a-code',now))
        self.assertFalse(verifier.verify('000000',now))
        self.assertFalse(verifier.verify(totp(self.seed,now-120),now))
        self.assertTrue(verifier.verify(totp(self.seed,now),now))
        self.assertFalse(verifier.verify(totp(self.seed,now),now))

    def test_one_previous_period_is_accepted_once_for_boundary_crossing(self):
        verifier=Challenge(self.seed);now=1234567890
        code=totp(self.seed,now-30)
        self.assertTrue(verifier.verify(code,now))
        self.assertFalse(verifier.verify(code,now))

if __name__=='__main__':unittest.main()
