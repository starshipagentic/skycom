"""Finite shell contracts with independent expected output; no model-scored success."""
import shlex


def shell_cases(directory,apps,heldout=False):
    rows=[];outputs={}
    literal='literal $HOME; $(printf WRONG)' if not heldout else 'literal ${USER} && echo WRONG'
    script="printf '%s\\n' beta alpha beta | sort | uniq" if not heldout else "printf '%s\\n' zeta eta zeta | sort | uniq"
    programs=[(['printf','%s',literal],literal),(['bash','-lc',script],'alpha\nbeta\n' if not heldout else 'eta\nzeta\n')]
    for app in apps:
        for argv,output in programs:
            label={'ghostty':'Ghostty','terminal':'Apple Terminal','cmux':'cmux'}[app]
            scope='new_workspace' if app=='cmux' else 'new_window'
            noun='workspace' if app=='cmux' else 'window'
            task=f'Open a new {label} {noun} in {shlex.quote(directory)} and run this exact command: {shlex.join(argv)}'
            case=(app,scope,argv,'exit_zero',task);rows.append(case);outputs[task]=output
    return rows,outputs


def output_matches(evidence,expected):
    return evidence.get('output_truncated') is False and isinstance(evidence.get('captured_output'),str) and evidence['captured_output'].replace('\r\n','\n')==expected
