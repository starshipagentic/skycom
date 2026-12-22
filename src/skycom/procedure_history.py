"""Secret-free procedure outcome accounting; failures never promote a recipe."""
import hashlib
import json
from pathlib import Path


def root_path(root=None):
    return Path(root) if root is not None else Path.home()/'.local/state/skycom/procedures/receipts'


def fingerprint(procedure):
    root=Path(__file__).parent
    # Explicit executable dependencies, not model-selected imports.
    paths=['procedures.py','procedure_history.py','procedure_trace.py','desktop_lease.py']
    if procedure['id']=='website-ente-mfa-check-v1':
        paths += ['mfa_enrollment.py','bench_mfa_site.py','bench_totp.py','native_ente.py',
                  'native_app.py','native_authentication.py','native_ui.py','bench_private_native.py',
                  'browser_journey.py','native_decision.py','lanes/dlaya.py']
    if procedure['id']=='keychain-disposable-roundtrip-v1':
        paths += ['native_keychain.py','native_helpers.py']
    if procedure['id'].startswith('macos-appearance-'):
        paths += ['native_appearance.py']
    if procedure['id']=='chrome-profile-select-v1':
        paths += ['native_chrome_profile.py','native_app.py','lanes/dlaya.py']
    if procedure['id']=='chrome-outlook-calendar-v1':
        paths += ['outlook_calendar.py','outcomes.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/realbrowse.py','lanes/dlaya.py']
    if procedure['id']=='macos-fresh-authentication-v1':
        paths += ['native_authentication.py','native_ui.py','native_app.py','native_helpers.py','lanes/dlaya.py']
    if procedure['id']=='ente-auth-install-check-v1':
        paths += ['app_install.py']
    if procedure['id'] in ('huggingface-saved-login-check-v1','huggingface-login-handoff-v1'):
        paths += ['native_saved_login.py','browser_journey.py','native_ui.py','native_authentication.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/dlaya.py','bench_private_native.py']
    if procedure['id']=='chrome-saved-password-check-v1':
        paths += ['native_password_manager.py','browser_journey.py','native_ui.py','native_authentication.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/dlaya.py']
    if procedure['id']=='chrome-console-capture-v1':
        paths += ['native_console.py','native_ui.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/dlaya.py']
    if procedure['id']=='gmail-search-v1':
        paths += ['gmail_search.py','browser_journey.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/dlaya.py']
    if procedure['id']=='gmail-unsent-draft-v1':
        paths += ['gmail_draft.py','browser_journey.py','native_chrome.py','native_chrome_profile.py','native_app.py','lanes/dlaya.py']
    value={'procedure':procedure,'source':{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in paths}}
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def health(procedure, root=None):
    current=fingerprint(procedure)
    rows=[]; unreadable=0
    for path in root_path(root).glob('*.json'):
        try:
            row=json.loads(path.read_text())
            if not isinstance(row,dict):raise ValueError('not an object')
            if row.get('procedure')==procedure['id'] and row.get('version')==procedure['version']:
                rows.append(row)
        except (OSError,ValueError):
            unreadable+=1
    rows.sort(key=lambda row: row.get('started_at_ns',0))
    streak=0;quarantined=False
    for row in rows:
        if row.get('status') in ('failed','executor_error'):
            streak+=1
            if streak>=3:quarantined=True
        elif row.get('status')=='passed' and row.get('verified') is True:
            streak=0
    # Quarantine is sticky for the version, even if source changes or a later
    # external caller writes a passing receipt. Recovery needs reviewed promotion.
    measured=[r for r in rows if r.get('source_fingerprint')==current]
    from skycom.procedure_trace import STAGES
    def failure_stages(records):
        failures={}
        for row in records:
            if row.get('status') not in ('failed','executor_error'):continue
            stage=row.get('failure_stage')
            stage=stage if stage in STAGES else 'unclassified'
            failures[stage]=failures.get(stage,0)+1
        return failures
    last_status=measured[-1].get('status') if measured else None
    last_status=last_status if last_status in ('passed','failed','executor_error','started') else None
    return {'last_current_status':last_status,'failure_stages':failure_stages(measured),'historical_failure_stages':failure_stages(rows),'procedure':procedure['id'],'version':procedure['version'],
            'source_fingerprint':current,'quarantined':quarantined,
            'current_source_attempts':len(measured),
            'current_source_passes':sum(r.get('status')=='passed' and r.get('verified') is True for r in measured),
            'current_source_unfinished':sum(r.get('status')=='started' for r in measured),
            'historical_attempts':len(rows),'unreadable_receipts':unreadable}
