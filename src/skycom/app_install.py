"""Pinned Ente Auth installation proof in an exclusive Skycom-owned directory."""
import hashlib
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import tempfile
import urllib.request
from skycom.procedure_trace import call
from skycom.desktop_lease import session

VERSION='4.4.25'
URL='https://github.com/ente-io/ente/releases/download/auth-v4.4.25/ente-auth-v4.4.25.dmg'
SHA256='a1a2f979feb28d4b1cf210190ed0e2efe22cbbb42edc2c22545fd244567049c0'
ARCHIVE_BYTES=45356880
MAX_APP_BYTES=256*1024**2
RESERVE_BYTES=20*1024**3
TEAM='6Z68YJY9Q2'
BUNDLE='io.ente.auth.mac'


def run(*args):return subprocess.run(args,check=True,capture_output=True,timeout=120)

def verify_archive(path):
    digest=hashlib.sha256();size=0
    with Path(path).open('rb') as stream:
        while block:=stream.read(1024*1024):size+=len(block);digest.update(block)
    if size!=ARCHIVE_BYTES or digest.hexdigest()!=SHA256:raise ValueError('Installer size or pinned checksum mismatch')
    return True

def verify_bundle(path):
    info=plistlib.loads((path/'Contents/Info.plist').read_bytes())
    if info.get('CFBundleIdentifier')!=BUNDLE or info.get('CFBundleShortVersionString')!=VERSION:
        raise ValueError('Installed application identity/version mismatch')
    run('/usr/bin/codesign','--verify','--deep','--strict',str(path))
    details=run('/usr/bin/codesign','-dv','--verbose=4',str(path)).stderr.decode()
    if 'TeamIdentifier='+TEAM not in details.splitlines():raise ValueError('Application publisher mismatch')
    run('/usr/sbin/spctl','--assess','--type','execute',str(path))
    return True

def refresh_apps():
    from Foundation import NSRunLoop,NSDate
    NSRunLoop.currentRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(.01))


def exited(app):
    refresh_apps()
    return bool(app.isTerminated())


def running_apps():
    refresh_apps()
    from AppKit import NSWorkspace
    return [a for a in NSWorkspace.sharedWorkspace().runningApplications() if a.bundleIdentifier()==BUNDLE]


@session
def launch_check(path):
    import time
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    from skycom.native_app import frontmost_application,activate_pid
    if running_apps():raise ValueError('Quit existing Ente normally before testing the installed copy')
    path=Path(path).resolve();verify_bundle(path)
    front=frontmost_application();owned=None
    try:
        run('/usr/bin/open','-a',str(path))
        end=time.monotonic()+15
        while time.monotonic()<end:
            matches=[a for a in running_apps() if Path(str(a.bundleURL().path())).resolve()==path]
            if len(matches)==1:
                owned=matches[0]
                windows=attr(AS.AXUIElementCreateApplication(int(owned.processIdentifier())),'AXWindows') or []
                if windows:return {'launched':True,'launch_window_verified':True}
            time.sleep(.1)
        raise RuntimeError('Installed copy did not expose a window within launch timeout')
    finally:
        if owned is not None:
            if not owned.terminate():raise RuntimeError('Owned installed app refused normal quit')
            end=time.monotonic()+10
            while not exited(owned) and time.monotonic()<end:time.sleep(.1)
            if not exited(owned):raise RuntimeError('Owned installed app did not exit normally')
        if front is not None:activate_pid(int(front.processIdentifier()))


def install(*,download=False,launch=False):
    if launch and running_apps():raise ValueError('Quit existing Ente normally before testing the installed copy')
    root=Path.home()/'.local/state/skycom/app-installs'
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    if root.is_symlink():raise ValueError('Application install root must not be a symlink')
    free=shutil.disk_usage(root).free
    if free < RESERVE_BYTES+ARCHIVE_BYTES+MAX_APP_BYTES:
        raise ValueError('Installation would breach the 20 GiB free-space reserve')
    folder=Path(tempfile.mkdtemp(prefix='ente-'+VERSION+'-',dir=root));folder.chmod(0o700)
    record={'downloaded':False,'archive_verified':False,'installed_verified':False,'installer_detached':False,
            'launched':False,'working_installation_untouched':True,'installed_path':str(folder/'Ente Auth.app')}
    if download:
        archive=folder/'installer.dmg'
        def fetch():
            fd=os.open(archive,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,'wb') as target,urllib.request.urlopen(URL,timeout=60) as response:
                if not response.url.startswith('https://'):raise ValueError('Installer redirect downgraded HTTPS')
                size=0
                while block:=response.read(1024*1024):
                    size+=len(block)
                    if size>ARCHIVE_BYTES:raise ValueError('Installer exceeds pinned size')
                    target.write(block)
                target.flush();os.fsync(target.fileno())
        call('download_installer',fetch);record['downloaded']=True
    else:
        candidates=list((Path.home()/'Library/Caches/Homebrew/downloads').glob('*--ente-auth-v'+VERSION+'.dmg'))
        if len(candidates)!=1:raise ValueError('Unique cached pinned installer not found; request download explicitly')
        archive=candidates[0]
    record['archive_verified']=call('verify_installer',verify_archive,archive)
    mount=folder/'mount';mount.mkdir();mounted=False
    try:
        call('mount_installer',run,'/usr/bin/hdiutil','attach','-readonly','-nobrowse','-mountpoint',str(mount),str(archive))
        mounted=True
        source=mount/'Ente Auth.app'
        call('verify_app_source',verify_bundle,source)
        size=sum(p.stat().st_size for p in source.rglob('*') if p.is_file())
        if size>MAX_APP_BYTES:raise ValueError('Expanded app exceeds installation budget')
        if shutil.disk_usage(root).free < RESERVE_BYTES+size:raise ValueError('Free-space reserve changed before copy')
        destination=folder/'Ente Auth.app';destination.mkdir(mode=0o700)
        call('copy_application',run,'/usr/bin/ditto',str(source),str(destination))
        record['installed_verified']=call('verify_installed_app',verify_bundle,destination)
        record['installed_bytes']=size
    finally:
        if mounted:
            call('detach_installer',run,'/usr/bin/hdiutil','detach',str(mount))
            record['installer_detached']=True
    record['space_reserve_preserved']=shutil.disk_usage(root).free>=RESERVE_BYTES
    record['launch_requested']=launch
    if launch:record.update(call('launch_installed_app',launch_check,folder/'Ente Auth.app'))
    record['requested_launch_verified']=not launch or record.get('launch_window_verified') is True
    return record
