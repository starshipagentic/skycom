"""Model-visible tool reference derived from packaged CLI help, not a second list."""
import ast
import hashlib
import json
from pathlib import Path
import re
from skycom.tools import REQUIREMENTS, missing


def source(name):
    return ast.parse((Path(__file__).with_name('lanes')/(name+'.py')).read_text())


def dispatched_verbs(tree):
    """Recognize the dispatch idioms currently used by packaged lanes."""
    verbs=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Compare):
            x=node.left
            target=(isinstance(x,ast.Attribute) and x.attr in ('cmd','goal')) or (isinstance(x,ast.Name) and x.id=='cmd') or (isinstance(x,ast.Subscript) and isinstance(x.value,ast.Name) and x.value.id=='a' and isinstance(x.slice,ast.Constant) and x.slice.value==0)
            if target:
                for rhs in node.comparators:
                    try:value=ast.literal_eval(rhs)
                    except (ValueError,TypeError):continue
                    for verb in value if isinstance(value,(tuple,list)) else [value]:
                        if isinstance(verb,str) and re.fullmatch('[a-z][a-z-]*',verb):verbs.add(verb)
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='add_argument' and node.args and isinstance(node.args[0],ast.Constant) and node.args[0].value=='cmd':
            for kw in node.keywords:
                if kw.arg=='choices':
                    try:verbs.update(ast.literal_eval(kw.value))
                    except (ValueError,TypeError):pass
    return verbs


def option_reference(tree,help_text):
    lines=[]
    for node in ast.walk(tree):
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='add_argument':
            names=[arg.value for arg in node.args if isinstance(arg,ast.Constant) and isinstance(arg.value,str) and arg.value.startswith('--')]
            missing_names=[name for name in names if name not in help_text and name!='--help']
            if not missing_names:continue
            details=[]
            for kw in node.keywords:
                if kw.arg in ('help','choices','action'):
                    try:details.append(str(ast.literal_eval(kw.value)))
                    except (ValueError,TypeError):pass
            lines.append('  '+', '.join(missing_names)+(' — '+'; '.join(details) if details else ''))
    return '\n'.join(lines)


def help_for(name):
    tree=source(name);text=ast.get_docstring(tree)
    if not text:raise ValueError(f'{name} has no model-visible help')
    options=option_reference(tree,text)
    return text+('\nAdditional parser options (derived from implementation):\n'+options if options else '')


def reference():
    return '\n\n'.join(['\nAUTHORITATIVE PACKAGED TOOL REFERENCE (availability is not permission or runtime proof):']+[help_for(name) for name in REQUIREMENTS])


def audit(prompt=None):
    from skycom.lanes.ax import COUNTS
    text=reference() if prompt is None else prompt
    required=[name for name in REQUIREMENTS]+['ax '+verb for verb in (*COUNTS,'run')]
    omitted=[command for command in required if not re.search(r'\b'+r'\s+'.join(map(re.escape,command.split()))+r'\b',text)]
    commands={}
    for name in REQUIREMENTS:
        verbs=dispatched_verbs(source(name));commands[name]=sorted(verbs)
        own_help=help_for(name)
        if own_help not in text:omitted.append(name+' help block incomplete in model prompt')
        omitted.extend(name+' '+verb for verb in verbs if not re.search(r'\b'+re.escape(verb)+r'\b',own_help))
    return {'dispatched_verbs_checked':commands,'passed':not omitted,'missing':omitted,'tools':len(REQUIREMENTS),'ax_verbs':len(COUNTS)+1,
            'scope':'ordinary generative controller, all model profiles; scoped controllers deliberately use their own action contracts',
            'reference_sha256':hashlib.sha256(reference().encode()).hexdigest(),
            'dependencies':{name:missing(name) for name in REQUIREMENTS},
            'runtime_permissions_checked':False}


def main(argv=None):
    import argparse
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--reference',action='store_true');args=p.parse_args(argv)
    print(reference() if args.reference else json.dumps(audit(),indent=2))
    return 0 if audit()['passed'] else 1
