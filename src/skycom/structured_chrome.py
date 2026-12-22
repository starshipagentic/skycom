"""Structured Chrome bridge: observed element handles, direct calls, no shell text."""
from contextlib import contextmanager
import json
import os
import time
import uuid
from skycom.lanes import realbrowse
from skycom.tasks import redact

# References retain node identity, not its changing position in the DOM.
OBSERVE = r'''(() => {
const label=e=>((e.labels&&Array.from(e.labels).map(x=>x.innerText).join(' '))||e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.innerText||e.title||e.name||'').trim().slice(0,160);
// Bind repeated labels to their visible record, never to an inferred row index.
const context=e=>{const row=e.closest('tr,[role=row],li,[role=listitem]');
 return row?(row.innerText||'').replace(/\s+/g,' ').trim().slice(0,600):'';};
const signature=e=>JSON.stringify([e.tagName,e.type,e.getAttribute('role'),label(e),e.getAttribute('href'),context(e)]);
const state={id:OBSERVATION_ID, nodes:new Map(), signature};
window.__skycomStructured=state;
const values=window.__skycomStructuredValues || (window.__skycomStructuredValues=new WeakMap());
// An empty portal root (aria-modal with no content) is not a dialog: scoping to it
// blinds the observation and refuses every action behind a blank overlay.
const isDialog=e=>((e.innerText||'').trim().length>0)||!!e.querySelector('a,button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=radio],[role=tab]');
const dialogs=Array.from(document.querySelectorAll('dialog[open],[aria-modal=true],[role=dialog]')).filter(e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden' && isDialog(e));
const scope=dialogs.length?dialogs[dialogs.length-1]:document;
const actions=[];
for(const e of scope.querySelectorAll('a,button,input,select,textarea,label,[role=button],[role=link],[role=checkbox],[role=radio],[role=tab],[onclick]')) {
 if(e.tagName==='LABEL' && (!e.control || e.control.getClientRects().length)) continue;
 if(!e.getClientRects().length || e.matches(':disabled') || e.getAttribute('aria-disabled')==='true') continue;
 const ref='r'+actions.length;
 state.nodes.set(ref,{element:e,signature:signature(e)});
 e.setAttribute('data-rbref',ref);
 actions.push({ref,label:label(e),context:context(e),tag:e.tagName.toLowerCase(),type:e.type||'',role:e.getAttribute('role')||'',
 checked:('checked' in e)?e.checked:e.getAttribute('aria-checked'),filled:!!e.value,
 savedAutofill:e.matches(':-webkit-autofill'),
 lastFill:values.has(e)?values.get(e):undefined,
 matchesLastFill:values.has(e)?e.value===values.get(e):undefined,
 options:e.tagName==='SELECT'?Array.from(e.options).map(o=>({label:o.label,value:o.value,selected:o.selected,disabled:o.disabled})):undefined});
}
return {id:state.id,url:location.href,title:document.title,text:(scope===document?(document.body?document.body.innerText:''):scope.innerText).slice(0,12000),modal:scope!==document,actions};
})()'''

ACTION = r'''(() => {
const p=PROPOSAL,s=window.__skycomStructured;
if(!s || s.id!==p.observation_id) throw Error('stale observation; read again');
const item=s.nodes.get(p.ref),e=item&&item.element;
if(!e || !e.isConnected || s.signature(e)!==item.signature) throw Error('target changed; read again');
const isDialog=x=>((x.innerText||'').trim().length>0)||!!x.querySelector('a,button,input,select,textarea,[role=button],[role=link],[role=checkbox],[role=radio],[role=tab]');
const dialogs=Array.from(document.querySelectorAll('dialog[open],[aria-modal=true],[role=dialog]')).filter(x=>x.getClientRects().length && getComputedStyle(x).visibility!=='hidden' && isDialog(x));
if(dialogs.length && !dialogs[dialogs.length-1].contains(e)) throw Error('target is behind the active dialog; read again');
if(!e.getClientRects().length || e.matches(':disabled') || e.getAttribute('aria-disabled')==='true') throw Error('target unavailable');
if(p.op==='validate') return {validated:true};
if(p.op==='click') { e.click(); return {dispatched:true}; }
if(p.op==='fill') {
 if(!['INPUT','TEXTAREA'].includes(e.tagName) || ['password','checkbox','radio','file','hidden','submit','button'].includes(e.type) || e.readOnly) throw Error('target is not an editable text field');
 const proto=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
 Object.getOwnPropertyDescriptor(proto,'value').set.call(e,p.value);
 (window.__skycomStructuredValues || (window.__skycomStructuredValues=new WeakMap())).set(e,p.value);
 e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
 return {matched:e.value===p.value};
}
if(p.op==='set_checked') {
 const native=['checkbox','radio'].includes(e.type),role=e.getAttribute('role');
 if(!native && !['checkbox','radio'].includes(role)) throw Error('target has no checked state');
 if((e.type==='radio'||role==='radio') && !p.value) throw Error('select a different radio option instead');
 const checked=()=>native?e.checked:e.getAttribute('aria-checked')==='true';
 if(checked()!==p.value) e.click();
 return {matched:checked()===p.value};
}
if(p.op==='select') {
 if(e.tagName!=='SELECT') throw Error('target is not a select');
 const matches=Array.from(e.options).filter(o=>o.value===p.value);
 if(matches.length!==1 || matches[0].disabled) throw Error('option missing, ambiguous or disabled');
 e.value=p.value;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));
 return {matched:e.value===p.value};
}
throw Error('unsupported operation');
})()'''

