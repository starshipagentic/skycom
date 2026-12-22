#!/usr/bin/env python3
"""websecret — deterministic secrets for the tinycom computer-use model, from the macOS Keychain.

The model CALLS this; it never holds the store. Passwords and TOTP codes come straight from your
login Keychain via /usr/bin/security, and TOTP is computed locally (RFC 6238). Nothing leaves the Mac.

  websecret get NAME | user NAME | code NAME | has NAME | list
  websecret set NAME --user LOGIN | set-totp NAME   (interactive owner commands)

SKYCOM_KEYCHAIN optionally selects one explicit Keychain file for every operation.
No default Keychain or search-list settings are changed. Run the module's --help for
the full manual. Credentials are printed only by get/code, never by user/has/list.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import struct
import subprocess
import sys
import time

PW_SVC = "websecret"          # generic-password service for login passwords
OTP_SVC = "websecret-totp"    # generic-password service for TOTP shared secrets (base32)

HELP = """\
websecret — fetch a login password or a 2FA code from your macOS Keychain, for automation.

USAGE
  websecret get  <name>            print the password for <name>
  websecret code <name>            print the current 6-digit TOTP (2FA) code for <name>
  websecret user <name>            print the stored username/account for <name>
  websecret has  <name>            exit 0 if a password exists for <name>, else 1
  websecret list                   list names that have a stored password
  websecret set  <name> --user U   store a password (prompts, hidden) — you run this, not the model
  websecret set-totp <name>        store a TOTP secret (prompts for the base32 key) — you run this

EXAMPLES (how the model uses it in a login flow)
  websecret user github            -> your-login          (safe to type into the email field)
  websecret get  github            -> the password        (fill into the password field)
  websecret code github            -> 481920              (fill into the 2FA field)

NOTES
  * Secrets live in your login Keychain (service "websecret" / "websecret-totp"), read via
    /usr/bin/security. The model never sees the store, only the one value it asked for.
  * TOTP works only for accounts whose 2FA secret you saved here or in Keychain. Codes locked inside a
    phone-only Google Authenticator app are NOT reachable from the Mac — re-enroll that account and save
    the "can't scan? enter this key" base32 secret with `websecret set-totp <name>`.
  * `set` / `set-totp` are for YOU to run interactively; they prompt and never echo the secret.

