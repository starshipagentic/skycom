"""Private password filling, bound to an exact browser tab and HTTPS origin.

The secret stays in process memory and the native Apple Event. It is never
placed in subprocess arguments, model messages, or return values. This fills
only; it does not submit a login or establish authenticated completion.
"""
import json
import re
from urllib.parse import urlsplit


def fill_script(origin, ref, secret):
    url = urlsplit(origin)
    if url.scheme != 'https' or not url.netloc or url.username or url.password or url.path or url.query or url.fragment:
        raise ValueError('Private input requires an exact HTTPS origin')
    if not re.fullmatch(r'r[0-9]+', ref):
        raise ValueError('Use an observed field reference')
    if not isinstance(secret, str) or not secret or len(secret) > 8192:
        raise ValueError('Private input is empty or exceeds the size limit')
    # Exception text from page code is deliberately never returned: it could
    # contain the value that was just supplied to an event handler.
    template = '''(() => {
      try {
        if (location.origin !== ORIGIN) return 'origin_mismatch';
        const matches = document.querySelectorAll(SELECTOR);
        if (matches.length !== 1) return 'field_missing_or_ambiguous';
        const el = matches[0];
        if (!(el instanceof HTMLInputElement) || el.type !== 'password' || el.disabled || el.readOnly || !el.getClientRects().length || getComputedStyle(el).visibility === 'hidden') return 'field_not_writable_password';
        const others = Array.from(document.querySelectorAll('input,textarea,select')).filter(x => x !== el).map(x => [x,x.value,x.checked]);
        const value = SECRET;
        const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;
        setter.call(el,value);
        el.dispatchEvent(new Event('input',{bubbles:true}));
        el.dispatchEvent(new Event('change',{bubbles:true}));
        if (location.origin !== ORIGIN) return 'origin_changed';
        if (others.some(([x,v,c]) => !x.isConnected || x.value !== v || x.checked !== c)) return 'other_fields_changed';
        return el.isConnected && el.value === value ? 'filled' : 'fill_not_retained';
      } catch (_) { return 'private_fill_failed'; }
    })()'''
    values = {'ORIGIN':origin,'SELECTOR':'[data-rbref="'+ref+'"]','SECRET':secret}
    return re.sub(r'\b(ORIGIN|SELECTOR|SECRET)\b',lambda match:json.dumps(values[match[0]]),template)


def fill(profile, tab_id, origin, ref, secret):
    from skycom import native_chrome as chrome
    from skycom.native_app import ui_pid
    from skycom.native_chrome_profile import selected
    from skycom.lanes.realbrowse import active_tab
    script = fill_script(origin, ref, secret)
    target = active_tab()
    if target['profile'] != profile or str(target['tab_id']) != str(tab_id):
        raise ValueError('Private input target is not the active requested profile and tab')
    pid = ui_pid('Google Chrome')
    if selected(pid) != profile:
        raise ValueError('Chrome profile changed before private input')
    try:
        result = chrome.execute(pid,target['window_id'],tab_id,script)
    except Exception:
        raise RuntimeError('Private input transport failed; no page error details exported') from None
    allowed = {'filled','origin_mismatch','field_missing_or_ambiguous','field_not_writable_password','origin_changed','other_fields_changed','fill_not_retained','private_fill_failed'}
    status = result if result in allowed else 'unexpected_private_fill_result'
    return {'filled':status == 'filled', 'status':status, 'submitted':False}


def read_private_input(fd=None):
    import os
    import stat
    import sys
    if fd is None:
        if not sys.stdin.isatty():
            raise ValueError('Private input needs an interactive terminal or --input-fd readable pipe')
        import getpass
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('error', getpass.GetPassWarning)
            return getpass.getpass('Website password (hidden; never sent to the model): ')
    import fcntl
    if fd <= 2 or not stat.S_ISFIFO(os.fstat(fd).st_mode) or fcntl.fcntl(fd,fcntl.F_GETFL)&os.O_ACCMODE != os.O_RDONLY:
        raise ValueError('Private input descriptor must be a readable pipe above fd 2')
    data = bytearray()
    while len(data) <= 8192:
        chunk = os.read(fd, min(4096,8193-len(data)))
        if not chunk:
            break
        data.extend(chunk)
    if len(data) > 8192:
        raise ValueError('Private input exceeds the size limit')
    try:
        return bytes(data).decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError('Private input is not valid UTF-8') from None


