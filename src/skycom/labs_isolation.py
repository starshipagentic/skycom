"""Identical, recorded state-path overlay for frozen lab source copies.

This does not rewrite HOME or move the desktop lock. It is deliberately separate
from approach changes and can be applied to both arms from the same checkpoint.
"""
import ast
import hashlib
import json
from pathlib import Path
import shutil


class Paths(ast.NodeTransformer):
    def __init__(self):self.changes=0
    def visit_BinOp(self,node):
        node=self.generic_visit(node)
        if not isinstance(node.op,ast.Div) or not isinstance(node.right,ast.Constant) or not isinstance(node.right.value,str):return node
        if ast.unparse(node.left)!='Path.home()':return node
        value=node.right.value
        for prefix,key in (('.local/state/skycom','SKYCOM_STATE_DIR'),('.config/skycom','SKYCOM_CONFIG_DIR')):
            if value==prefix or value.startswith(prefix+'/'):
                suffix=value[len(prefix):].lstrip('/')
                replacement=f"Path(__import__('os').environ.get({key!r}, str(Path.home() / {prefix!r})))"
                if suffix:replacement+=' / '+repr(suffix)
                self.changes+=1
                return ast.copy_location(ast.parse(replacement,mode='eval').body,node)
        return node


def prepare(source, destination):
    source=Path(source);destination=Path(destination)
    if destination.exists():raise ValueError('Runtime source must start empty')
    shutil.copytree(source,destination,ignore=shutil.ignore_patterns('.git','__pycache__','.venv','LABS'))
    changed=[]
    for path in (destination/'src/skycom').rglob('*.py'):
        # Hardware serialization is shared across all labs and production.
        if path.name=='desktop_lease.py':continue
        text=path.read_text();tree=ast.parse(text);transform=Paths();tree=transform.visit(tree)
        if transform.changes:
            output=ast.unparse(ast.fix_missing_locations(tree))+'\n'
            compile(output,str(path),'exec');path.write_text(output)
            changed.append({'path':str(path.relative_to(destination)),'changes':transform.changes,
                            'before':hashlib.sha256(text.encode()).hexdigest(),'after':hashlib.sha256(output.encode()).hexdigest()})
    # Fixture scripts also select profiles explicitly, so give both arms the
    # same transformation rather than silently reading the owner's config.
    for path in (destination/'bench').glob('*.py'):
        text=path.read_text();transform=Paths();tree=transform.visit(ast.parse(text))
        if transform.changes:
            output=ast.unparse(ast.fix_missing_locations(tree))+'\n';compile(output,str(path),'exec');path.write_text(output)
            changed.append({'path':str(path.relative_to(destination)),'changes':transform.changes,
                            'before':hashlib.sha256(text.encode()).hexdigest(),'after':hashlib.sha256(output.encode()).hexdigest()})
    receipt={'scope':'Neutral state/config path overlay; desktop lock remains global','files':changed}
    (destination/'isolation-overlay.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt
