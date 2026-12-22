"""Durable registered procedure dispatch; uncertain attempts never replay."""
import json
import sys
import uuid
from skycom.tasks import Journal, timed_call
from skycom.procedure_history import fingerprint, root_path
from skycom.procedures import CATALOG, EXECUTABLE, eligible, execute, select, parameters_for


def result(journal, status, reason):
    journal.append('result', status=status, reason=reason)
    print(json.dumps({'task_id': journal.id, 'status': status, 'reason': reason}))
    return 0 if status == 'verified' else 2


def run(journal, decider=None):
    start = journal.events[0]
    if 'scope' in start:
        selection = next((e for e in journal.events if e['kind']=='procedure_selection'), None)
        if selection is None:
            if any(key not in CATALOG or fingerprint(CATALOG[key]) != value
                   for key, value in start['scope'].items()):
                return result(journal, 'unfinished', 'Scoped procedure source changed before selection.')
            if decider is None:
                from skycom.native_decision import choose
                class EndpointDecider:
                    def select(self, actions, goal, **kwargs):
                        choice=choose(start['decision_endpoint'], actions, goal, model=start['model'])[0][0]
                        journal.append('procedure_decision',model=start['model'],choice=choice,
                                       offered=[{k:row.get(k) for k in ('node','role','label')} for row in actions])
                        return choice
                decider = EndpointDecider()
            try:
                allowed=start['scope']
                if start.get('promoted_only'):
                    from skycom.procedure_promotion import status as promoted_status
                    allowed=[key for key in allowed if promoted_status(CATALOG[key],start['receipt_root'],parameters=start['contracts'][key].get('parameters',{}))['promoted']]
                if start.get('qualified_only'):
                    from skycom.procedure_qualification import status
                    allowed=[key for key in allowed if status(CATALOG[key],start['receipt_root'],parameters=start['contracts'][key].get('parameters',{}))['qualified']]
                selected = timed_call(journal, 'model', 'procedure-selection', select,
                                      dict(start['facts'], macos=sys.platform=='darwin'), decider, start['task'],
                                      allowed_ids=allowed, root=start['receipt_root'], model=start['model'],
                                      parameters={key:value.get('parameters',{}) for key,value in start['contracts'].items()})
            except Exception as exc:
                journal.append('selection_error', error_type=type(exc).__name__)
                return result(journal, 'unfinished', 'Procedure selection failed before dispatch.')
            selection = journal.append('procedure_selection', procedure=selected['id'] if selected else None)
        if selection['procedure'] is None:
            return result(journal, 'unfinished', 'No applicable procedure within the authorized scope.')
        key = selection['procedure']
        if key not in start['scope']:
            return result(journal, 'unfinished', 'Selection is outside the original scope.')
        start = dict(start, procedure=key, source_fingerprint=start['scope'][key],
                     parameters=start['contracts'][key].get('parameters',{}),
                     procedure_version=start['contracts'][key]['version'],
                     success_checks=start['contracts'][key]['success'])
    procedure = CATALOG.get(start['procedure'])
    dispatch = next((e for e in journal.events if e['kind'] == 'procedure_dispatch'), None)
    if dispatch:
        # Even if the task process died after the adapter finished, its linked
        # receipt can prove this attempt. Do not execute or reselect on resume.
        try:
            receipt = json.loads((root_path(start['receipt_root']) / (dispatch['receipt_id']+'.json')).read_text())
        except (OSError, ValueError):
            receipt = {}
        valid = (isinstance(receipt, dict)
                 and receipt.get('procedure') == start['procedure']
                 and receipt.get('version') == start['procedure_version']
                 and receipt.get('source_fingerprint') == start['source_fingerprint']
                 and receipt.get('parameters',{}) == start.get('parameters',{})
                 and receipt.get('status') == 'passed'
                 and receipt.get('verified') is True
                 and isinstance(receipt.get('checks'), dict)
                 and all(receipt.get('checks', {}).get(k) is True for k in start['success_checks']))
        if valid:
            journal.append('procedure_recovered', receipt_id=dispatch['receipt_id'])
            return result(journal, 'verified', 'Linked receipt verifies the original attempt; no action repeated.')
        return result(journal, 'unfinished', 'Dispatched procedure has no matching verified receipt; execution will not be repeated.')
    facts = dict(start['facts'], macos=sys.platform == 'darwin')
    if start.get('promoted_only') and procedure is not None:
        from skycom.procedure_promotion import status as promoted_status
        promotion=promoted_status(procedure,start['receipt_root'],parameters=start.get('parameters',{}))
        if not promotion['promoted']:return result(journal,'unfinished','Procedure lacks a current reviewed promotion.')
        journal.append('procedure_promotion_checked',promotion_id=promotion['promotion_id'])
    if start.get('qualified_only') and procedure is not None:
        from skycom.procedure_qualification import status
        if not status(procedure,start['receipt_root'],parameters=start.get('parameters',{}))['qualified']:
            return result(journal, 'unfinished', 'Procedure lacks current-source development admission.')
    if (procedure is None or procedure['id'] not in EXECUTABLE
            or fingerprint(procedure) != start['source_fingerprint']
            or procedure not in eligible(facts, root=start['receipt_root'])):
        return result(journal, 'unfinished', 'Procedure source or prerequisites changed before dispatch.')
    ident = uuid.uuid4().hex
    journal.append('procedure_dispatch', receipt_id=ident)
    try:
        receipt = timed_call(journal, 'procedure', procedure['id'], execute,
                             procedure, facts, root=start['receipt_root'], receipt_id=ident,
                             selected_by_jev='scope' in start,parameters=start.get('parameters',{}))
    except Exception as exc:
        journal.append('procedure_error', error_type=type(exc).__name__)
        return result(journal, 'unfinished', 'Procedure execution failed; inspect its linked receipt.')
    journal.append('procedure_receipt', receipt_id=ident, verified=receipt['verified'], checks=receipt['checks'])
    return result(journal, 'verified' if receipt['verified'] else 'unfinished',
                  'Independent procedure checks passed.' if receipt['verified'] else 'Procedure checks failed.')


