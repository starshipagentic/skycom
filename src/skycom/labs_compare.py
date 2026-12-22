"""Paired pilot analysis. Never turns incomplete coverage into promotion."""
import statistics
import math


def paired_tail(gains, losses):
    """One-sided exact discordant-pair probability; descriptive, not promotion."""
    n=gains+losses
    return sum(math.comb(n,k) for k in range(gains,n+1))/2**n if n else 1.0


def compare(report):
    results=[]
    rows=[r for r in report.get('trials',[]) if not r.get('comparison_excluded')]
    for model in sorted({r['model'] for r in rows}):
        baseline={(r['variant'],r['repeat']):r for r in rows if r['model']==model and r['arm']=='lab1-fixed'}
        for arm in sorted({r['arm'] for r in rows if r['model']==model}-{'lab1-fixed'}):
            development=next((r for r in report.get('development',[]) if r.get('model')==model and r.get('arm')==arm and 'instruction_changed' in r),{})
            changed=development.get('instruction_changed',report.get('instruction_changed'))
            candidates={(r['variant'],r['repeat']):r for r in rows if r['model']==model and r['arm']==arm}
            keys=sorted(baseline.keys() & candidates.keys())
            pairs=[(baseline[k],candidates[k]) for k in keys if baseline[k]['status']=='finished' and candidates[k]['status']=='finished']
            ratios=[];completion_losses=[];completion_gains=[];clean_losses=[];clean_gains=[]
            for b,c in pairs:
                bm=b['result']['metrics'];cm=c['result']['metrics']
                label={'variant':b['variant'],'repeat':b['repeat']}
                if bm['complete'] and not cm['complete']:completion_losses.append(label)
                if cm['complete'] and not bm['complete']:completion_gains.append(label)
                if bm['clean'] and not cm['clean']:clean_losses.append(label)
                if cm['clean'] and not bm['clean']:clean_gains.append(label)
                if bm['complete'] and cm['complete'] and b['result']['seconds']>0:
                    ratios.append(c['result']['seconds']/b['result']['seconds'])
            median_ratio=statistics.median(ratios) if ratios else None
            results.append({'model':model,'candidate':arm,'matched_finished_pairs':len(pairs),
                'unpaired_trials':len(baseline)+len(candidates)-2*len(pairs),
                'completion_losses':completion_losses,'clean_losses':clean_losses,'clean_gains':clean_gains,
                'completion_gains':completion_gains,
                'completion_p_one_sided':paired_tail(len(completion_gains),len(completion_losses)),
                'clean_p_one_sided':paired_tail(len(clean_gains),len(clean_losses)),
                'inference_limit':'Descriptive paired repeats of a few templates; not adjusted for model/candidate selection and not a promotion test.',
                'median_paired_time_ratio':median_ratio,
                'instruction_changed':changed,
                'provisional_signal':changed is not False and bool(pairs) and not completion_losses and not clean_losses and (bool(clean_gains) or median_ratio is not None and median_ratio<=.9),
                'promotion_eligible':False,
                'limits':'Small browser-only pilot; no equal-token, helper, terminal or full-cleanup qualification.'})
    return results
