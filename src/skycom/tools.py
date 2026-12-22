"""Packaged tool dispatcher. Usage: skycom tool TOOL [arguments]."""
import ast
import importlib.util
from pathlib import Path
import runpy
import sys

REQUIREMENTS = {
    'ax': (),
    'websecret': (),
    'axmouse': ('Quartz',),
    'axlocate': ('Quartz', 'Vision'),
    'dlaya': ('ApplicationServices',),
    'realbrowse': (),
    'pdffill': ('pypdf',),
    'pdfclean': ('pypdf',),
    'pdfstamp': ('pypdf', 'reportlab', 'pdfplumber'),
}

EXTRAS = {'axmouse': 'native', 'axlocate': 'native', 'dlaya': 'native'}


def install_hint(name):
    return 'skycom[' + EXTRAS.get(name, 'pdf') + ']'


def missing(name):
    return [package for package in REQUIREMENTS[name] if importlib.util.find_spec(package) is None]


def available(name):
    return name in REQUIREMENTS and not missing(name)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ('-h', '--help'):
        print(__doc__)
        for name in REQUIREMENTS:
            needs = missing(name)
            print(f"  {name}: " + ('dependencies installed; runtime unchecked' if not needs else 'install ' + install_hint(name)))
        return 0
    name, *rest = args
    if name not in REQUIREMENTS:
        print(f"Unknown packaged tool: {name}", file=sys.stderr)
        return 2
    if rest in ([], ['--help'], ['-h']):
        from skycom.tool_catalog import help_for
        print(help_for(name))
        return 0
    needs = missing(name)
    if needs:
        print(f"{name} requires {', '.join(needs)}. Install with: python -m pip install '{install_hint(name)}'", file=sys.stderr)
        return 2
    previous = sys.argv
    try:
        sys.argv = [name] + rest
        from contextlib import nullcontext
        from skycom.desktop_lease import acquire
        with (nullcontext() if name in ('pdffill','pdfclean','pdfstamp') else acquire()):
            runpy.run_module('skycom.lanes.' + name, run_name='__main__')
    except (ValueError, OSError, IndexError, RuntimeError) as exc:
        print(f"{name}: {exc}", file=sys.stderr)
        return 1
    finally:
        sys.argv = previous
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
