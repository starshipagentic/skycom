"""Exact-binding evidence projection; private parameter values never leave this module."""
import json
from skycom.procedure_history import fingerprint,root_path
from skycom.procedure_trace import STAGES


def bound_summary(procedure,parameters,root=None):
    target=json.dumps(parameters,sort_keys=True,separators=(',',':'),allow_nan=False)
    source=fingerprint(procedure)
    result={'scope':'exact prepared parameters','current_attempts':0,'current_passes':0,
            'historical_attempts':0,'historical_passes':0,'unreadable_receipts':0,'failure_stages':{}}
    for path in root_path(root).glob('*.json'):
        try:
            row=json.loads(path.read_text())
            if not isinstance(row,dict):raise ValueError('invalid receipt')
            if row.get('procedure')!=procedure['id'] or row.get('version')!=procedure['version']:continue
            # Missing parameters are not evidence for an explicitly bound request.
            if 'parameters' not in row:continue
            if json.dumps(row['parameters'],sort_keys=True,separators=(',',':'),allow_nan=False)!=target:continue
        except (OSError,ValueError,TypeError):
            result['unreadable_receipts']+=1;continue
        passed=row.get('status')=='passed' and row.get('verified') is True
        result['historical_attempts']+=1;result['historical_passes']+=int(passed)
        if row.get('source_fingerprint')!=source:continue
        result['current_attempts']+=1;result['current_passes']+=int(passed)
        if row.get('status') in ('failed','executor_error'):
            stage=row.get('failure_stage');stage=stage if stage in STAGES else 'unclassified'
            result['failure_stages'][stage]=result['failure_stages'].get(stage,0)+1
    return result