def initialize(journal, procedure_id, facts, *, receipt_root=None, qualified_only=False, promoted_only=False, parameters=None):
    if procedure_id not in EXECUTABLE:
        raise ValueError('Procedure has no registered executor')
    procedure = CATALOG[procedure_id]
    parameters = parameters_for(procedure_id, parameters)
    bound = {key: facts.get(key) is True for key in procedure['requires']}
    journal.append('start', task_kind='procedure', version=1,
                   task=procedure['task'], procedure=procedure_id,
                   procedure_version=procedure['version'], facts=bound, parameters=parameters,
                   source_fingerprint=fingerprint(procedure), success_checks=procedure['success'],
                   qualified_only=qualified_only, promoted_only=promoted_only,
                   receipt_root=str(root_path(receipt_root).resolve()))


def start(procedure_id, facts, *, receipt_root=None, qualified_only=False, promoted_only=False, parameters=None):
    with Journal() as journal:
        initialize(journal, procedure_id, facts, receipt_root=receipt_root,
                   qualified_only=qualified_only, promoted_only=promoted_only, parameters=parameters)
        print('SKYCOM procedure task: '+journal.id, flush=True)
        return run(journal)


def resume(task_id):
    with Journal(task_id) as journal:
        if journal.events[0].get('task_kind') != 'procedure':
            raise ValueError('Not a procedure task')
        journal.append('resume', origin='assistant/operator')
        return run(journal)


def start_route(goal, facts, allowed_ids, endpoint, model, *, receipt_root=None, decider=None, qualified_only=False, promoted_only=False, parameters=None):
    """Persist caller scope before inference; selection never creates authority."""
    scope = sorted(set(allowed_ids))
    if not scope or not set(scope).issubset(EXECUTABLE):
        raise ValueError('A nonempty scope of registered executors is required')
    if not isinstance(goal, str) or not goal.strip() or not endpoint or not model:
        raise ValueError('Non-secret goal, endpoint and explicit model are required')
    bindings={key:parameters_for(key,(parameters or {}).get(key)) for key in scope}
    bound = {key: facts.get(key) is True for ident in scope for key in CATALOG[ident]['requires']}
    with Journal() as journal:
        journal.append('start', task_kind='procedure', version=2, task=goal,
                       scope={key:fingerprint(CATALOG[key]) for key in scope},
                       contracts={key:{'version':CATALOG[key]['version'], 'success':list(CATALOG[key]['success']),'parameters':bindings[key]} for key in scope},
                       facts=bound, decision_endpoint=endpoint, model=model,
                       qualified_only=qualified_only,promoted_only=promoted_only,
                       receipt_root=str(root_path(receipt_root).resolve()))
        print('SKYCOM procedure task: '+journal.id, flush=True)
        return run(journal, decider)
