"""Caller-declared ordered native outcomes for the ordinary controller."""
import json
import re
from pathlib import Path
from skycom.structured_procedures import bind
from skycom.procedure_history import root_path
from skycom.tasks import read


class RequiredProcedures:
    def __init__(self, identifiers, parameters=None, bindings_file=None):
        self.order = list(identifiers)
        self.contracts = bind(self.order, parameters)
        from skycom.procedures import CATALOG
        self.descriptions={key:{'task':CATALOG[key]['task'],'state':CATALOG[key].get('state',''),
                                'scope_limits':list(CATALOG[key].get('scope_limits',[])),
                                'checks':list(CATALOG[key]['success'])} for key in self.contracts}
        self.completed = []
        self.receipts = set()
        self.bindings_file = str(Path(bindings_file).expanduser().resolve()) if bindings_file else None
        self.binding_digest = None
        if self.bindings_file:
            from skycom.procedures import read_bindings, bindings_digest
            frozen = {key:value['parameters'] for key,value in self.contracts.items()}
            self.binding_digest = bindings_digest(frozen)
            read_bindings(self.bindings_file,self.order,self.binding_digest)

    def instructions(self):
        from skycom.procedure_transport import AUTH_PROCEDURES
        import shlex
        text = ('Required native procedures, fixed by the caller in execution order: '
                + json.dumps(self.order)
                + '. DONE is rejected until their linked receipts verify every required check. '
                + 'Individual procedure run commands need --durable; skycom sequence is already durable and takes no --durable flag.')
        text += ' Declared capabilities and limits (not evidence of execution yet): '+json.dumps(self.descriptions)
        if (len(self.order) > 1 and not set(self.order) & AUTH_PROCEDURES
                and (self.bindings_file or all(not value['parameters'] for value in self.contracts.values()))):
            text += (' Prefer this one resumable command for the declared sequence: RUN: '
                     + shlex.join(self.sequence_argv())
                     + '. Do not read the private bindings file into model context. It executes and verifies the declared procedures in order; afterward still check whether the original request has any other unmet requirement.')
        return text

    def verified_evidence(self):
        return {'verified_procedures':[{ 'id':key,**self.descriptions[key]} for key in self.completed],
                'remaining_required_procedures':self.pending(),
                'meaning':'These linked receipts have been checked against frozen contracts. Their listed checks succeeded. Do not repeat verified work. Assess only any original task requirements outside these capabilities.'}

    def sequence_argv(self):
        return ['skycom','sequence']+self.pending()+(['--bindings-file',self.bindings_file,'--bindings-sha256',self.binding_digest] if self.bindings_file else [])

    def pending(self):
        return self.order[len(self.completed):]

    def before(self, argv, *, verify_bindings=True):
        if argv and argv[:2] == ['skycom', 'sequence']:
            if not self.pending() or argv != self.sequence_argv():
                raise ValueError('Sequence must exactly match all remaining declared procedures')
            if self.bindings_file and verify_bindings:
                from skycom.procedures import read_bindings
                read_bindings(self.bindings_file,self.order,self.binding_digest)
        if argv and argv[:3] == ['skycom', 'procedure', 'run']:
            if self.bindings_file:
                raise ValueError('Use the prepared bound sequence; do not reconstruct private parameters')
            if len(argv) < 4 or not self.pending() or argv[3] != self.pending()[0]:
                raise ValueError('Required procedures must run once in declared order; remaining: '+', '.join(self.pending()))
            if '--durable' not in argv:
                raise ValueError('Required procedures need --durable for linked receipt verification')

    def record(self, argv, output, exit_code):
        if argv and argv[:2] == ['skycom', 'sequence']:
            self.before(argv, verify_bindings=False)
            matches = re.findall(r'^SKYCOM sequence task: ([a-f0-9]{32})$', output, re.M)
            if exit_code or len(matches) != 1:
                raise ValueError('Sequence unfinished; resume its durable parent before another attempt')
            events = read(matches[0])
            start = events[0]
            links = [e for e in events if e['kind'] == 'sequence_child']
            if (start.get('task_kind') != 'procedure_sequence' or start.get('order') != self.pending()
                    or [e['index'] for e in links] != list(range(len(self.pending())))):
                raise ValueError('Sequence journal differs from declared requirements')
            for link in links:
                self._record_task(link['child_id'])
            return
        if not argv or argv[:3] != ['skycom', 'procedure', 'run']:
            return
        self.before(argv)
        if exit_code:
            raise ValueError('Required procedure failed; recover its durable task before another attempt')
        matches = re.findall(r'^SKYCOM procedure task: ([a-f0-9]{32})$', output, re.M)
        if len(matches) != 1:
            raise ValueError('Required procedure returned no unique durable task')
        self._record_task(matches[0])

    def _record_task(self, task_id):
        events = read(task_id)
        start = events[0]
        ident = self.pending()[0]
        contract = self.contracts[ident]
        dispatches = [e for e in events if e['kind'] == 'procedure_dispatch']
        if (start.get('task_kind') != 'procedure' or start.get('procedure') != ident
                or start.get('source_fingerprint') != contract['fingerprint']
                or start.get('procedure_version') != contract['version']
                or start.get('parameters', {}) != contract['parameters']
                or Path(start['receipt_root']).resolve() != root_path().resolve()
                or len(dispatches) != 1):
            raise ValueError('Required procedure journal does not match the frozen contract')
        receipt_id = dispatches[0]['receipt_id']
        if not re.fullmatch('[a-f0-9]{32}', receipt_id) or receipt_id in self.receipts:
            raise ValueError('Invalid or reused required receipt')
        receipt = json.loads((root_path()/(receipt_id+'.json')).read_text())
        if (receipt.get('procedure') != ident or receipt.get('version') != contract['version']
                or receipt.get('source_fingerprint') != contract['fingerprint']
                or receipt.get('parameters', {}) != contract['parameters']
                or receipt.get('status') != 'passed' or receipt.get('verified') is not True
                or not isinstance(receipt.get('checks'), dict)
                or not all(receipt['checks'].get(k) is True for k in contract['checks'])):
            raise ValueError('Required procedure has no matching verified receipt')
        self.receipts.add(receipt_id)
        self.completed.append(ident)
