"""Independent installed-copy readback and bounded qualification cleanup."""
from pathlib import Path
import shutil
import os
from skycom.app_install import running_apps,verify_bundle


def readback_and_cleanup(receipt):
    root=Path.home()/'.local/state/skycom/app-installs'
    app=Path(receipt.get('installed_path',''))
    if root.is_symlink():raise ValueError('Install root changed to symlink')
    if (app.name!='Ente Auth.app' or app.parent.parent!=root or
            not app.parent.name.startswith('ente-4.4.25-') or app.is_symlink() or app.parent.is_symlink()):
        raise ValueError('Qualification output is not an owned installer copy')
    if any(Path(str(a.bundleURL().path())).resolve()==app.resolve() for a in running_apps()):
        raise ValueError('Installed copy still running; no cleanup performed')
    if os.path.ismount(app.parent/'mount'):raise ValueError('Installer is still mounted')
    verify_bundle(app)
    # Never clean a failed/unverified or arbitrary caller-supplied installation.
    if receipt.get('verified') is not True:raise ValueError('Unverified install cannot enter qualification cleanup')
    shutil.rmtree(app.parent)
    return not app.parent.exists()
