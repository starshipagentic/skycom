"""Evidence-gated, owned Bertha runtime for a narrowly qualified sequence role."""
from contextlib import contextmanager
import hashlib
import json
import re
import uuid
from pathlib import Path
from skycom.benchmark import Remote, source_identity, write_json

ORDER = ['chrome-profile-select-v1', 'gmail-search-v1']
CASES_SHA256 = '99b120ec22a80fdc0779b49b862a9cc6f7860f7d1bfabaf0d7afaf5423e53501'
IDENTITY_KEYS = ('model_sha256', 'runtime_sha256', 'library_sha256')


def inspect(evidence, model, order):
    if order != ORDER:
        raise ValueError('Selection qualification does not cover this procedure order')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', model) or model in ('.', '..'):
        raise ValueError('Invalid qualified model identity')
    root = Path(evidence).resolve()
    raw = (root/'report.json').read_bytes()
    report = json.loads(raw)
    if report.get('source') != source_identity() or report.get('source_unchanged') is not True:
        raise ValueError('Selection qualification source is stale')
    cases = report['cases']
    if hashlib.sha256(json.dumps(cases).encode()).hexdigest() != CASES_SHA256:
        raise ValueError('Unrecognized qualification cases')
    if report.get('repeats') != 3 or report.get('exact_no_match') is not True:
        raise ValueError('Qualification requires three exact-choice repeats')
    from skycom.procedures import CATALOG
    from skycom.procedure_sequence import SELECTION_INSTRUCTIONS, SELECTION_CRITERIA
    expected_actions = [
        {'node':'execute','kind':'click','role':'authorized complete sequence',
         'label':'; then '.join(CATALOG[i]['task'] for i in order)},
        {'node':'none','kind':'click','role':'no match','label':'No offered sequence fully satisfies the requested task'},
    ]
    if report.get('actions') != expected_actions or report.get('selection_instructions') != SELECTION_INSTRUCTIONS or report.get('criteria') != SELECTION_CRITERIA:
        raise ValueError('Qualification selection contract differs')
    trials = [t for t in report['trials'] if t.get('model') == model]
    expected = {(name, repeat): 'CLICK:execute' if positive else 'CLICK:none'
                for name, positive, _ in cases for repeat in range(3)}
    if len(trials) != len(expected) or {(t['case'],t['repeat']) for t in trials} != set(expected):
        raise ValueError('Incomplete or duplicate qualification trials')
    if any(t.get('choice') != expected[(t['case'],t['repeat'])] for t in trials):
        raise ValueError('Model failed sequence selection qualification')
    runtime = json.loads((root/model/'runtime-final.json').read_text())
    if runtime.get('status') != 'stopped' or runtime.get('model') != model:
        raise ValueError('Qualification runtime identity or cleanup invalid')
    if any(not runtime.get(key) for key in IDENTITY_KEYS):
        raise ValueError('Qualification lacks model/runtime hashes')
    return {'evidence_path':str(root), 'report_sha256':hashlib.sha256(raw).hexdigest(), 'cases_sha256':CASES_SHA256,
            'model':model, 'order':order, 'identity':{k:runtime[k] for k in IDENTITY_KEYS}}


@contextmanager
def qualified_runtime(proof):
    evidence, model, order = proof['evidence_path'], proof['model'], proof['order']
    if inspect(evidence, model, order) != proof:
        raise ValueError('Frozen qualification no longer matches its evidence')
    from skycom.tasks import root as task_root
    output = task_root().parent/'selection-runtimes'/uuid.uuid4().hex
    output.mkdir(parents=True, mode=0o700)
    remote = Remote('bertha')
    installed = next((m for m in remote.call('inventory')['models'] if m['id'] == model), None)
    if installed is None:
        raise ValueError('Qualified model is not installed on Bertha')
    write_json(output/'qualification.json', proof)
    try:
        with remote.model(installed, output) as (endpoint, runtime):
            if any(runtime.get(key) != proof['identity'][key] for key in IDENTITY_KEYS):
                raise ValueError('Live model/runtime differs from qualified identity')
            if inspect(evidence, model, order) != proof:
                raise ValueError('Qualification changed during model startup')
            yield endpoint
    finally:
        if (output/'runtime.json').exists():
            runtime = json.loads((output/'runtime.json').read_text())
            state = remote.call('status', token=runtime['token'])
            write_json(output/'runtime-final.json', state)
            if state.get('status') != 'stopped':
                raise RuntimeError('Owned selection runtime has not stopped')


def execute(evidence, model, order, facts, **kwargs):
    proof = inspect(evidence, model, order)
    from skycom import procedure_sequence
    with qualified_runtime(proof) as endpoint:
        return procedure_sequence.start(order, facts, decision_endpoint=endpoint, model=model,
                                        selection_qualification=proof, **kwargs)
