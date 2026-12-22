"""One explicit local controller alternate; task authority never comes from profiles."""
import ipaddress
from urllib.parse import urlsplit

MODEL_KEYS=('compute_provider','compute_model','compute_endpoint','model_timeout','context_tokens','response_tokens','enable_thinking')


def candidate(config):
    from skycom.cli import model_route
    if model_route(config) != 'local':
        raise ValueError('controller fallback must use a local model route')
    url=urlsplit(config.get('compute_endpoint',''))
    try:loopback=ipaddress.ip_address(url.hostname or '').is_loopback
    except ValueError:loopback=url.hostname=='localhost'
    if url.scheme not in ('http','https') or not loopback or url.username or url.password:
        raise ValueError('controller fallback requires a loopback model endpoint or SSH tunnel')
    selected = {k:config[k] for k in MODEL_KEYS if k in config}
    # A new role/model owns its inference limits. Omitted optional settings use
    # the same defaults as _chat_once, rather than leaking from the old route.
    selected.setdefault('model_timeout', 90)
    selected.setdefault('context_tokens', 8192)
    selected.setdefault('response_tokens', 512)
    # None explicitly clears a previous role's override at dictionary merge sites.
    # The request builder omits chat_template_kwargs for None (runtime default).
    thinking = selected.setdefault('enable_thinking', None)
    if thinking is not None and type(thinking) is not bool and thinking not in ('on', 'off'):
        raise ValueError('enable_thinking must be on, off, a boolean or unset')
    return selected


def restored_config(journal,config):
    result=dict(config)
    for event in journal.events:
        if event['kind']=='model_handoff':
            result.update(candidate(dict(event['model_config'],judge='local',use_local='on')),
                          judge='local',use_local='on')
    return result


def handoff(journal,config,reason):
    alternate=config.get('controller_fallback')
    if not alternate or any(e['kind']=='model_handoff_attempt' for e in journal.events):
        return None
    selected=candidate(alternate)
    journal.append('model_handoff_attempt',role='controller',reason=reason,model=selected['compute_model'])
    # The next real model call tests availability and the same parser tests the
    # response contract. Failure stops; no further model or cloud is selected.
    journal.append('model_handoff',role='controller',reason=reason,model_config=selected,
                   previous_model=config.get('compute_model'),origin='skycom/runtime')
    print('SKYCOM controller handoff: '+str(config.get('compute_model'))+' -> '+selected['compute_model']+'; '+reason,flush=True)
    return dict(config,**selected,judge='local',use_local='on')
