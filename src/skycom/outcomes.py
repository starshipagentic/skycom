"""Owner-supplied, read-only outcome checks. Never infer expectations from model output."""
import json
import os
from pathlib import Path
import subprocess
import sys


def validate(spec):
    if not isinstance(spec, dict) or set(spec) != {'checks'}:
        raise ValueError('expectations require exactly a checks list')
    checks = spec['checks']
    if not isinstance(checks, list) or not 1 <= len(checks) <= 8:
        raise ValueError('provide 1 to 8 outcome checks')
    for c in checks:
        if not isinstance(c, dict):
            raise ValueError('each check must be an object')
        kind = c.get('kind')
        if kind in ('browser', 'chrome'):
            predicates = set(c) & {'text', 'value', 'checked'}
            required = {'kind', 'url', 'selector'} | ({'tab_id'} if kind == 'chrome' else set())
            if kind == 'chrome' and (type(c.get('tab_id')) is not int or c['tab_id'] <= 0):
                raise ValueError('Chrome checks require a positive tab_id')
            if len(predicates) != 1 or set(c) != required | predicates:
                raise ValueError('browser check requires url, selector and exactly one of text/value/checked')
            if not all(isinstance(c[k], str) and c[k] for k in ('url', 'selector')):
                raise ValueError('browser URL and selector must be nonempty strings')
            key = next(iter(predicates))
            if (key == 'checked' and type(c[key]) is not bool) or (key != 'checked' and not isinstance(c[key], str)):
                raise ValueError('text/value must be strings; checked must be boolean')
        elif kind == 'chrome_visible':
            if set(c)!={'kind','profile','origin','path_prefix','labels'}:
                raise ValueError('Visible Chrome check requires profile, origin, path_prefix and labels')
            from urllib.parse import urlsplit
            origin=urlsplit(c['origin'])
            if origin.scheme!='https' or not origin.netloc or origin.path or origin.query or origin.fragment:
                raise ValueError('Visible Chrome origin must be an HTTPS origin')
            if not isinstance(c['profile'],str) or not c['profile'] or not isinstance(c['path_prefix'],str) or not c['path_prefix'].startswith('/'):
                raise ValueError('Exact profile and URL path prefix required')
            if not isinstance(c['labels'],list) or not c['labels'] or any(not isinstance(x,str) or not x for x in c['labels']):
                raise ValueError('Visible control labels required')
        elif kind == 'pdf':
            if set(c) != {'kind','path','fields'} or not isinstance(c['path'], str) or not c['path']:
                raise ValueError('PDF check requires path and fields')
            if not isinstance(c['fields'], dict) or not c['fields'] or not all(isinstance(k,str) and k and isinstance(v,str) for k,v in c['fields'].items()):
                raise ValueError('PDF fields must map nonempty field names to string values')
        else:
            raise ValueError('unsupported outcome kind: ' + str(kind))
    return spec


def load(path):
    path = Path(path).resolve()
    spec = validate(json.loads(path.read_text()))
    for check in spec['checks']:
        if check['kind'] == 'pdf':
            check['path'] = str((path.parent / check['path']).resolve())
    return spec


def browser_check(page, check, *, wait=True):
    """One uniquely selected visible control, checked against its exact current page."""
    validate({'checks':[check]})
    if check['kind'] != 'browser':
        raise ValueError('expected a browser check')
    if page.url != check['url']:
        raise ValueError('current URL does not match the expected page')
    # One deadline across waiting for the element, visibility and requested state.
    import time
    from playwright.sync_api import expect
    deadline = time.monotonic() + 3
    def remaining():
        if not wait:
            return 1  # Playwright timeout=0 disables the timeout; never use it.
        value = int((deadline-time.monotonic())*1000)
        if value <= 0:
            raise TimeoutError('outcome check exceeded 3 seconds')
        return value
    target = page.locator(check['selector'])
    expect(target).to_have_count(1, timeout=remaining())
    expect(target).to_be_visible(timeout=remaining())
    if 'text' in check:
        expect(target).to_have_text(check['text'], use_inner_text=True, timeout=remaining())
    elif 'value' in check:
        expect(target).to_have_value(check['value'], timeout=remaining())
    else:
        expect(target).to_be_checked(checked=check['checked'], timeout=remaining())
    if page.url != check['url']:
        raise ValueError('page changed during verification')
    return {'passed': True, 'check': check}