EXIT  0 ok · 1 not found · 2 usage error
"""


def sec(*args, input_text=None):
    keychain = os.environ.get('SKYCOM_KEYCHAIN')
    # An explicit path confines every operation, including dump/list. No search
    # list or default Keychain settings are changed.
    command = ["/usr/bin/security", *args] + ([keychain] if keychain else [])
    try:
        result = subprocess.run(command, capture_output=True, text=True, input=input_text, timeout=15)
    except subprocess.TimeoutExpired:
        raise RuntimeError('Keychain operation timed out') from None
    if result.returncode not in (0, 44):  # errSecItemNotFound
        raise RuntimeError(f'Keychain operation failed (exit {result.returncode})')
    return result


def records(output):
    """Parse metadata records independently; account precedes service in dumps."""
    record = {}
    for line in output.splitlines():
        if line.startswith('class:'):
            if record:
                yield record
            record = {}
        match = re.match(r'^\s*"([^"]+)"<[^>]+>=(.*)$', line)
        if not match:
            continue
        key, value = match.groups()
        if value == '<NULL>':
            record[key] = None
        elif value.startswith('0x'):
            record[key] = bytes.fromhex(value.split()[0][2:]).decode('utf-8')
        elif value.startswith('"'):
            record[key] = json.loads(value)
    if record:
        yield record


def get_pw(svc, name):
    # -w emits unmarked hex for nonprintable/non-ASCII passwords, ambiguous with
    # a literal hexadecimal password. -g marks encoded output with 0x on stderr.
    p = sec("find-generic-password", "-s", svc, "-a", name, "-g")
    if p.returncode:
        return None
    line = next((line for line in p.stderr.splitlines() if line.startswith('password: ')), '')
    value = line.removeprefix('password: ')
    try:
        if value.startswith('0x'):
            return bytes.fromhex(value.split()[0][2:]).decode('utf-8')
        if value.startswith('"'):
            return json.loads(value)
    except (ValueError, UnicodeError):
        pass
    raise RuntimeError('Unrecognized Keychain password encoding')


def get_account(name):
    p = sec("find-generic-password", "-s", PW_SVC, "-a", name)
    if p.returncode != 0:
        return None
    for record in records(p.stdout):
        if record.get('svce') == PW_SVC and record.get('acct') == name:
            return record.get('icmt') or record.get('acct')
    return None


def totp(secret_b32, digits=6, period=30):
    key = base64.b32decode(secret_b32.strip().replace(" ", "").upper() + "=" * ((8 - len(secret_b32.strip().replace(" ", "")) % 8) % 8))
    counter = struct.pack(">Q", int(time.time()) // period)
    dig = hmac.new(key, counter, hashlib.sha1).digest()
    off = dig[-1] & 0x0F
    code = (struct.unpack(">I", dig[off:off + 4])[0] & 0x7FFFFFFF) % (10 ** digits)
    return str(code).zfill(digits)


def main():
    if len(sys.argv) == 1 or sys.argv[1] in ("-h", "--help", "help"):
        print(HELP)
        return 0
    cmd = sys.argv[1]
    ap = argparse.ArgumentParser(prog="websecret", add_help=False)
    ap.add_argument("cmd")
    ap.add_argument("name", nargs="?")
    ap.add_argument("--user", default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    if cmd == "list":
        p = sec("dump-keychain")  # names only; values are not printed by dump without -d
        if p.returncode:
            return 1
        accts = [r['acct'] for r in records(p.stdout) if r.get('svce') == PW_SVC and r.get('acct')]
        for n in sorted(set(accts)):
            print(n)
        return 0

    if not a.name:
        print("websecret: <name> required", file=sys.stderr)
        return 2

    if cmd == "get":
        v = get_pw(PW_SVC, a.name)
    elif cmd == "user":
        v = get_account(a.name)
    elif cmd == "has":
        return 0 if sec('find-generic-password', '-s', PW_SVC, '-a', a.name).returncode == 0 else 1
    elif cmd == "code":
        s = get_pw(OTP_SVC, a.name)
        v = totp(s) if s else None
    elif cmd == "set":
        import getpass
        pw = getpass.getpass(f"password for {a.name}: ")
        args = ["add-generic-password", "-s", PW_SVC, "-a", a.name, "-w", pw, "-U"]
        if a.user:
            args += ["-j", a.user]  # comment holds the login if different from name
        r = sec(*args)
        print("stored" if r.returncode == 0 else "error: " + r.stderr.strip())
        return 0 if r.returncode == 0 else 2
    elif cmd == "set-totp":
        import getpass
        key = getpass.getpass(f"TOTP base32 secret for {a.name}: ")
        try:
            totp(key)
        except Exception as e:
            print("that does not look like a valid base32 TOTP secret: " + str(e), file=sys.stderr)
            return 2
        r = sec("add-generic-password", "-s", OTP_SVC, "-a", a.name, "-w", key, "-U")
        print("stored" if r.returncode == 0 else "error: " + r.stderr.strip())
        return 0 if r.returncode == 0 else 2
    else:
        print(f"websecret: unknown command {cmd!r} (see --help)", file=sys.stderr)
        return 2

    if v is None:
        print(f"websecret: no {cmd} for {a.name!r} (store it: websecret set {a.name})", file=sys.stderr)
        return 1
    print(json.dumps({cmd: v, "name": a.name}) if a.json else v)
    return 0


if __name__ == "__main__":
    sys.exit(main())
