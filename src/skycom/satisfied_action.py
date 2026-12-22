"""Recognize state-setting actions already proven by current readback."""
def satisfied(proposal,observation):
    if proposal.get('op')!='fill':return False
    targets=[a for a in observation.get('actions',[]) if a.get('ref')==proposal.get('ref')]
    if len(targets)!=1:return False
    target=targets[0]
    return (target.get('matchesLastFill') is True and
            isinstance(proposal.get('value'),str) and
            target.get('lastFill')==proposal['value'])
