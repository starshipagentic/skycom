"""Read-only repair cases derived from outcomes, never private receipt contents."""
import hashlib
import json
from skycom.procedure_history import health, root_path


def case(procedure, root=None, *, reason=None):
    state = health(procedure, root)
    reason = reason or ('quarantined' if state['quarantined'] else
                        'interrupted_execution' if state['last_current_status'] == 'started' else
                        'latest_execution_failed' if state['last_current_status'] in ('failed', 'executor_error') else None)
    if reason is None:
        return None
    if reason not in ('quarantined', 'interrupted_execution', 'latest_execution_failed', 'qualification_failed'):
        raise ValueError('Unknown repair reason')
    identity = {'procedure': procedure['id'], 'version': procedure['version'],
                'source_fingerprint': state['source_fingerprint']}
    return dict(identity,
                case_id=hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest(),
                reason=reason,
                current_source_attempts=state['current_source_attempts'],
                current_source_passes=state['current_source_passes'],
                failure_stages=state['failure_stages'],
                historical_failure_stages=state['historical_failure_stages'],
                unreadable_receipts=state['unreadable_receipts'],
                required_outcome_checks=list(procedure['success']),
                next_steps=(['Recover the existing durable task and reconcile its receipt before considering another dispatch.']
                            if reason == 'interrupted_execution' else
                            ['Reproduce the recorded failure within the original authorized scope.',
                             'Diagnose the failing stage; preserve the failed receipt.',
                             'Implement and version a candidate repair.',
                             'Run the full regression suite and authorized live qualification.',
                             'Review and promote the exact candidate before release.']),
                automatic_execution=False)


def queue(root=None):
    from skycom.procedures import CATALOG, EXECUTABLE
    rows = {ident: value for ident in sorted(EXECUTABLE) if (value := case(CATALOG[ident], root)) is not None}
    latest = {}
    for path in (root_path(root).parent/'maintenance').glob('*.json'):
        try:
            record = json.loads(path.read_text())
            started = record['started_at_ns']
            if type(started) is not int:
                continue
            for row in record['procedures']:
                ident = row['procedure']
                if ident in EXECUTABLE and started > latest.get(ident, (-1, None))[0]:
                    latest[ident] = (started, row)
        except (OSError, ValueError, KeyError, TypeError):
            continue
    for ident, (_, row) in latest.items():
        if ident in rows or row.get('status') != 'repair_required':
            continue
        current = health(CATALOG[ident], root)
        if row.get('source_fingerprint') == current['source_fingerprint']:
            rows[ident] = case(CATALOG[ident], root, reason='qualification_failed')
    priorities = {'quarantined': 0, 'interrupted_execution': 1, 'latest_execution_failed': 2, 'qualification_failed': 3}
    return sorted(rows.values(), key=lambda row: (priorities[row['reason']], row['procedure']))
