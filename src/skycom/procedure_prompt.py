"""Public procedural capability projection for the ordinary planner.

Only fixed-field aggregate execution history enters this projection. Private
bindings, credentials and raw receipt text never enter it. Being listed is a
capability, not proof of current admission.
"""

ARGUMENTS = {
    'chrome-outlook-calendar-v1': "--profile-label 'EXACT PROFILE'",
    'chrome-profile-select-v1': "--profile-label 'EXACT PROFILE'",
    'gmail-search-v1': "--profile-label 'EXACT PROFILE' --account 'EXACT EMAIL' --query 'QUERY' --results-path '/absolute/private/new-results.json'",
    'gmail-unsent-draft-v1': "--profile-label 'EXACT PROFILE' --account 'EXACT EMAIL' --subject 'UNIQUE SUBJECT' --body 'DRAFT TEXT'",
    'chrome-console-capture-v1': "--profile-label 'EXACT PROFILE' --tab-id OBSERVED_INTEGER --results-path '/absolute/private/new-console.txt'",
    'chrome-saved-password-check-v1': "--profile-label 'EXACT PROFILE' --site 'EXACT HOSTNAME'",
    'huggingface-login-handoff-v1': "--profile-label 'EXACT PROFILE' --account 'EXACT EMAIL' [--existing-only]",
    'huggingface-saved-login-check-v1': "--profile-label 'EXACT PROFILE' --account 'EXACT EMAIL'",
    'ente-auth-install-check-v1': '[--download] [--launch]',
}


def learning_summary(procedure, root=None):
    """Project aggregate evidence, never arbitrary receipt fields or error text."""
    import json
    from skycom.procedure_history import health
    from skycom.procedure_trace import STAGES
    try:
        state = health(procedure, root)
        safe = {}
        for name in ('current_source_attempts', 'current_source_passes',
                     'current_source_unfinished', 'historical_attempts', 'unreadable_receipts'):
            value = state[name]
            if type(value) is not int or value < 0:
                raise ValueError('Invalid aggregate')
            safe[name] = value
        if type(state['quarantined']) is not bool:
            raise ValueError('Invalid quarantine state')
        safe['quarantined'] = state['quarantined']
        for name in ('failure_stages', 'historical_failure_stages'):
            safe[name] = {stage: count for stage, count in state[name].items()
                          if stage in STAGES | {'unclassified'}
                          and type(count) is int and count > 0}
        return json.dumps(safe, sort_keys=True, separators=(',', ':'))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return 'unavailable; inspect procedure status before selecting'


def planner_instructions():
    from skycom.procedures import CATALOG, EXECUTABLE
    lines = [
        '\nRegistered procedures are available for matching authorized tasks.',
        'Prefer a matching procedure over reconstructing its UI sequence.',
        'The procedure catalog is not a whitelist of supported websites. Generic browser tools can inspect other sites.',
        'A site-specific procedure must match the requested site: never use a Hugging Face procedure for a different website.',
        'For an unfamiliar browser task, discover tabs and exact profile labels before acting. Never invent tab IDs or substitute a profile label for an account identity.',
        'If private credential input is unavailable, identify that exact missing channel; do not claim that profile selection or all website login is unsupported. Never request secrets in chat or ordinary command arguments.',
        'For a fill-only or no-submit password handoff in the isolated browser, first read the page, then run skycom private-fill --browser-tab OBSERVED_INTEGER --origin EXACT_OBSERVED_HTTPS_ORIGIN --prepare. This validates a unique password field without reading a password or submitting. Return its next_command exactly to the operator. It fills only and preserves other fields; do not replace it with skycom do or add Login/submit actions. If multiple password fields exist, supply --field-label with the observed exact label.',
        'For private website input, inspect the page and bind an observed tab first. The operator can then run skycom do --browser-tab OBSERVED_INTEGER --password-prompt "TASK" for an isolated Playwright tab, or skycom do --structured --chrome-tab OBSERVED_INTEGER --chrome-profile "EXACT PROFILE" --password-prompt "TASK" for Chrome. The hidden prompt happens only when the controller reaches a password field. Do not launch this interactive command from an unattended ordinary tool call; report the bound next command to the operator. Never invent tab/profile bindings or include a secret in TASK. The handoff TASK must retain the caller constraints, including preserving existing fields and not submitting when submission was not requested; do not reduce it to a vague Enter password instruction.',
        'Use skycom procedure show ID for its contract and skycom procedure status ID for health.',
        'Availability is not current qualification or proof that a task succeeded.',
        'Memory below is aggregate local evidence across bindings, not proof for this account, profile, or request. Current-source counts exclude older implementations; historical counts are for this catalog version.',
        'Do not select quarantined versions. A failure stage identifies where to investigate, not a proven repair. If memory is unavailable or receipts are unreadable, inspect status rather than assume reliability.',
        'Use only caller-authorized account/profile/site identities and observed tab IDs; never invent missing bindings.',
        'Keep passwords, MFA seeds and codes out of task text, commands and procedure parameters.',
        'Authentication requires an action-time private input channel; never put a password in a command to work around missing input.',
        'Commands below are templates: replace placeholders and omit square brackets around an optional flag.',
        'Prefer the full skycom procedure run ID command. The ordinary command adapter also accepts an exact registered ID as shorthand, but it is not a system shell binary.',
        'For example: RUN: skycom procedure run macos-fresh-authentication-v1 --durable',
    ]
    for ident in sorted(EXECUTABLE):
        item = CATALOG[ident]
        memory = learning_summary(item)
        import json
        try:
            quarantined = json.loads(memory).get('quarantined') is True
        except (ValueError, AttributeError):
            quarantined = False
        command = ('  This version is quarantined. Do not run it or reconstruct its steps. '
                   'If this is the requested procedure, respond in the controller protocol: '
                   'FAIL: Procedure ' + ident + ' needs repair before execution.'
                   if quarantined else
                   '  skycom procedure run ' + ident + (' ' + ARGUMENTS[ident] if ident in ARGUMENTS else '') + ' --durable')
        lines.extend([
            f"{ident}: {item['task']}",
            command,
            '  Limits: ' + '; '.join(item.get('scope_limits', [])),
            '  Memory: ' + memory,
        ])
    lines.extend([
        'For an explicitly ordered task made entirely of parameter-free registered procedures, skycom sequence ID1 ID2 executes a durable parent sequence. Use only the procedures and order required by the caller; it is not an arbitrary shell script. Resume its parent with skycom task resume ID after interruption.',
        'Check verified=true and every required check before claiming success; a command exit alone is insufficient.',
        'A verified procedure already completed its listed restoration/cleanup. Do not add another focus or cleanup action afterward or guess the original application. Inspect the task receipt if more evidence is needed.',
        'Inspect skycom task show ID and resume with skycom task resume ID; never rerun an interrupted durable task as a new attempt.',
        'A capability check that restores its temporary session is not a persistent working login.',
        'Catalog entries without an integrated executor are documentation only.',
    ])
    return '\n'.join(lines) + '\n'
