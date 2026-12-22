"""Freeze Python package bytes for benchmark workers and provenance."""
import hashlib
from pathlib import Path


def capture(package, output):
    package=Path(package);output=Path(output)
    if output.exists():raise ValueError('source snapshot already exists')
    files={p.relative_to(package).as_posix():p.read_bytes() for p in package.rglob('*.py')}
    if '__init__.py' not in files:raise ValueError('not a Python package')
    for name,data in files.items():
        target=output/name;target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        target.write_bytes(data);target.chmod(0o600)
    return {name:hashlib.sha256(data).hexdigest() for name,data in files.items()}


def verify(output, expected):
    output=Path(output)
    for name,digest in expected.items():
        target=output/name
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
            raise ValueError('benchmark source snapshot changed or missing: '+name)
    actual={p.relative_to(output).as_posix() for p in output.rglob('*.py')}
    if actual!=set(expected):raise ValueError('benchmark source snapshot file set changed')
