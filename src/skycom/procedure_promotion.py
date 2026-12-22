"""Reviewed, immutable procedure releases bound to source and qualification."""
import hashlib
import json
import os
from pathlib import Path
import time
import uuid
from skycom.procedure_history import fingerprint,health,root_path
from skycom.procedure_qualification import status as qualification_status,directory as qualifications,suite_identity,qualification_parameters


def directory(root=None):return root_path(root).parent/'promotions'
def digest(data):return hashlib.sha256(data).hexdigest()


def records(root=None):
    rows=[]
    for path in directory(root).glob('*.json'):
        try:rows.append(json.loads(path.read_text()))
        except (OSError,ValueError):raise ValueError('Unreadable promotion record') from None
    return rows


def status(procedure,root=None,*,parameters=None):
    from skycom.procedures import parameters_for
    try:
        parameters=qualification_parameters(procedure['id'],parameters)
        source=fingerprint(procedure);suite=suite_identity()
        candidates=[r for r in records(root) if r.get('procedure')==procedure['id'] and r.get('parameters')==parameters
                    and r.get('version')==procedure['version'] and r.get('source_fingerprint')==source and r.get('suite_fingerprint')==suite]
        if not candidates:return {'promoted':False,'reason':'No reviewed release for current source and parameters'}
        latest=max(candidates,key=lambda r:r['created_at_ns'])
        review=latest['review']
        if digest(json.dumps(review,sort_keys=True).encode())!=latest['review_sha256']:
            raise ValueError('Review evidence changed')
        if any(review.get(k)!=v for k,v in {'procedure':procedure['id'],'version':procedure['version'],
                'source_fingerprint':source,'qualification_id':latest['qualification_id'],'decision':'approve'}.items()):
            raise ValueError('Review is not bound to release')
        import re
        ident=latest['qualification_id']
        if not re.fullmatch('[a-f0-9]{32}',ident):raise ValueError('Invalid qualification identity')
        data=(qualifications(root)/(ident+'.json')).read_bytes()
        if digest(data)!=latest['qualification_sha256']:raise ValueError('Qualification evidence changed')
        admitted=qualification_status(procedure,root,parameters=parameters)
        if not admitted['qualified'] or health(procedure,root)['quarantined']:
            return {'promoted':False,'reason':'Current admission failed or procedure quarantined'}
        return {'promoted':True,'promotion_id':latest['id'],'qualification_id':ident,'reason':'Reviewed release and current admission valid'}
    except (OSError,ValueError,KeyError,TypeError,AttributeError):
        return {'promoted':False,'reason':'Promotion evidence unavailable or inconsistent'}


def promote(procedure_id,review_file,*,root=None,parameters=None):
    from skycom.procedures import CATALOG,EXECUTABLE,parameters_for
    if procedure_id not in EXECUTABLE:raise ValueError('No registered procedure')
    procedure=CATALOG[procedure_id];parameters=qualification_parameters(procedure_id,parameters)
    path=Path(review_file)
    import stat
    info=path.stat()
    if path.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode&0o077:
        raise ValueError('Review must be an owner-only regular file')
    if info.st_size>16384:raise ValueError('Review too large')
    raw=path.read_bytes()
    if len(raw)>16384:raise ValueError('Review too large')
    review=json.loads(raw)
    required={'procedure','version','source_fingerprint','qualification_id','decision','reviewer','rationale'}
    if not isinstance(review,dict) or set(review)!=required:raise ValueError('Review fields do not match schema')
    source=fingerprint(procedure);suite=suite_identity()
    admitted=qualification_status(procedure,root,parameters=parameters)
    if not admitted['qualified'] or health(procedure,root)['quarantined']:raise ValueError('Current qualification and non-quarantined version required')
    if any(review.get(k)!=v for k,v in {'procedure':procedure_id,'version':procedure['version'],
          'source_fingerprint':source,'qualification_id':admitted['qualification_id'],'decision':'approve'}.items()):
        raise ValueError('Review does not approve this exact qualified candidate')
    if any(not isinstance(review[k],str) or not review[k].strip() or len(review[k])>4000 for k in ('reviewer','rationale')):
        raise ValueError('Reviewer and review rationale required')
    folder=directory(root);folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    import fcntl
    lock=os.open(folder/'promotion.lock',os.O_CREAT|os.O_RDWR,0o600)
    try:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for previous in records(root):
            if previous.get('procedure')==procedure_id and previous.get('parameters')==parameters and previous.get('version',0)>=procedure['version']:
                if (previous['version']>procedure['version'] or previous.get('source_fingerprint')!=source
                        or previous.get('suite_fingerprint')==suite):
                    raise ValueError('Version already released; changed code requires a higher reviewed version')
                # Same recipe, new regression suite: retain the old immutable release
                # and require a fresh qualification plus explicit review for renewal.
        data=(qualifications(root)/(admitted['qualification_id']+'.json')).read_bytes()
        # Recheck after loading review/evidence: promotion must not race an edit.
        if fingerprint(procedure)!=source or suite_identity()!=suite or not qualification_status(procedure,root,parameters=parameters)['qualified']:
            raise ValueError('Candidate changed during promotion')
        record={'id':uuid.uuid4().hex,'procedure':procedure_id,'version':procedure['version'],
                'parameters':parameters,'source_fingerprint':source,'suite_fingerprint':suite,
                'qualification_id':admitted['qualification_id'],'qualification_sha256':digest(data),
                'review_sha256':digest(json.dumps(review,sort_keys=True).encode()),'review':review,'created_at_ns':time.time_ns()}
        with os.fdopen(os.open(folder/(record['id']+'.json'),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as stream:
            json.dump(record,stream,sort_keys=True);stream.flush();os.fsync(stream.fileno())
        fd=os.open(folder,os.O_RDONLY)
        try:os.fsync(fd)
        finally:os.close(fd)
        return {'promotion_id':record['id'],**status(procedure,root,parameters=parameters)}
    finally:os.close(lock)