CHECK = r'''(() => {
const c=CHECK_SPEC;
if(location.href!==c.url) return {passed:false,error:'URL does not match'};
let es;try {es=document.querySelectorAll(c.selector);}catch(e){return {passed:false,error:'invalid selector'};}
if(es.length!==1 || !es[0].getClientRects().length) return {passed:false,error:'expected one visible target'};
const e=es[0],norm=x=>String(x).replace(/\s+/g,' ').trim();
let passed;
if('text' in c) passed=norm(e.innerText||e.textContent)===norm(c.text);
else if('value' in c) passed=e.value===c.value;
else passed=(('checked' in e)?e.checked:e.getAttribute('aria-checked')==='true')===c.checked;
return {passed,error:passed?null:'observed state does not match'};
})()'''


def prioritize_actions(actions):
    """Keep editable controls and buttons ahead of navigation when observations cap out.

    References still identify the original retained DOM nodes; no ref is renumbered.
    """
    def priority(action):
        if action.get('tag') in ('input','textarea','select','label') or action.get('role') in ('checkbox','radio','tab'):
            return 0
        if action.get('tag') == 'button' or action.get('role') == 'button':
            return 1 if action.get('label') else 2
        return 3
    return sorted(actions, key=priority)


SETTLE_JS = ('(function(){return JSON.stringify([document.readyState,'
             '(document.body?document.body.innerText.length:0),'
             'document.querySelectorAll("*").length]);})()')


