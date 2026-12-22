"""A named default, separate from model configuration and private bindings."""
import argparse
import os
from pathlib import Path
import re
import tempfile


def preference_path():
    return Path.home() / '.config/skycom/default-profile'


def validate(name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', name):
        raise ValueError('profile names require 1–64 letters, digits, hyphens or underscores')
    return name


def default_profile():
    try:
        return validate(preference_path().read_text().strip())
    except FileNotFoundError:
        return None


def default_model_status():
    """Expose identity, not private config or an unearned benchmark endorsement."""
    from skycom.cli import load_cfg, CFG_PATH
    name = default_profile()
    path = preference_path().parent / 'profiles' / (name + '.toml') if name else CFG_PATH
    try:
        if not path.is_file():
            return {'profile': name, 'model': None, 'status': 'missing configuration', 'selection': 'manual'}
        cfg = load_cfg(path)
        return {'profile': name, 'model': cfg.get('compute_model'),
                'provider': cfg.get('compute_provider'), 'status': 'configured; runtime not checked',
                'selection': 'manual; not selected by benchmark ranking'}
    except (OSError, ValueError):
        return {'profile': name, 'model': None, 'status': 'invalid configuration', 'selection': 'manual'}


def check_local_model(cfg):
    """Check exact served identity without loading models or changing runtimes."""
    from skycom.cli import http_json, model_route
    if model_route(cfg) != 'local':
        raise ValueError('Default selection requires a local model. Use an explicit cloud profile for a cloud task.')
    endpoint=cfg.get('compute_endpoint','').rstrip('/')
    model=cfg.get('compute_model')
    provider=cfg.get('compute_provider')
    if not endpoint or not model:
        raise ValueError('Profile has no local model or endpoint; default unchanged')
    if provider=='ollama':
        listing=http_json(endpoint+'/api/tags',2.0)
        rows=listing.get('models',[]) if isinstance(listing,dict) else []
        names={row.get('name') for row in rows if isinstance(row,dict)}
        available=model in names or (':' not in model and model+':latest' in names)
    elif provider=='openai-local':
        listing=http_json(endpoint+'/v1/models',2.0)
        rows=listing.get('data',[]) if isinstance(listing,dict) else []
        available=any(isinstance(row,dict) and (row.get('id')==model or model in (row.get('aliases') or [])) for row in rows)
    else:
        raise ValueError('Unsupported local provider; default unchanged')
    if listing is None:
        raise ValueError('Local runtime did not answer; default unchanged. Start its server or tunnel, then retry.')
    if not available:
        raise ValueError(f'Configured model {model!r} is not listed by its runtime; default unchanged')
    return model


def default_main(argv):
    parser = argparse.ArgumentParser(prog='skycom default', description='Choose a default; explicit --profile and SKYCOM_CONFIG override it.')
    parser.add_argument('name', nargs='?')
    args = parser.parse_args(argv)
    path = preference_path()
    if args.name == 'none':
        path.unlink(missing_ok=True)
    elif args.name:
        name = validate(args.name)
        if not (path.parent / 'profiles' / (name + '.toml')).is_file():
            raise ValueError(f'profile {name!r} does not exist; run skycom profiles')
        from skycom.cli import load_cfg
        model=check_local_model(load_cfg(path.parent/'profiles'/(name+'.toml')))
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, delete=False) as f:
            f.write(name + '\n')
        os.replace(f.name, path)
        print('Selected local model: '+model+' (runtime lists it; inference not tested).')
        print('Manual selection; not a benchmark ranking endorsement.')
    print('Default profile: ' + (default_profile() or 'none (shared config)'))
    return 0
