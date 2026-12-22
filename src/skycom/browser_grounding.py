"""Ground ordinary-controller tab targets in observations, not model guesses."""
import json
import re
import shlex


def correction(command, observations, assigned_tab=None):
    try:
        args = shlex.split(command)
    except ValueError:
        return None
    if args[:2] == ['skycom', 'tool']:
        args = args[2:]
    if not args or args[0] != 'realbrowse' or '--tab-id' not in args:
        return None
    index = args.index('--tab-id')
    if index+1 == len(args):
        return 'Missing tab ID. Discover targets with realbrowse tabs.'
    target = args[index+1]
    if '--account' in args or '--tab' in args:
        return 'Use the stable --tab-id alone; do not combine it with --account or --tab.'
    known = {str(assigned_tab)} if assigned_tab is not None else set()
    for observation in observations:
        if observation.get('exit_code') != 0:
            continue
        try:
            prior = shlex.split(observation['command'])
        except (ValueError, KeyError):
            continue
        if prior[:2] == ['skycom', 'tool']:
            prior = prior[2:]
        output = observation.get('output', '')
        if prior in (['realbrowse', 'tabs'], ['realbrowse', 'where'], ['realbrowse', 'windows']):
            known.update(re.findall(r'^tab-id ([0-9]+) \|', output, re.MULTILINE))
        elif prior == ['realbrowse', 'active']:
            try:
                value = json.loads(output)['tab_id']
                if str(value).isdigit():
                    known.add(str(value))
            except (ValueError, KeyError, TypeError):
                pass
    if target not in known:
        return 'Tab ID was not observed in this task. Run realbrowse tabs or realbrowse active, then use an exact returned ID. Do not invent IDs or use the literal placeholder ID.'
    return None
