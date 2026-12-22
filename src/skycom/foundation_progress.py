"""Task-by-task current evidence inventory, deliberately separate from qualification scores."""
from pathlib import Path
from skycom.foundation_catalog import catalog
from skycom.terminal_report import everyday_results, gmail_results, install_results, console_results, login_results, login_campaigns


def snapshot(root=None):
    root=Path(root) if root else Path.home()/'.local/state/skycom'
    current=root/'foundation-current'
    areas=catalog()
    tasks={task['id']:task for area in areas for task in area['tasks']}
    for task in tasks.values():
        task.update(status='not_run',evidence=[],qualified=None,
                    gap='Current model-attributed standard and challenge trials, three repetitions each, remain unqualified.')

    def add(key,row,scope):
        task=tasks[key]
        task['evidence'].append({**row,'scope':scope})
        task['status']='partial_evidence'

    for row in everyday_results(current):
        key={'chrome-travis-warm':'profiles.travis','chrome-starship-warm':'profiles.starship',
             'appearance-api':'settings.light','appearance-ui':'settings.light'}[row['case']]
        add(key,{'id':row['id'],'model':row['model'],'seconds':row['seconds'],
                 'choose':None,'execute':row['outcome_matches'],'complete':row['status']=='passed'},
            'Warm profile selection; preservation must be independently recorded' if key.startswith('profiles.') else
            'Appearance API setter' if row['case']=='appearance-api' else 'Settings UI: observed state and controller completion separately recorded')
    for row in gmail_results(current):
        keys=['gmail.open','gmail.search']+(['gmail.draft'] if row['draft_included'] else [])
        for key in keys:
            add(key,{k:row.get(k) for k in ('id','model','seconds','choose','execute','complete')},
                'Shared caller-prepared sequence result; not separate per-task free-form planning credit')
    for row in install_results(current):
        for key in ('install.download','install.install','install.operate'):
            add(key,{k:row.get(k) for k in ('id','model','seconds','choose','execute','complete')},
                'Shared pinned installation procedure; operate proves launch/window/normal quit only')
    for row in console_results(current):
        add('devtools.console',{k:row.get(k) for k in ('id','model','seconds','choose','execute','complete')},
            'Setup only; no model inference' if not row['model_steps'] else 'Owned console fixture')
        if row['desktop_required']:
            tasks['devtools.console'].update(status='blocked',gap='A recorded foreground-task preflight stopped before execution. This does not prove the physical desktop was locked or that background automation is unavailable. Recheck task-specific controls; no current DevTools completion proof.')
    tasks['install.operate']['gap']='A defined operation inside the installed app beyond launching it, plus challenge trials, remains untested.'
    tasks['settings.light']['gap']='API change has passed; UI controller completion failed. Restore and visible verification remain part of acceptance.'
    tasks['profiles.cold']['gap']='Need a stopped-browser test with verified session restoration; existing personal tabs must be preserved.'
    tasks['profiles.missing-window']['gap']='Need a missing-profile-window test while preserving every other window and tab.'
    tasks['mac-auth.fresh']['gap']='No current fresh OS-authentication callback proof. Previously blocked protected-prompt automation requires owner participation, not an alternate automation route.'
    tasks['passwords.lookup']['gap']='Current exact site/account, vault access, nonempty secret proof and hide-afterward readback remain untested.'
    tasks['mfa.operate']['gap']='Need an unlocked desktop and a bound disposable Ente entry; current read/copy proof is missing.'
    tasks['mfa.enroll']['gap']='Owned enrollment and cleanup require a usable Ente session; protected authentication, if requested, requires owner participation. Current enrollment not run.'
    tasks['mfa.login']['gap']='Need current disposable enrollment, fresh MFA login, rejected/replayed-code checks, rotation and cleanup proof.'
    fixtures=login_results(root/'login-capability')
    for key in ('login.saved','login.existing'):
        tasks[key]['gap']='Supplied-password isolated fixtures do not prove saved autofill or retention of a personal browser session. Current exact-account proof remains required.'
    campaigns=login_campaigns(root/'login-capability')
    for area in areas:
        area['with_evidence']=sum(bool(task['evidence']) for task in area['tasks'])
        area['required_tasks']=len(area['tasks'])
        area['learning']='Login adapter has recorded automatic development experiments; no production promotion.' if area['id']=='login' and campaigns else 'No current automatic improvement trajectory attached to this area.'
    return {'areas':areas,'fixture_groups':len(fixtures),'campaigns':len(campaigns),
            'qualification_status':'not_assessed_by_this_inventory','required_tasks':len(tasks),
            'scope':'Current supporting evidence, not a new score or qualification. Shared workflow outcomes are explicitly labelled; missing evidence stays visible.'}
