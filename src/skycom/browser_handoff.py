"""Replace model-written private-input commands with validated fill-only handoffs."""
import json
import shlex
from urllib.parse import urlsplit


def requested(text):
    return '--password-prompt' in text or 'skycom private-fill' in text


def prepare(observations):
    from skycom.private_fill import prepare_browser
    for observation in reversed(observations):
        try:argv=shlex.split(observation['command'])
        except (KeyError,ValueError):continue
        if argv[:3]!=['skycom','browser','read'] or observation.get('exit_code')!=0:continue
        try:
            response=json.loads(observation['output'])
            if response.get('ok') is not True:continue
            readback=response['result'];tab=readback['tab_id'];url=urlsplit(readback['url'])
            if type(tab) is not int or tab<1 or url.scheme!='https' or not url.netloc:
                raise ValueError('Need a current HTTPS browser tab before preparing private input')
            return prepare_browser(tab,f'{url.scheme}://{url.netloc}')['handoff']
        except (KeyError,json.JSONDecodeError):continue
    raise ValueError('Read the isolated HTTPS login tab before preparing private input')
