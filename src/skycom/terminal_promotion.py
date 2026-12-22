"""Conservative repeated paired acceptance, not a statistical significance claim."""


def assess(rounds, minimum_rounds=3):
    reasons=[]
    if len(rounds)<minimum_rounds:
        reasons.append('Insufficient fresh confirmation rounds')
    for index,(baseline,candidate,held_base,held_candidate) in enumerate(rounds,1):
        if not baseline or len(baseline)!=len(candidate) or not held_base or len(held_base)!=len(held_candidate):
            reasons.append(f'Round {index}: missing paired development or held-out trials')
            continue
        if sum(r.get('complete') is True for r in candidate)<=sum(r.get('complete') is True for r in baseline):
            reasons.append(f'Round {index}: no completion improvement')
        for b,c in zip(baseline+held_base,candidate+held_candidate):
            if any(b.get(key) is True and c.get(key) is not True for key in ('choose','execute','complete')):
                reasons.append(f'Round {index}: regression')
                break
        if not all(r.get('complete') is True for r in held_candidate):
            reasons.append(f'Round {index}: held-out completion failure')
    return dict(eligible=not reasons,rounds=len(rounds),required_rounds=minimum_rounds,reasons=reasons)
