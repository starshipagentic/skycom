"""Preserve PDF inputs and publish completed outputs with an atomic rename."""
import os
from pathlib import Path
import tempfile


def check_output(source, destination):
    source, destination = Path(source), Path(destination)
    if destination.is_symlink():
        raise ValueError('output must not be a symbolic link')
    if source.resolve() == destination.resolve() or (
            destination.exists() and os.path.samefile(source, destination)):
        raise ValueError('input and output must be different files')


def write_pdf(writer, source, destination):
    check_output(source, destination)
    destination = Path(destination)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', prefix='.skycom-pdf-', suffix='.tmp',
                                         dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
            writer.write(stream)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
