"""Verified model archive/restore with mounted-volume identity and capacity accounting.

Stdlib only; run on the machine physically hosting the stores. Existing model
folders are never removed by archiving. Mutations serialize under one config lock.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import time

GIB = 1024 ** 3
MARKER = '.skycom-asset.json'


def config_path():
    return Path(os.environ.get('SKYCOM_STORAGE_CONFIG', str(Path.home() / '.config/skycom/storage.json')))


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.tmp')
    with open(temp, 'w') as stream:
        json.dump(value, stream, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
    os.replace(temp, path)


def volume(path):
    path = Path(path).resolve()
    existing = path
    while not existing.exists():
        existing = existing.parent
    mount = existing
    while not os.path.ismount(mount):
        mount = mount.parent
    info = plistlib.loads(subprocess.check_output(['diskutil', 'info', '-plist', str(mount)], timeout=15))
    if not info.get('VolumeUUID') or not info.get('WritableVolume'):
        raise ValueError('store must be a writable volume with an identity')
    pool = info.get('APFSContainerReference')
    reserve = 0
    pool_id = info['VolumeUUID']
    if pool:
        containers = plistlib.loads(subprocess.check_output(['diskutil', 'apfs', 'list', '-plist', pool], timeout=15))['Containers']
        container = next(c for c in containers if c['ContainerReference'] == pool)
        pool_id = container['APFSContainerUUID']
        for sibling in container['Volumes']:
            if sibling['APFSVolumeUUID'] == info['VolumeUUID'] and 'Backup' in sibling.get('Roles', []):
                raise ValueError('a backup volume is not a model destination')
            if 'Backup' in sibling.get('Roles', []):
                quota = sibling.get('CapacityQuota', 0)
                if not quota:
                    raise ValueError('shared backup volume has no bounded quota; capacity needs an explicit policy')
                reserve += max(0, quota - sibling.get('CapacityInUse', 0))
    usage = shutil.disk_usage(mount)
    return {'mount': str(mount), 'uuid': info['VolumeUUID'], 'pool': pool_id,
            'total': info.get('APFSContainerSize', usage.total), 'free': usage.free,
            'backup_headroom': reserve}


def load():
    return json.loads(config_path().read_text())


def checked(config, tier):
    store = config[tier]
    current = volume(store['path'])
    if current['uuid'] != store['uuid'] or current['mount'] != store['mount']:
        raise ValueError(tier + ' volume is missing or changed; no fallback destination used')
    reserve = max(store['reserve_bytes'], int(current['total'] * store['reserve_fraction'])) + current['backup_headroom']
    return dict(current, path=store['path'], reserve=reserve, usable=max(0, current['free'] - reserve))


def configure(fast, archive):
    if config_path().exists():
        raise ValueError('storage is already configured; inspect the existing configuration')
    config = {'version': 1}
    for tier, path, floor, fraction in [('fast', fast, 200*GIB, .15), ('archive', archive, 500*GIB, .10)]:
        path = Path(path).expanduser().resolve()
        info = volume(path)
        if info['mount'] == '/':
            raise ValueError('this external-store configuration requires a mounted external volume')
        config[tier] = dict(path=str(path), uuid=info['uuid'], mount=info['mount'],
                            reserve_bytes=floor, reserve_fraction=fraction)
    if config['fast']['uuid'] == config['archive']['uuid']:
        raise ValueError('active and archive stores must be distinct volumes')
    atomic_json(config_path(), config)
    return config


@contextmanager
def locked():
    path = config_path().with_suffix('.lock')
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'a') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('another Skycom storage transfer is running') from None
        yield


def name(value):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,160}', value):
        raise ValueError('asset name must be a single folder name')
    return value


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(8*1024**2), b''):
            h.update(chunk)
    return h.hexdigest()


def files(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('asset must be a real directory')
    result = []
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError('asset contains a symlink: ' + str(path.relative_to(root)))
        if path.is_file() and path.name != MARKER:
            if path.name.endswith(('.partial', '.part')):
                raise ValueError('asset contains an unfinished download')
            result.append(path)
        elif not path.is_file() and not path.is_dir():
            raise ValueError('asset contains a special file')
    return result


def manifest(root):
    rows = []
    for path in files(root):
        before = path.stat()
        sha = digest(path)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('source changed during hashing')
        rows.append({'path': str(path.relative_to(root)), 'bytes': after.st_size, 'sha256': sha})
    if not rows:
        raise ValueError('empty model asset')
    identity = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    return {'version': 1, 'identity': identity, 'files': rows, 'bytes': sum(r['bytes'] for r in rows)}


def valid_manifest(value):
    if not isinstance(value, dict) or value.get('version') != 1 or not isinstance(value.get('files'), list) or not value['files']:
        raise ValueError('invalid asset manifest')
    seen = set()
    for row in value['files']:
        relative = Path(row['path'])
        if relative.is_absolute() or '..' in relative.parts or str(relative) in seen or MARKER in relative.parts:
            raise ValueError('invalid manifest path')
        seen.add(str(relative))
        if type(row['bytes']) is not int or row['bytes'] < 0 or not re.fullmatch('[a-f0-9]{64}', row['sha256']):
            raise ValueError('invalid manifest size or digest')
    identity = hashlib.sha256(json.dumps(value['files'], sort_keys=True).encode()).hexdigest()
    if value['identity'] != identity or value['bytes'] != sum(r['bytes'] for r in value['files']):
        raise ValueError('manifest identity does not match its contents')
    return value


def verify(root, expected):
    expected = valid_manifest(expected)
    actual = manifest(root)
    if actual['identity'] != expected['identity']:
        raise ValueError('file set, size, or checksum mismatch: ' + str(root))
    return actual


def admit(config, tier, needed):
    if type(needed) is not int or needed < 0:
        raise ValueError('peak bytes must be a nonnegative integer')
    status = checked(config, tier)
    if needed > status['usable']:
        raise ValueError('insufficient ' + tier + ' capacity after reserves: need %d, available %d' % (needed, status['usable']))
    return status


def copy_verified(config, tier, source, destination, expected):
    expected = valid_manifest(expected)
    source, destination = Path(source), Path(destination)
    if destination.exists():
        verify(destination, expected)
        return {'reused': True, 'path': str(destination), 'bytes': expected['bytes']}
    partial = destination.with_name('.incoming-' + destination.name)
    if partial.is_symlink():
        raise ValueError('partial destination is a symlink')
    # Same manifest is required to resume, never append an unrelated partial download.
    marker = partial / MARKER
    if partial.exists():
        if not marker.is_file() or json.loads(marker.read_text())['identity'] != expected['identity']:
            raise ValueError('partial copy belongs to a different asset')
    budget = admit(config, tier, expected['bytes'])  # Conservative: reserve full asset even on resume.
    partial.mkdir(parents=True, exist_ok=True)
    atomic_json(marker, expected)
    copied = 0
    next_report = 0
    for row in expected['files']:
        relative = Path(row['path'])
        src, dst = source/relative, partial/relative
        if src.is_symlink() or not src.is_file():
            raise ValueError('source file is missing or changed')
        if dst.is_symlink() or any(p.is_symlink() for p in dst.parents if p == partial or partial in p.parents):
            raise ValueError('destination contains a symlink')
        if dst.exists() and dst.stat().st_size == row['bytes'] and digest(dst) == row['sha256']:
            copied += row['bytes']; continue
        checked(config, tier)
        dst.parent.mkdir(parents=True, exist_ok=True)
        h = hashlib.sha256()
        with open(src, 'rb') as reader, open(dst, 'wb') as writer:
            count = 0
            while True:
                chunk = reader.read(8*1024**2)
                if not chunk: break
                if time.monotonic() >= next_report:
                    budget = admit(config, tier, expected['bytes'] - copied - count)
                    print(json.dumps({'event':'copying','path':str(relative),'bytes':copied+count,'total':expected['bytes']}), flush=True)
                    next_report = time.monotonic() + 5
                if shutil.disk_usage(partial).free - len(chunk) < budget['reserve']:
                    raise ValueError('competing use consumed the destination reserve')
                writer.write(chunk); h.update(chunk); count += len(chunk)
                if count > row['bytes']:
                    raise ValueError('source grew during copy')
            writer.flush(); os.fsync(writer.fileno())
        if count != row['bytes'] or h.hexdigest() != row['sha256']:
            raise ValueError('source bytes differ from verified manifest')
        copied += count
    print(json.dumps({'event':'verifying-destination','bytes':expected['bytes']}), flush=True)
    verify(partial, expected)  # Re-open destination bytes; do not trust the write hash.
    checked(config, tier)
    os.rename(partial, destination)
    return {'reused':False,'path':str(destination),'bytes':expected['bytes'],'identity':expected['identity']}


def archive(config, asset_name):
    asset_name = name(asset_name)
    fast, cold = checked(config, 'fast'), checked(config, 'archive')
    source = Path(fast['path'])/asset_name
    expected = manifest(source)
    asset_id = asset_name + '-' + expected['identity'][:16]
    dest = Path(cold['path'])/asset_id
    result = copy_verified(config, 'archive', source, dest, expected)
    return dict(result, asset_id=asset_id, source_preserved=True)


def restore(config, asset_id, target_name=None):
    asset_id = name(asset_id)
    cold, fast = checked(config, 'archive'), checked(config, 'fast')
    source = Path(cold['path'])/asset_id
    expected = valid_manifest(json.loads((source/MARKER).read_text()))
    verify(source, expected)
    target_name = name(target_name or asset_id)
    destination = Path(fast['path'])/target_name
    result = copy_verified(config, 'fast', source, destination, expected)
    return dict(result, source_preserved=True)


@contextmanager
def asset_lease(asset_name, exclusive=False):
    asset_name = name(asset_name)
    directory = config_path().with_suffix('.leases')
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / (asset_name + '.lock'), 'a') as stream:
        mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        try:
            fcntl.flock(stream, mode | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('model is in use: ' + asset_name) from None
        yield stream.fileno()


def leased_run(config, asset_name, command):
    """Hold a lease through the foreground command, including an inherited child FD."""
    import signal
    if command[:1] == ['--']:
        command = command[1:]
    if not command:
        raise ValueError('run requires a foreground command after --')
    # The per-asset lease prevents cleanup without waiting for unrelated transfers.
    with asset_lease(asset_name) as fd:
        store = checked(config, 'fast')
        path = Path(store['path']) / name(asset_name)
        if path.is_symlink() or not path.is_dir():
            raise ValueError('active model directory is missing')
        os.utime(fd,None)  # Usage recency lives outside the verified model tree.
        env = dict(os.environ, SKYCOM_MODEL_PATH=str(path), SKYCOM_MODEL_LEASE_FD=str(fd))
        child = subprocess.Popen(command, env=env, start_new_session=True, pass_fds=(fd,))
        previous = signal.getsignal(signal.SIGTERM)
        def terminate(signum, frame):
            try: os.killpg(child.pid, signum)
            except ProcessLookupError: pass
        signal.signal(signal.SIGTERM, terminate)
        try:
            try:
                return child.wait()
            except KeyboardInterrupt:
                terminate(signal.SIGINT, None)
                try: return child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    terminate(signal.SIGKILL, None)
                    child.wait()
                    return 130
        finally:
            signal.signal(signal.SIGTERM, previous)


def prune(config, asset_name):
    """Remove only a managed restored copy after checking its retained archive."""
    asset_name = name(asset_name)
    with asset_lease(asset_name, exclusive=True):
        fast, cold = checked(config, 'fast'), checked(config, 'archive')
        path = Path(fast['path']) / asset_name
        marker = path / MARKER
        if path.is_symlink() or not marker.is_file():
            raise ValueError('only managed restored copies can be pruned; existing originals are preserved')
        expected = valid_manifest(json.loads(marker.read_text()))
        verify(path, expected)  # Extra/changed local files must not be discarded.
        retained = None
        for candidate in Path(cold['path']).glob('*-' + expected['identity'][:16]):
            if candidate.is_dir() and not candidate.is_symlink() and not candidate.name.startswith('.'):
                try:
                    recorded = valid_manifest(json.loads((candidate / MARKER).read_text()))
                    if recorded['identity'] != expected['identity']:
                        continue
                    verify(candidate, expected)
                    retained = candidate
                    break
                except (ValueError, OSError, KeyError):
                    continue
        if retained is None:
            raise ValueError('no verified retained archive; active copy preserved')
        checked(config, 'fast'); checked(config, 'archive')
        shutil.rmtree(path)
        return {'removed': str(path), 'retained': str(retained), 'bytes': expected['bytes']}


def reclaim(config, needed):
    """Caller holds the transfer lock. Recheck real free space after each removal."""
    if type(needed) is not int or needed<0:raise ValueError('peak bytes must be a nonnegative integer')
    status=checked(config,'fast');removed=[];skipped=[]
    if status['usable']>=needed:
        return {'admitted':True,'needed':needed,'usable':status['usable'],'removed':removed,'skipped':skipped}
    if needed>max(0,status['total']-status['reserve']):
        return {'admitted':False,'needed':needed,'usable':status['usable'],'removed':removed,'skipped':skipped,
                'reason':'request exceeds total capacity after reserves'}
    checked(config,'archive')
    root=Path(status['path']);leases=config_path().with_suffix('.leases');candidates=[]
    for folder in root.iterdir():
        marker=folder/MARKER
        if folder.name.startswith('.') or folder.is_symlink() or not folder.is_dir() or not marker.is_file():continue
        try:
            name(folder.name);valid_manifest(json.loads(marker.read_text()))
            used=leases/(folder.name+'.lock')
            candidates.append(((used if used.exists() else marker).stat().st_mtime,folder.name))
        except (ValueError,OSError,KeyError) as exc:skipped.append({'name':folder.name,'reason':str(exc)})
    for _,asset in sorted(candidates):
        status=checked(config,'fast')
        if status['usable']>=needed:break
        try:removed.append(prune(config,asset))
        except (ValueError,OSError,KeyError) as exc:skipped.append({'name':asset,'reason':str(exc)})
    status=checked(config,'fast')
    return {'admitted':status['usable']>=needed,'needed':needed,'usable':status['usable'],'removed':removed,'skipped':skipped}


def inventory(config):
    result = {}
    for tier in ('fast', 'archive'):
        store = checked(config, tier)
        entries = []
        root = Path(store['path'])
        for folder in sorted(root.iterdir()) if root.exists() else []:
            if not folder.is_dir():
                continue
            row = {'name': folder.name, 'path': str(folder)}
            try:
                payload = files(folder)
                row.update(bytes=sum(p.stat().st_size for p in payload), files=len(payload))
                marker = folder / MARKER
                if folder.name.startswith('.incoming-'):
                    row['state'] = 'incomplete'
                elif marker.is_file():
                    record = valid_manifest(json.loads(marker.read_text()))
                    row.update(state='manifest-recorded', identity=record['identity'], expected_bytes=record['bytes'])
                else:
                    row['state'] = 'existing-unmanaged'
            except (ValueError, OSError, KeyError) as exc:
                row.update(state='unverified', error=str(exc))
            entries.append(row)
        result[tier] = entries
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(prog='skycom storage')
    sub = parser.add_subparsers(dest='command', required=True)
    setup = sub.add_parser('configure'); setup.add_argument('--fast', required=True); setup.add_argument('--archive', required=True)
    sub.add_parser('status')
    sub.add_parser('inventory')
    plan = sub.add_parser('admit'); plan.add_argument('tier', choices=['fast','archive']); plan.add_argument('--peak-bytes', required=True, type=int)
    get = sub.add_parser('fetch'); get.add_argument('name'); get.add_argument('--manifest', required=True)
    get.add_argument('--reclaim',action='store_true',help='reclaim verified inactive working copies if capacity requires it')
    get.add_argument('--archive',action='store_true',help='verify a retained archive before reporting acquisition success')
    arc = sub.add_parser('archive'); arc.add_argument('name')
    res = sub.add_parser('restore'); res.add_argument('asset_id'); res.add_argument('--name')
    ver = sub.add_parser('verify'); ver.add_argument('asset_id')
    clean = sub.add_parser('prune'); clean.add_argument('name')
    reclaim_parser = sub.add_parser('reclaim'); reclaim_parser.add_argument('--peak-bytes',required=True,type=int)
    launch = sub.add_parser('run'); launch.add_argument('name'); launch.add_argument('argv', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.command == 'configure':
            with locked(): result = configure(args.fast, args.archive)
        else:
            config = load()
            if args.command == 'run':
                return leased_run(config, args.name, args.argv)
            if args.command == 'inventory':
                result = inventory(config)
            elif args.command == 'status':
                result = {tier:checked(config,tier) for tier in ('fast','archive')}
            elif args.command == 'admit':
                result = admit(config,args.tier,args.peak_bytes)
            elif args.command == 'verify':
                cold = checked(config,'archive'); path = Path(cold['path'])/name(args.asset_id)
                result = verify(path, json.loads((path/MARKER).read_text()))
            else:
                with locked():
                    if args.command == 'fetch':
                        from .acquisition import fetch
                        result = fetch(config, args.name, json.loads(Path(args.manifest).read_text()),reclaim=args.reclaim,archive=args.archive)
                    elif args.command == 'prune':
                        result = prune(config, args.name)
                    elif args.command == 'reclaim':
                        result = reclaim(config,args.peak_bytes)
                    else:
                        result = archive(config,args.name) if args.command == 'archive' else restore(config,args.asset_id,args.name)
        print(json.dumps(result, indent=2)); return 1 if result.get('admitted') is False else 0
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        print(json.dumps({'error':str(exc)})); return 1


if __name__ == '__main__':
    raise SystemExit(main())
