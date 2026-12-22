"""Ground Chrome procedure parameters in observed labels; never fuzzy-switch."""
def correction(argv):
    from skycom.procedure_prompt import ARGUMENTS
    if not argv or argv[:3]!=['skycom','procedure','run'] or len(argv)<4:return None
    if '--profile-label' not in ARGUMENTS.get(argv[3],'') or '--profile-label' not in argv:return None
    index=argv.index('--profile-label')
    if index+1>=len(argv):return 'Missing --profile-label value'
    from skycom.native_app import ui_pid
    from skycom.native_chrome_profile import labels
    observed=labels(ui_pid('Google Chrome'))
    if argv[index+1] in observed:return None
    import json
    return ('No procedure executed: profile-label must match an observed Profiles menu label. '
            'Choose the unique label matching the user request from these observed choices; '
            'if ambiguous, ask the user. Do not retry the same invented label: '+json.dumps(observed))
