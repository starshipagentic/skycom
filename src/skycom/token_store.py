"""Transfer a Hugging Face token from an observed field to exclusive local storage."""
import json
import os
from pathlib import Path
import re
import urllib.request


def verified_write_scope(account):
    access = account.get('auth', {}).get('accessToken', {})
    if access.get('role') == 'write':
        return 'account-write'
    if access.get('role') == 'fineGrained' and account.get('name'):
        for scope in access.get('fineGrained', {}).get('scoped', []):
            entity = scope.get('entity', {})
            permissions = scope.get('permissions', [])
            if (entity.get('type') == 'user' and entity.get('name') == account['name']
                    and isinstance(permissions, list)
                    and {'repo.content.read', 'repo.write'}.issubset(permissions)):
                return 'owner-repositories-read-write'
    raise ValueError('API did not verify read/write access for this account; secret was not saved.')


def save_from_tab(tab, ref):
    from skycom.lanes.realbrowse import run_js
    if run_js(tab, 'location.origin') != 'https://huggingface.co':
        raise ValueError('Token transfer requires the Hugging Face origin.')
    dest = os.environ.get('SKYCOM_SECRET_PATH', '')
    if not dest:
        raise ValueError('Owner must specify --secret-path before starting this task.')
    path = Path(dest)
    if not path.is_absolute() or path.exists() or path.is_symlink():
        raise ValueError('Secret destination must be an unused absolute path.')
    for parent in path.parents:
        if parent.is_symlink():
            raise ValueError('Secret destination may not traverse a symlink.')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.stat().st_mode & 0o077:
        raise ValueError('Secret directory must have mode 700.')
    # This value stays inside the tool process. It is never returned to the model.
    script = '(function(){var e=document.querySelector(%s);return e?(e.value||e.textContent||""):""})()' % json.dumps('[data-rbref="%s"]' % ref)
    token = run_js(tab, script).strip()
    if not re.fullmatch(r'hf_[A-Za-z0-9]{10,}', token):
        raise ValueError('Selected element is not a Hugging Face token field.')
    request = urllib.request.Request('https://huggingface.co/api/whoami-v2',
                                     headers={'Authorization': 'Bearer ' + token})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            account = json.load(response)
    except Exception:
        raise ValueError('Token verification failed; secret was not printed or saved.') from None
    role = account.get('auth', {}).get('accessToken', {}).get('role')
    scope = verified_write_scope(account)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as stream:
        stream.write(token + '\n')
        stream.flush()
        os.fsync(stream.fileno())
    return {'saved': str(path), 'account': account.get('name'), 'role': role, 'mode': '0600', 'verified_read_write': True, 'scope': scope}
