"""Explicit native requirements inside a browser-bound durable task."""
import json
import sys
import uuid
from skycom.procedures import CATALOG, EXECUTABLE, execute, parameters_for
from skycom.procedure_history import fingerprint, root_path
from skycom.tasks import timed_call


def bind(ids, parameters=None):
    if not set(ids).issubset(EXECUTABLE):raise ValueError('Unknown native procedure')
    parameters=parameters or {}
    if set(parameters)-set(ids):raise ValueError('Parameters supplied outside procedure scope')
    return {key:{'fingerprint':fingerprint(CATALOG[key]),'version':CATALOG[key]['version'],
                 'checks':list(CATALOG[key]['success']), 'task':CATALOG[key]['task'],
                 'parameters':parameters_for(key,parameters.get(key))} for key in sorted(set(ids))}


def completed(journal):
    return {e['procedure'] for e in journal.events if e['kind']=='native_verified'}


def ready(journal):
    return set(journal.events[0].get('cfg',{}).get('procedure_scope',{})).issubset(completed(journal))


def recover(journal):
    scope=journal.events[0].get('cfg',{}).get('procedure_scope',{})
    for dispatch in [e for e in journal.events if e['kind']=='native_dispatch']:
        key=dispatch['procedure']
        if key in completed(journal):continue
        try:receipt=json.loads((root_path()/(dispatch['receipt_id']+'.json')).read_text())
        except (OSError,ValueError):receipt={}
        contract=scope[key]
        valid=(isinstance(receipt,dict) and receipt.get('procedure')==key
               and receipt.get('version')==contract['version']
               and receipt.get('source_fingerprint')==contract['fingerprint']
               and receipt.get('parameters',{})==contract.get('parameters',{})
               and receipt.get('verified') is True and receipt.get('status')=='passed'
               and isinstance(receipt.get('checks'),dict)
               and all(receipt['checks'].get(k) is True for k in contract['checks']))
        if not valid:raise ValueError('Native procedure has an uncertain or failed effect; no replay: '+key)
        journal.append('native_verified',procedure=key,receipt_id=dispatch['receipt_id'],checks=receipt['checks'])


def perform(journal, key):
    scope=journal.events[0]['cfg'].get('procedure_scope',{})
    if key not in scope or key in completed(journal):raise ValueError('Procedure not authorized or already completed')
    if any(e['kind']=='native_dispatch' and e['procedure']==key for e in journal.events):
        raise ValueError('Native attempt already dispatched; recover its receipt first')
    if fingerprint(CATALOG[key])!=scope[key]['fingerprint']:raise ValueError('Native procedure source changed')
    if journal.events[0]['cfg'].get('qualified_procedures'):
        from skycom.procedure_qualification import status
        admission=status(CATALOG[key],parameters=scope[key].get('parameters',{}))
        journal.append('native_admission',procedure=key,**admission)
        if not admission['qualified']:raise ValueError('Native procedure lacks current-source admission')
    facts=dict.fromkeys(CATALOG[key]['requires'],True);facts['macos']=sys.platform=='darwin'
    ident=uuid.uuid4().hex
    journal.append('native_dispatch',procedure=key,receipt_id=ident,selection='structured generative controller')
    timed_call(journal,'procedure',key,execute,CATALOG[key],facts,receipt_id=ident,structured_selection=True,
               parameters=scope[key].get('parameters',{}))
    recover(journal)
