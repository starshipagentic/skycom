"""Owned console fixture for profile-scoped procedural qualification."""
from contextlib import contextmanager
import json
from pathlib import Path

MARKER = 'SKYCOM_BENCH_ERROR_7319'


@contextmanager
def trial(profile, directory, index, state):
    from skycom.bench_cases import fixture
    from skycom.browser_journey import owned_tab, wait_for
    from skycom.desktop_lease import acquire
    output = Path(directory)/('console-'+str(index)+'.json')
    from skycom.native_app import frontmost_application, activate_pid
    with acquire():
        front = frontmost_application()
        if front is None:
            raise RuntimeError('Console qualification requires an observable foreground app')
        original_pid = int(front.processIdentifier())
        try:
            with fixture() as (url, _), owned_tab(state, url, profile) as js:
                if not wait_for(js, "document.title==='Skycom Bench fixture'"):
                    raise RuntimeError('Console qualification fixture did not load')
                yield {'profile':profile, 'tab_id':int(js.tab_id), 'output_path':str(output)}
        finally:
            activate_pid(original_pid)
            restored = frontmost_application()
            state['restored'] = (state.get('restored') is True and restored is not None
                                 and int(restored.processIdentifier()) == original_pid)


def readback(parameters):
    path = Path(parameters['output_path'])
    data = json.loads(path.read_text())
    return path.stat().st_mode & 0o777 == 0o600 and any(MARKER in line for line in data['lines'])
