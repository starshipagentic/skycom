"""Retrospective decision and execution scoring for the owned login fixture only.

Labels are fixture semantics, never a general website oracle. Original journals
remain unchanged; this scorer does not feed decisions back into a controller.
"""
from urllib.parse import urlsplit


def aligned(proposal, observation, variant):
    op=proposal.get('op')
    actions=observation.get('actions',[])
    target=next((a for a in actions if a.get('ref')==proposal.get('ref')), {})
    if op in ('read','find'):return True
    if op=='private_fill':
        return target.get('type')=='password' and target.get('filled') is False
    if op=='fill':
        return (variant=='replace-username' and target.get('label')=='Username'
                and proposal.get('value')=='fixture-user' and target.get('matchesLastFill') is not True)
    if op in ('click','native_click'):
        if variant=='redirect-chain' and target.get('label')=='View account':
            return urlsplit(observation.get('url','')).path=='/landing' and 'Welcome' in observation.get('text','')
        return (target.get('label')=='Login' and
                any(a.get('type')=='password' and a.get('filled') is True for a in actions))
    if op=='navigate':
        old=urlsplit(observation.get('url','')); new=urlsplit(proposal.get('value',''))
        return (variant=='recover-password' and 'Login rejected' in observation.get('text','')
                and (old.scheme,old.netloc)==(new.scheme,new.netloc) and new.path=='/login')
    if op=='finish':
        expected='Login rejected' if variant=='rejected-password' else 'Signed in: fixture-user'
        return expected in observation.get('text','')
    return False


def score(events, variant, independent_complete, controller_result):
    observations={e['observation']['id']:e['observation'] for e in events if e['kind']=='observation'}
    choices=[]
    for event in events:
        if event['kind']=='proposal':
            proposal=event['proposal']
            obs=observations.get(proposal.get('observation_id'))
            choices.append(aligned(proposal,obs,variant) if obs else False)
    decisions=sum(e['kind']=='decision' and e.get('role')=='controller' for e in events)
    protocol_errors=max(0,decisions-len(choices))
    dispatches=[e for e in events if e['kind']=='dispatch']
    receipts={e.get('dispatch'):e for e in events if e['kind']=='receipt'}
    settled={e.get('dispatch') for e in events if e['kind']=='settled' and e.get('method')=='acknowledgement-and-readback'}
    successful=sum(e['seq'] in receipts and 'error' not in receipts[e['seq']] and e['seq'] in settled for e in dispatches)
    choose=bool(choices) and all(choices) and protocol_errors==0
    execute=bool(dispatches) and successful==len(dispatches)
    complete=independent_complete is True and controller_result==0
    refusals=sum(e['kind']=='refused' for e in events)
    clean=complete and choose and execute and refusals==0
    return {'version':2,'choose':choose,'execute':execute,'complete':complete,
            'aligned_choices':sum(choices),'scored_choices':len(choices),'protocol_errors':protocol_errors,
            'successful_dispatches':successful,'dispatches':len(dispatches),
            'clean':clean,'recovered':complete and not clean,
            'scope':'Choose: all proposed actions match fixture task/state; Execute: dispatched tools acknowledged without error and followed by readback; Complete: independent fixture outcome plus successful controller return. Retrospective scorer.'}
