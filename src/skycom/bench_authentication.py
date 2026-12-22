"""Real OS-authentication and Keychain probes; no user credential values in receipts."""
import json
import subprocess
import time

from skycom.native_authentication import AUTH_SOURCE



from skycom.native_helpers import binary


def fresh_auth(options,record,decider):
    from skycom.native_authentication import check
    record.update(check(decider))


def keychain(options,record,decider):
    from skycom.native_keychain import roundtrip
    record.update(roundtrip())