class Chrome:
    supports_private_input = True
    def __init__(self, cfg):
        self.tab = str(cfg['chrome_tab'])
        self.origin = cfg['chrome_origin']
        self.started = time.time()
        self.download_ids = set()
        self.secret_path = cfg.get('secret_path', '')
        self.query = ''
        self.window = cfg.get('chrome_window')
        self.profile = cfg.get('chrome_profile')
        if cfg.get('chrome_profile'):
            from skycom.chrome_scope import bind_profile
            binding=bind_profile(self.tab,cfg['chrome_profile'],self.window)
            cfg.update(binding)
            self.window=binding['chrome_window']

    def js(self, expression, enforce_origin=True):
        guard = ('if(location.origin!==%s) throw Error("assigned tab changed origin");' % json.dumps(self.origin)) if enforce_origin else ''
        script = '(function(){' + guard + 'return JSON.stringify(' + expression + ');})()'
        raw = realbrowse.jxa('var windows=app.windows();'
                            'if(argv[2]) windows=windows.filter(w=>String(w.id())===argv[2]);'
                            'var t=windows.flatMap(w=>w.tabs()).find(t=>String(t.id())===argv[0]);'
                            'if(!t) throw Error("assigned tab is closed or changed window");return t.execute({javascript:argv[1]});', self.tab, script, str(self.window or ''))
        return redact(json.loads(raw))

    def download_evidence(self):
        """Saved files become visible progress, read from Chrome's own history."""
        try:
            from skycom import files
            rows = files.chrome_downloads(profile=self.profile, since=self.started)
        except (OSError, ValueError):
            return []
        fresh = {row['id'] for row in rows if row['id'] not in self.download_ids}
        self.download_ids.update(row['id'] for row in rows)
        return [{'name': row['name'], 'state': row['state'], 'new': row['id'] in fresh}
                for row in rows[:12]]

    def observe(self):
        scope = None
        if self.profile:
            from skycom.chrome_scope import bind_profile
            binding = bind_profile(self.tab, self.profile, self.window)
            scope = dict(source='native Chrome Profiles menu', tab=self.tab,
                         profile=binding['chrome_profile'], window=binding['chrome_window'])
        observation = self.js(OBSERVE.replace('OBSERVATION_ID', json.dumps(uuid.uuid4().hex)))
        observation.pop('browser_scope', None)
        if scope is not None:
            observation['browser_scope'] = scope
        query, self.query = self.query, ''
        actions = prioritize_actions(observation['actions'])
        observation['total_actions'] = len(actions)
        if query:
            actions = [a for a in actions if query.casefold() in json.dumps(a, ensure_ascii=False).casefold()]
            observation['find'] = query
        observation['omitted_actions'] = max(0, len(actions) - 60)
        observation['actions'] = actions[:60]
        text = observation.get('text', '')
        if len(text) > 6000:
            index = text.casefold().find(query.casefold()) if query else -1
            if index >= 0:
                text = text[max(0, index-1000):index+5000]
            else:
                text = text[:3000] + '\n[Middle text omitted; use find to narrow the observation]\n' + text[-3000:]
        observation['text'] = text
        observation['downloads'] = self.download_evidence()
        return observation

    @contextmanager
    def environment(self):
        updates = {'SKYCOM_CHROME_TAB': self.tab, 'SKYCOM_CHROME_ORIGIN': self.origin,
                   'SKYCOM_SECRET_PATH': self.secret_path}
        old = {k: os.environ.get(k) for k in updates}
        os.environ.update(updates)
        try:
            yield
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def prepare(self, proposal):
        if proposal['op'] == 'navigate':
            from urllib.parse import urlsplit
            url = urlsplit(proposal['value'])
            if url.scheme + '://' + url.netloc != self.origin:
                raise ValueError('navigation leaves the assigned origin')
            self.js('({ready:true})')
        else:
            if proposal['op'] == 'save_token' and not self.secret_path:
                raise ValueError('save_token needs a configured --secret-path destination')
            self.js(ACTION.replace('PROPOSAL', json.dumps(dict(proposal, op='validate'))))

    def settle(self, before, timeout=2.0, interval=0.15):
        """Poll until the page differs from ``before``; return elapsed ms, or None on timeout.

        A DOM change lands ~250 ms after a click. A single read taken immediately reports no
        change on a success, which the controller interprets as "no progress" and answers by
        repeating the same action. Polling turns that cliff into a curve.
        """
        started = time.time()
        while time.time() - started < timeout:
            try:
                if self.js(SETTLE_JS, enforce_origin=False) != before:
                    return int((time.time() - started) * 1000)
            except Exception:
                pass
            time.sleep(interval)
        return None

    def execute(self, proposal):
        op = proposal['op']
        if op == 'private_fill':
            provider = getattr(self,'private_input',None)
            if provider is None or not self.profile:
                raise ValueError('Private input requires a caller-bound channel and exact Chrome profile')
            self.prepare(proposal)
            from skycom.private_fill import fill
            secret = provider()
            try:
                result = fill(self.profile,self.tab,self.origin,proposal['ref'],secret)
            finally:
                secret = None
            if not result['filled']:
                raise ValueError('Private fill did not succeed: '+result['status'])
            return result
        if op in ('read', 'find'):
            self.query = proposal['value'] if op == 'find' else ''
            return {'observed': True}
        if op == 'navigate':
            from urllib.parse import urlsplit
            url = urlsplit(proposal['value'])
            if url.scheme + '://' + url.netloc != self.origin:
                raise ValueError('navigation leaves the assigned origin')
            return self.js('(()=>{location.href=%s;return {dispatched:true};})()' % json.dumps(proposal['value']))
        if op in ('native_click', 'save_token'):
            check = dict(proposal, op='validate')
            def validate():
                return self.js(ACTION.replace('PROPOSAL', json.dumps(check)))
            validate()
            with self.environment():
                if op == 'native_click':
                    message=realbrowse.native_click(int(self.tab), proposal['ref'], before_click=validate)
                    return {'dispatched': True, 'message': message}
                from skycom.token_store import save_from_tab
                return save_from_tab(realbrowse.tab_index_by_id(self.tab), proposal['ref'])
        before = None
        if proposal['op'] in ('click', 'fill', 'select', 'set_checked'):
            try:
                before = self.js(SETTLE_JS, enforce_origin=False)
            except Exception:
                before = None
        result = self.js(ACTION.replace('PROPOSAL', json.dumps(proposal)))
        if before is not None:
            settled = self.settle(before)
            if isinstance(result, dict):
                result['settled_ms'] = settled
        return result

    def verify(self, checks):
        results = []
        for check in checks:
            try:
                if str(check['tab_id']) != self.tab:
                    raise ValueError('check names another tab')
                result = self.js(CHECK.replace('CHECK_SPEC', json.dumps(check)))
            except Exception as exc:
                result = {'passed': False, 'error': str(exc)}
            results.append(dict(result, check=check))
        return {'passed': all(r['passed'] for r in results), 'checks': results}
