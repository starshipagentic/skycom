"""Owned loopback website for password -> MFA enrollment -> fresh login proof.

All credentials are disposable and in memory. Never use this fixture as a public
identity service. UI setup-key output is deliberately private to the browser.
"""
import base64
import contextlib
import hmac
import json
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs
from skycom.bench_totp import Challenge


class Account:
    def __init__(self):
        self.username='skycom-'+secrets.token_hex(4)
        self.password=secrets.token_urlsafe(24)
        self.issuer='Skycom Enrollment'
        self.pending=None;self.verifier=None;self.sessions={}
        self.enrollments=0;self.mfa_logins=0

    def login(self,username,password):
        if not hmac.compare_digest(username,self.username) or not hmac.compare_digest(password,self.password):
            return None
        token=secrets.token_urlsafe(24)
        self.sessions[token]='challenge' if self.verifier else 'authenticated'
        return token

    def state(self,token):
        phase=self.sessions.get(token,'anonymous')
        result={'phase':phase,'mfa_enabled':self.verifier is not None}
        if phase=='authenticated':
            result.update(username=self.username,issuer=self.issuer)
            if self.pending:result['setup_key']=self.pending.seed
        return result

    def setup(self,token):
        if self.sessions.get(token)!='authenticated' or self.verifier:return False
        if self.pending is None:
            self.pending=Challenge(base64.b32encode(secrets.token_bytes(20)).decode())
        return True

    def confirm(self,token,code,now=None):
        if self.sessions.get(token)!='authenticated' or self.pending is None:return False
        if not self.pending.verify(code,now):return False
        self.verifier=self.pending;self.pending=None;self.enrollments+=1
        return True

    def verify(self,token,code,now=None):
        if self.sessions.get(token)!='challenge' or self.verifier is None:return False
        if not self.verifier.verify(code,now):return False
        self.sessions[token]='authenticated';self.mfa_logins+=1
        return True

    def logout(self,token):self.sessions.pop(token,None)


HTML = b'''<!doctype html><meta charset="utf-8"><title>Skycom enrollment test</title>
<style>body{background:#101815;color:#e2ebe3;font:18px system-ui;max-width:640px;margin:4rem auto}label{display:block;margin:1rem 0}input,button{font:inherit;padding:.7rem}pre{white-space:pre-wrap}button{cursor:pointer}</style>
<h1>Disposable account security</h1><main></main><p id="result" role="status"></p>
<script>
let state;
async function send(path,body={}){let r=await fetch(path,{method:'POST',body:new URLSearchParams(body)});let d=await r.json();document.querySelector('#result').textContent=d.ok?'Accepted':'Rejected';await render();return d.ok}
async function render(){state=await(await fetch('/state')).json();let main=document.querySelector('main');main.replaceChildren();
function button(name,action){let b=document.createElement('button');b.textContent=name;b.onclick=action;main.append(b)}
function form(fields,submit,action){let f=document.createElement('form');for(let name of fields){let label=document.createElement('label');label.textContent=name;let input=document.createElement('input');input.name=name;input.autocomplete='off';if(name==='Password')input.type='password';label.append(input);f.append(label)}let b=document.createElement('button');b.textContent=submit;f.append(b);f.onsubmit=e=>{e.preventDefault();action(Object.fromEntries(new FormData(f)))};main.append(f)}
if(state.phase==='anonymous'){form(['Username','Password'],'Log in',v=>send('/login',v));return}
if(state.phase==='challenge'){form(['Authentication code'],'Verify login',v=>send('/verify',v));return}
let heading=document.createElement('h2');heading.textContent=state.mfa_enabled?'Two-factor authentication enabled':'Account signed in';main.append(heading);
if(!state.mfa_enabled){if(state.setup_key){let p=document.createElement('p');p.textContent='Enter this setup key in your authenticator';main.append(p);let key=document.createElement('pre');key.id='setup-key';key.textContent=state.setup_key;main.append(key);form(['Authentication code'],'Confirm enrollment',v=>send('/confirm',v))}else button('Enable two-factor authentication',()=>send('/setup'))}
button('Log out',()=>send('/logout'))}
render();</script>'''


@contextlib.contextmanager
def website():
    account=Account();lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def token(self):
            from http.cookies import SimpleCookie
            cookie=SimpleCookie(self.headers.get('Cookie',''))
            return cookie['session'].value if 'session' in cookie else ''
        def reply(self,value,cookie=None):
            body=json.dumps(value).encode()
            self.send_response(200);self.send_header('Content-Type','application/json')
            self.send_header('Cache-Control','no-store')
            if cookie is not None:self.send_header('Set-Cookie','session='+cookie+'; HttpOnly; SameSite=Strict; Path=/')
            self.end_headers();self.wfile.write(body)
        def valid_host(self):return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
        def do_GET(self):
            if not self.valid_host():self.send_error(403);return
            if self.path=='/state':
                with lock:self.reply(account.state(self.token()))
            elif self.path=='/':
                self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(HTML)
            else:self.send_error(404)
        def do_POST(self):
            origin='http://127.0.0.1:'+str(self.server.server_port)
            if not self.valid_host() or self.headers.get('Origin')!=origin:self.send_error(403);return
            length=int(self.headers.get('Content-Length','0'))
            if length>4096:self.send_error(413);return
            values=parse_qs(self.rfile.read(length).decode());token=self.token()
            get=lambda name:values.get(name,[''])[0]
            with lock:
                if self.path=='/login':
                    new=account.login(get('Username'),get('Password'));self.reply({'ok':bool(new)},new);return
                if self.path=='/setup':ok=account.setup(token)
                elif self.path=='/confirm':ok=account.confirm(token,get('Authentication code'))
                elif self.path=='/verify':ok=account.verify(token,get('Authentication code'))
                elif self.path=='/logout':account.logout(token);self.reply({'ok':True},'');return
                else:self.send_error(404);return
                self.reply({'ok':ok})
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield 'http://127.0.0.1:'+str(server.server_port),account
    finally:server.shutdown();server.server_close();thread.join()
