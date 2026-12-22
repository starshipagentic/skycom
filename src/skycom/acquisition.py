"""Cache-free acquisition from a pinned, byte-bounded source manifest."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import time
import urllib.parse
import urllib.request
import uuid
from . import storage

PROVENANCE = 'skycom-source.json'


def validate(spec):
    if not isinstance(spec, dict) or spec.get('version') != 1 or not spec.get('files'):
        raise ValueError('invalid acquisition manifest')
    if not re.fullmatch('[a-f0-9]{40,64}', spec.get('revision', '')):
        raise ValueError('an immutable source revision is required')
    seen = set()
    for row in spec['files']:
        path = Path(row['path'])
        if (not path.parts or path.is_absolute() or '..' in path.parts or
                str(path) != row['path'] or str(path) in seen or
                any(p in (storage.MARKER, PROVENANCE) for p in path.parts) or
                path.name.endswith(('.partial', '.part'))):
            raise ValueError('invalid acquisition path')
        seen.add(str(path))
        algo = row.get('algorithm', 'sha256')
        length = {'sha256': 64, 'git-blob-sha1': 40}.get(algo)
        if not length or not re.fullmatch('[a-f0-9]{%d}' % length, row['digest']):
            raise ValueError('invalid source digest')
        if type(row['bytes']) is not int or row['bytes'] < 0:
            raise ValueError('invalid source size')
        url = urllib.parse.urlsplit(row['url'])
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError('source URL must be public HTTPS without credentials or query')
    for entry in seen:
        if any(str(parent) in seen for parent in Path(entry).parents):
            raise ValueError('source paths overlap')
    return spec


def source_hash(path, row):
    h = hashlib.sha256() if row.get('algorithm', 'sha256') == 'sha256' else hashlib.sha1()
    if row.get('algorithm') == 'git-blob-sha1':
        h.update(('blob %d\0' % row['bytes']).encode())
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(8*1024**2), b''):
            h.update(chunk)
    return h.hexdigest()


def matches(path, row):
    return path.is_file() and path.stat().st_size == row['bytes'] and source_hash(path, row) == row['digest']


def fetch(config, asset_name, spec, reclaim=False, archive=False):
    """Caller holds storage.locked(); never invoke an SDK or its global caches."""
    spec = validate(spec)
    asset_name = storage.name(asset_name)
    root = Path(storage.checked(config, 'fast')['path'])
    target = root / asset_name
    partial = root / ('.incoming-download-' + asset_name)
    if target.exists() or target.is_symlink():
        raise ValueError('destination already exists; originals are never overwritten')
    if partial.is_symlink():
        raise ValueError('download staging is a symlink')
    encoded = (json.dumps(spec, sort_keys=True, indent=2) + '\n').encode()
    receipt = partial / PROVENANCE
    if partial.exists():
        if any(p.is_symlink() for p in partial.rglob('*')):
            raise ValueError('download staging contains a symlink')
        if not receipt.is_file() or receipt.read_bytes() != encoded:
            raise ValueError('staging belongs to a different source manifest')
    # Full-asset admission remains conservative on retries. The global transfer
    # lock serializes managed acquisitions, copies, and cleanup under this config.
    total = sum(row['bytes'] for row in spec['files'])
    peak = total + 2*len(encoded) + 65536
    reclamation = None
    if reclaim or archive:
        # Require a retention route before removing any old working copies.
        storage.admit(config,'archive',peak)
    if reclaim:
        reclamation=storage.reclaim(config,peak)
        receipt_path=storage.config_path().with_suffix('.reclamations')/(uuid.uuid4().hex+'.json')
        storage.atomic_json(receipt_path,dict(reclamation,asset=asset_name,revision=spec['revision'],time=time.time()))
        reclamation=dict(reclamation,receipt=str(receipt_path))
        print(json.dumps({'event':'reclamation',**reclamation}),flush=True)
        if not reclamation['admitted']:
            raise ValueError('insufficient fast capacity after reclamation; receipt: '+str(receipt_path))
    budget = storage.admit(config, 'fast', peak)
    partial.mkdir(parents=True, exist_ok=True)
    receipt.write_bytes(encoded)
    copied = 0
    for row in spec['files']:
        dst = partial / row['path']
        if matches(dst, row):
            copied += row['bytes']; continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        storage.checked(config, 'fast')
        existing = dst.stat().st_size if dst.is_file() else 0
        offset = existing if 0 < existing < row['bytes'] else 0
        headers = {'Accept-Encoding': 'identity'}
        if offset:
            headers['Range'] = 'bytes=%d-' % offset
        request = urllib.request.Request(row['url'], headers=headers)
        count = offset
        next_check = 0
        with urllib.request.urlopen(request, timeout=60) as reader:
            if urllib.parse.urlsplit(reader.geturl()).scheme != 'https':
                raise ValueError('source redirected away from HTTPS')
            status = reader.getcode()
            if reader.headers.get('Content-Encoding', 'identity') != 'identity':
                raise ValueError('source returned encoded content')
            if status == 206:
                expected_range = 'bytes %d-%d/%d' % (offset, row['bytes']-1, row['bytes'])
                if reader.headers.get('Content-Range') != expected_range:
                    raise ValueError('source returned an unexpected byte range')
            elif status == 200:
                count = 0  # Server ignored Range: replace, never append the full response.
            else:
                raise ValueError('unexpected download HTTP status')
            print(json.dumps({'event':'download-resume' if count else 'download-start',
                              'path':row['path'],'offset':count}), flush=True)
            with open(dst, 'ab' if count else 'wb') as writer:
                while True:
                    chunk = reader.read(min(8*1024**2, row['bytes'] - count + 1))
                    if not chunk: break
                    if count + len(chunk) > row['bytes']:
                        raise ValueError('download exceeds declared size')
                    if time.monotonic() >= next_check:
                        budget = storage.admit(config, 'fast', total-copied-count+2*len(encoded)+65536)
                        print(json.dumps({'event':'downloading','path':row['path'],'bytes':copied+count,'total':total}), flush=True)
                        next_check = time.monotonic() + 5
                    if shutil.disk_usage(partial).free - len(chunk) < budget['reserve']:
                        raise ValueError('competing use consumed the destination reserve')
                    writer.write(chunk); count += len(chunk)
                writer.flush(); os.fsync(writer.fileno())
        if not matches(dst, row):
            raise ValueError('download checksum or size mismatch: ' + row['path'])
        copied += count
    actual = {str(p.relative_to(partial)) for p in partial.rglob('*') if p.is_file()}
    if actual - {storage.MARKER} != {r['path'] for r in spec['files']} | {PROVENANCE}:
        raise ValueError('unexpected files in download staging')
    # Re-open all bytes to create the same archive/restore integrity contract.
    expected = storage.manifest(partial)
    storage.atomic_json(partial/storage.MARKER, expected)
    storage.checked(config, 'fast')
    os.rename(partial, target)
    result={'path':str(target),'bytes':expected['bytes'],'identity':expected['identity'],
            'revision':spec['revision'],'cache':'none'}
    if reclamation is not None:result['reclamation']=reclamation
    if archive:
        operation=storage.config_path().with_suffix('.acquisitions')/(uuid.uuid4().hex+'.json')
        state={'state':'downloaded-awaiting-archive','asset':asset_name,'download':result,'time':time.time()}
        storage.atomic_json(operation,state)
        print(json.dumps({'event':'download-published','path':str(target),'receipt':str(operation)}),flush=True)
        try:
            retained=storage.archive(config,asset_name)
            if retained['identity']!=expected['identity']:
                raise ValueError('archive identity differs from the downloaded asset')
        except (ValueError,OSError,KeyError) as exc:
            storage.atomic_json(operation,dict(state,error=str(exc)))
            raise ValueError('download preserved at '+str(target)+'; archive incomplete: '+str(exc)+
                             '; retry with skycom storage archive '+asset_name+'; receipt: '+str(operation)) from exc
        result.update(archive=retained,receipt=str(operation))
        storage.atomic_json(operation,dict(state,state='retained',archive=retained))
    return result