def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog='skycom private-fill', description=__doc__)
    p.add_argument('--profile-label')
    p.add_argument('--tab-id', type=int)
    p.add_argument('--browser-tab', type=int, help='Exact isolated Playwright tab; does not submit')
    p.add_argument('--field-label', help='Exact password label when the isolated page has multiple password fields')
    p.add_argument('--prepare', action='store_true', help='Validate isolated target and print the fill-only command without requesting a password')
    p.add_argument('--origin', required=True)
    p.add_argument('--ref')
    p.add_argument('--input-fd', type=int, help='read exact UTF-8 bytes from an inherited pipe until EOF; otherwise prompt without echo')
    args = p.parse_args(argv)
    if args.browser_tab is not None:
        if args.browser_tab<1 or args.profile_label or args.tab_id is not None or args.ref:
            p.error('--browser-tab must be positive and cannot combine with Chrome binding flags')
        if args.prepare and args.input_fd is not None:p.error('--prepare does not consume private input')
        return browser_main(args)
    if args.field_label or args.prepare:p.error('--field-label and --prepare require --browser-tab')
    if not args.profile_label or args.tab_id is None or not args.ref:p.error('Chrome input requires --profile-label --tab-id --ref')
    # Validate public arguments before requesting any credential.
    fill_script(args.origin,args.ref,'validation-only')
    secret = read_private_input(args.input_fd)
    try:
        result = fill(args.profile_label,args.tab_id,args.origin,args.ref,secret)
    finally:
        secret = None
    print(json.dumps(result))
    return 0 if result['filled'] else 2


def prepare_browser(tab_id, origin, field_label=None):
    """Read and validate a target, returning a code-built fill-only handoff."""
    import shlex
    from skycom.browser import request
    fill_script(origin,'r0','validation-only')
    status=request(['status'])
    if not status.get('ok'):raise ValueError('Isolated browser session unavailable')
    session=status['result']['session_id']
    observed=request(['structured',session,str(tab_id),origin,'observe','null'])
    if not observed.get('ok'):raise ValueError('Assigned browser tab or origin unavailable')
    observation=observed['result']
    targets=[a for a in observation['actions'] if a.get('type')=='password'
             and (field_label is None or a.get('label')==field_label)]
    if len(targets)!=1:raise ValueError('Need one observed password field; use --field-label with its exact label')
    proposal={'op':'private_fill','ref':targets[0]['ref'],'observation_id':observation['id']}
    prepared=request(['structured',session,str(tab_id),origin,'prepare',json.dumps(dict(proposal,op='click'))])
    if not prepared.get('ok'):raise ValueError('Password target is not currently writable')
    command=['skycom','private-fill','--browser-tab',str(tab_id),'--origin',origin]
    if field_label is not None:command+=['--field-label',field_label]
    return {'session':session,'proposal':proposal,'handoff':{'ready':True,'next_command':shlex.join(command),'scope':'Fill only; no submit action; other form fields checked unchanged. Target is revalidated when run.'}}


def browser_main(args):
    """Resolve a fresh unique password field; binding checks precede input."""
    from skycom.browser import request_private, socket_path
    prepared=prepare_browser(args.browser_tab,args.origin,args.field_label)
    if args.prepare:
        print(json.dumps(prepared['handoff']))
        return 0
    secret=read_private_input(args.input_fd)
    try:
        result=request_private(['private_fill',prepared['session'],str(args.browser_tab),args.origin,json.dumps(prepared['proposal'])],secret,socket_path())
    finally:secret=None
    if not result.get('ok'):raise ValueError('Private input failed; refresh the target before retrying')
    print(json.dumps(result['result']))
    return 0 if result['result'].get('filled') is True else 2
