"""Real Ente UI code readback and independent TOTP validation for disposable accounts."""
import base64
import hashlib
import hmac
import json
import re
import struct
import time
from pathlib import Path


def totp(seed,when=None):
    counter=int(time.time() if when is None else when)//30
    digest=hmac.new(base64.b32decode(seed),struct.pack('>Q',counter),hashlib.sha1).digest()
    offset=digest[-1]&15
    return str((struct.unpack('>I',digest[offset:offset+4])[0]&0x7fffffff)%1000000).zfill(6)


def bound_code(pid,issuer,account):
    import ApplicationServices as AS
    from skycom.lanes.dlaya import attr
    q=list(attr(AS.AXUIElementCreateApplication(pid),'AXWindows') or []);found=[]
    while q:
        element=q.pop(0)
        label=str(attr(element,'AXDescription') or attr(element,'AXTitle') or '')
        if issuer in label and account in label:
            matches=re.findall(r'(?<!\d)(\d{3})\s?(\d{3})(?!\d)',label)
            if len(matches)==1:found.append((element,''.join(matches[0])))
        q.extend(attr(element,'AXChildren') or [])
    if len(found)!=1:raise RuntimeError('No unique visible disposable authenticator code')
    return found[0]


def ente(options,record,decider):
    from AppKit import NSWorkspace,NSPasteboard,NSPasteboardTypeString,NSPasteboardItem
    from skycom.native_app import ui_pid,activate_pid
    from skycom.bench_private_native import click_geometry
    from skycom.bench_errors import WrongSelection
    cfgpath=Path(options.get('_auth_fixture_path',Path.home()/'.config/skycom/authenticator-fixture.json'))
    if cfgpath.stat().st_mode&0o077:raise RuntimeError('Synthetic authenticator binding must be private')
    cfg=json.loads(cfgpath.read_text())
    original=NSWorkspace.sharedWorkspace().frontmostApplication().processIdentifier()
    pid=ui_pid('Ente Auth');activate_pid(pid)
    clipboard=NSPasteboard.generalPasteboard();old=[[(str(t),item.dataForType_(t)) for t in item.types()] for item in clipboard.pasteboardItems() or []]
    try:
        element,code=bound_code(pid,cfg['issuer'],cfg['account'])
        choice=decider.select([{'node':'test-account','kind':'click','role':'authenticator entry',
                              'label':cfg['issuer']+' / '+cfg['account']}],
                             'Copy the rotating code for the disposable test account',direct='CLICK:test-account')
        if choice!='CLICK:test-account':raise WrongSelection('Model did not select the disposable account')
        element,code=bound_code(pid,cfg['issuer'],cfg['account'])
        read_at=time.time()
        record['code_read_verified']=code in (totp(cfg['seed'],read_at),totp(cfg['seed'],read_at-30))
        clipboard.clearContents()
        click_geometry(pid,element)
        end=time.monotonic()+3
        while time.monotonic()<end:
            copied=clipboard.stringForType_(NSPasteboardTypeString)
            if copied and re.fullmatch(r'\d{6}',re.sub(r'\s','',copied)):
                copied=re.sub(r'\s','',copied)
                if copied in (totp(cfg['seed']),totp(cfg['seed'],time.time()-30)):break
            time.sleep(.05)
        now=time.time()
        record['code_copy_verified']=bool(copied and copied in (totp(cfg['seed'],now),totp(cfg['seed'],now-30)))
        if not record['code_copy_verified']:
            record.update(status='copy_not_verified',verified=False);return
        browser_challenge(cfg['seed'],copied,record,decider)
        record.update(verified=all(record.get(k) is True for k in ('code_read_verified','code_copy_verified','mfa_login_verified','wrong_code_rejected','expired_code_rejected','replay_rejected')),
                      app='Ente Auth',fixture='real Ente code submitted to a loopback MFA verifier; no external service account',
                      attribution='JEV selects test entry; Skycom clicks native UI; independent RFC 6238 implementation validates code; no code or seed in receipts')
        code=copied=None
    finally:
        clipboard.clearContents()
        items=[]
        for saved in old:
            item=NSPasteboardItem.alloc().init()
            for kind,data in saved:
                if data is not None:item.setData_forType_(data,kind)
            items.append(item)
        if items:clipboard.writeObjects_(items)
        activate_pid(original);record['restored']=True


class Challenge:
    def __init__(self,seed):self.seed=seed;self.used=set()
    def verify(self,code,now=None):
        now=time.time() if now is None else now
        if not isinstance(code,str) or not re.fullmatch(r'\d{6}',code):return False
        for counter in (int(now)//30,int(now)//30-1):
            if counter not in self.used and hmac.compare_digest(code,totp(self.seed,counter*30)):
                self.used.add(counter);return True
        return False


def browser_challenge(seed,code,record,decider):
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    import threading
    from urllib.parse import parse_qs
    from playwright.sync_api import sync_playwright
    from skycom.bench_private import step
    challenge=Challenge(seed)
    html=b'''<!doctype html><meta charset="utf-8"><title>Skycom disposable MFA challenge</title><h1>Local two-factor test</h1><form><label>Verification code<input aria-label="Verification code" name="code" autocomplete="off"></label><button>Verify</button></form><p id="result"></p><script>let attempt=0;document.querySelector('form').onsubmit=async e=>{e.preventDefault();let response=await fetch('/verify',{method:'POST',body:new URLSearchParams(new FormData(e.target))});let d=await response.json();let p=document.querySelector('#result');p.textContent=d.accepted?'Authenticated':'Rejected';p.dataset.attempt=++attempt;};</script>'''
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write(html)
        def do_POST(self):
            raw=self.rfile.read(min(int(self.headers.get('Content-Length','0')),4096)).decode()
            accepted=challenge.verify(parse_qs(raw).get('code',[''])[0])
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps({'accepted':accepted}).encode())
        def log_message(self,*a):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page();page.goto('http://127.0.0.1:'+str(server.server_port))
                def submit(value,attempt,model=False):
                    if model:
                        step(page.evaluate,decider,'Fill the supplied authenticator code','Verification code','fill',value)
                        step(page.evaluate,decider,'Click Verify to submit the already-filled verification code','Verify')
                    else:
                        page.get_by_label('Verification code').fill(value);page.get_by_role('button',name='Verify',exact=True).click()
                    page.wait_for_function('n=>document.querySelector("#result").dataset.attempt===String(n)',arg=attempt)
                    return page.locator('#result').inner_text()=='Authenticated'
                wrong=str((int(code[0])+1)%10)+code[1:]
                record['wrong_code_rejected']=not submit(wrong,1)
                record['expired_code_rejected']=not submit(totp(seed,time.time()-120),2)
                record['mfa_login_verified']=submit(code,3,True)
                record['replay_rejected']=not submit(code,4)
            finally:browser.close()
    finally:server.shutdown();server.server_close();thread.join()