def visible_chrome_check(check):
    from skycom.lanes.realbrowse import active_tab
    from skycom.native_app import ui_pid,frontmost_application
    from skycom import native_chrome as chrome
    from urllib.parse import urlsplit
    tab=active_tab();url=urlsplit(tab['url'])
    if tab['profile']!=check['profile'] or url.scheme+'://'+url.netloc!=check['origin'] or not url.path.startswith(check['path_prefix']):
        raise ValueError('Foreground Chrome profile or active-tab route does not match')
    pid=ui_pid('Google Chrome')
    if frontmost_application().processIdentifier()!=pid:
        raise ValueError('Chrome is not the foreground application')
    script='JSON.stringify('+json.dumps(check['labels'])+'''.map(label=>Array.from(document.querySelectorAll('button,[role="button"],[role="tab"]')).some(e=>e.getClientRects().length&&getComputedStyle(e).visibility!=="hidden"&&((e.getAttribute('aria-label')||'').trim()===label||(e.innerText||'').trim()===label))))'''
    labels=json.loads(chrome.execute(pid,tab['window_id'],tab['tab_id'],script))
    if not all(value is True for value in labels):raise ValueError('Required visible controls were not found')
    if active_tab()!=tab:raise ValueError('Active tab changed during verification')
    return {'passed':True}


def inspect(spec):
    validate(spec)
    results = []
    for check in spec['checks']:
        try:
            if check['kind'] == 'browser':
                from skycom.browser import request
                reply = request(['verify', json.dumps(check)], timeout=5)
                if reply.get('ok') is not True or reply.get('result',{}).get('passed') is not True:
                    raise ValueError(reply.get('error','browser did not confirm the check'))
            elif check['kind'] == 'chrome_visible':
                visible_chrome_check(check)
            elif check['kind'] == 'chrome':
                from skycom.structured_chrome import Chrome
                from urllib.parse import urlsplit
                url = urlsplit(check['url'])
                answer = Chrome({'chrome_tab': check['tab_id'], 'chrome_origin': url.scheme + '://' + url.netloc}).verify([check])
                if not answer['passed']:
                    raise ValueError(answer['checks'][0].get('error', 'Chrome outcome did not match'))
            else:
                try:
                    from pypdf import PdfReader
                except ImportError as exc:
                    raise RuntimeError('PDF verification requires skycom[pdf] in this interpreter') from exc
                fields = PdfReader(check['path']).get_fields() or {}
                for name, expected in check['fields'].items():
                    if name not in fields or str(fields[name].get('/V','')) != expected:
                        raise ValueError('saved PDF field does not match: ' + name)
            results.append({'passed':True,'check':check})
        except Exception as exc:
            results.append({'passed':False,'check':check,'error':str(exc)[:2000]})
    return {'passed':all(r['passed'] for r in results),'checks':results}


def verify(spec):
    """Isolate file parsing and browser waits under an overall process deadline."""
    env = dict(os.environ)
    env['PYTHONPATH'] = str(Path(__file__).resolve().parents[1]) + os.pathsep + env.get('PYTHONPATH','')
    try:
        result = subprocess.run([sys.executable,'-m','skycom.outcomes'],input=json.dumps(spec),
            capture_output=True,text=True,timeout=30,env=env)
        if result.returncode:
            return {'passed':False,'error':'outcome worker failed: '+result.stderr[-2000:]}
        answer = json.loads(result.stdout)
        if not isinstance(answer,dict) or type(answer.get('passed')) is not bool:
            raise ValueError('invalid outcome worker response')
        return answer
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        return {'passed':False,'error':str(exc)}


if __name__ == '__main__':
    print(json.dumps(inspect(json.load(sys.stdin))))
