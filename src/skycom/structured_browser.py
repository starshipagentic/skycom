"""Structured bridge to one tab in one isolated Playwright browser session."""
import json
from pathlib import Path
import uuid
from urllib.parse import urlsplit
from skycom import browser
from skycom.tasks import redact
from skycom.structured_chrome import OBSERVE, ACTION, prioritize_actions


def check_frame(page,frame,origin):
    """Retained frame identity plus same-origin, visible, unblocked ancestry."""
    current=frame
    while current!=page.main_frame:
        if current.is_detached():raise ValueError('observed frame was detached')
        # Parent DOM access rejects opaque sandbox and cross-origin documents.
        # Inline documents inherit origin but location.origin is the URL's
        # "null" value. Check every ancestor rather than rejecting those URLs.
        identity=current.evaluate('({url:location.href,origin:location.origin,parentAccessible:!!parent.document})')
        inherited=identity['url'].split('#',1)[0] in ('about:srcdoc','about:blank')
        if not identity['parentAccessible'] or (not inherited and identity['origin']!=origin):
            raise ValueError('frame leaves the assigned origin')
        element=current.frame_element()
        try:
            allowed=element.evaluate('''e=>{
                const dialogs=Array.from(document.querySelectorAll('dialog[open],[aria-modal=true],[role=dialog]')).filter(d=>d.getClientRects().length&&getComputedStyle(d).visibility!=='hidden');
                return !!e.getClientRects().length && getComputedStyle(e).visibility!=='hidden' &&
                    (!dialogs.length||dialogs[dialogs.length-1].contains(e));
            }''')
        finally:element.dispose()
        if not allowed:raise ValueError('frame is hidden or behind an active dialog')
        current=current.parent_frame
        if current is None:raise ValueError('frame no longer belongs to the assigned page')


def observe_frames(page,origin):
    observation_id=uuid.uuid4().hex
    script=OBSERVE.replace('OBSERVATION_ID',json.dumps(observation_id))
    result=page.evaluate(script);targets={};actions=[]
    for action in result['actions']:
        ref='r'+str(len(actions));targets[ref]=(page,action['ref'])
        actions.append(dict(action,ref=ref))
    texts=[result['text']];included=0;excluded=0
    for frame in page.frames:
        if frame==page.main_frame:continue
        try:
            check_frame(page,frame,origin)
            child=frame.evaluate(script)
        except Exception:
            excluded+=1;continue
        included+=1
        texts.append('[Embedded frame '+str(included)+']\n'+child['text'])
        for action in child['actions']:
            ref='r'+str(len(actions));targets[ref]=(frame,action['ref'])
            actions.append(dict(action,ref=ref,frame=included))
    page._skycom_frame_targets={'id':observation_id,'targets':targets}
    return dict(result,actions=actions,text='\n'.join(texts),included_frames=included,excluded_frames=excluded)


def dispatch(page, origin, operation, payload):
    """Server-side fixed operations; no caller-provided JavaScript is accepted."""
    if page.evaluate('location.origin') != origin:
        raise ValueError('assigned Playwright tab changed origin')
    if operation in ('visual_click_once','visual_receipt'):
        if not isinstance(payload,dict) or set(payload)!=( {'id','click'} if operation=='visual_click_once' else {'id'}):
            raise ValueError('invalid visual receipt request')
        ident=payload['id']
        if not isinstance(ident,str) or len(ident)!=32 or any(c not in '0123456789abcdef' for c in ident):
            raise ValueError('invalid visual execution identity')
        cache=getattr(page,'_skycom_visual_receipts',{})
        page._skycom_visual_receipts=cache
        prior=cache.get(ident)
        if operation=='visual_receipt':
            return {'known':bool(prior and prior['origin']==origin and 'result' in prior),
                    'result':prior.get('result') if prior and prior['origin']==origin else None}
        if prior:
            if prior['origin']!=origin or prior['click']!=payload['click']:
                raise ValueError('visual execution identity was reused for another action')
            if 'result' not in prior:raise ValueError('visual execution outcome is uncertain; do not replay')
            return prior['result']
        if len(cache)>=4096:raise ValueError('visual receipt capacity reached; start a new browser session')
        entry={'origin':origin,'click':payload['click']};cache[ident]=entry
        # Record the returned result before replying to a controller that may die.
        result=dispatch(page,origin,'visual_click',payload['click'])
        entry['result']=result
        return result
    if operation == 'observe':
        return observe_frames(page,origin)
    if operation in ('verify','probe'):
        from skycom.outcomes import browser_check
        return browser_check(page, payload, wait=operation=='verify')
    if operation in ('visual_capture','visual_click'):
        from skycom import visual
        try:
            return visual.capture(page) if operation=='visual_capture' else visual.click(page,payload)
        except visual.VisualNotDispatched as exc:
            return {'dispatched':False,'reason':str(exc),'effect':'none'}
    if operation == 'navigate':
        url=urlsplit(payload)
        if url.scheme not in ('https','http') or f'{url.scheme}://{url.netloc}' != origin:
            raise ValueError('navigation must stay on the assigned origin')
        page.goto(payload, wait_until='domcontentloaded')
        return {'navigated':True}
    if operation not in ('prepare','execute'):
        raise ValueError('unknown structured browser operation')
    proposal=dict(payload)
    if proposal.get('op') not in ('fill','click','native_click','select','set_checked'):
        raise ValueError('operation is unavailable in the isolated browser lane')
    registry=getattr(page,'_skycom_frame_targets',None)
    if not registry or registry['id']!=proposal.get('observation_id') or proposal.get('ref') not in registry['targets']:
        raise ValueError('stale frame observation; read again')
    target,ref=registry['targets'][proposal['ref']]
    if target is not page:check_frame(page,target,origin)
    proposal=dict(proposal,ref=ref)
    validation=dict(proposal,op='validate')
    target.evaluate(ACTION.replace('PROPOSAL',json.dumps(validation)))
    if operation=='prepare':return {'validated':True}
    if proposal['op'] in ('click','native_click'):
        # Use the retained element handle for trusted input, not a fresh selector.
        handle=target.evaluate_handle('(ref)=>window.__skycomStructured.nodes.get(ref).element',proposal['ref'])
        try:handle.as_element().click(timeout=10000)
        finally:handle.dispose()
        return {'dispatched':True}
    return target.evaluate(ACTION.replace('PROPOSAL',json.dumps(proposal)))


def private_dispatch(page,origin,proposal,secret):
    """Fresh same-origin frame validation; never return page exception text."""
    from skycom.private_fill import fill_script
    try:
        if proposal.get('op')!='private_fill' or set(proposal)!={'op','ref','observation_id'}:
            raise ValueError('Invalid private proposal')
        dispatch(page,origin,'prepare',dict(proposal,op='click'))
        target,ref=page._skycom_frame_targets['targets'][proposal['ref']]
        result=target.evaluate(fill_script(origin,ref,secret))
        if result!='filled':raise ValueError('Private fill did not verify')
        return {'filled':True,'submitted':False}
    except Exception:
        raise ValueError('Private browser fill failed') from None


class Playwright:
    kind='browser'
    supports_private_input=True
    def __init__(self,cfg):
        self.tab=str(cfg['browser_tab']);self.origin=cfg['browser_origin']
        self.session=cfg['browser_session'];self.socket=Path(cfg['browser_socket']);self.query=''
        self.visual_endpoint=cfg.get('visual_endpoint');self.grounding=None;self.visual_proposal=None

    def call(self,operation,payload=None):
        result=browser.request(['structured',self.session,self.tab,self.origin,operation,json.dumps(payload)],self.socket)
        if not result.get('ok'):raise ValueError(result.get('error','browser operation failed'))
        return redact(result['result'])

    def observe(self):
        result=self.call('observe');query,self.query=self.query,''
        actions=prioritize_actions(result['actions']);result['total_actions']=len(actions)
        if query:
            actions=[a for a in actions if query.casefold() in json.dumps(a,ensure_ascii=False).casefold()]
            result['find']=query
        result['omitted_actions']=max(0,len(actions)-60);result['actions']=actions[:60]
        text=result.get('text','')
        if len(text)>6000:
            index=text.casefold().find(query.casefold()) if query else -1
            text=text[max(0,index-1000):index+5000] if index>=0 else text[:3000]+'\n[Middle text omitted; use find]\n'+text[-3000:]
        result['text']=text
        return result

    def prepare(self,proposal):
        if proposal['op']=='private_fill':
            return self.call('prepare',dict(proposal,op='click'))
        if proposal['op']=='visual_click':
            from skycom.visual import locate
            if not self.visual_endpoint:raise ValueError('visual service is not configured')
            self.grounding=None;self.visual_proposal=None
            capture=self.visual_capture()
            self.grounding=locate(self.visual_endpoint,capture,proposal['value'])
            self.visual_proposal=dict(proposal)
            return
        if proposal['op']=='navigate':
            url=urlsplit(proposal['value'])
            if url.scheme not in ('http','https') or f'{url.scheme}://{url.netloc}'!=self.origin:
                raise ValueError('navigation must stay on the assigned origin')
            return
        self.call('prepare',proposal)

    def execute(self,proposal):
        if proposal['op']=='private_fill':
            self.prepare(proposal)
            secret=self.private_input()
            try:
                result=browser.request_private(['private_fill',self.session,self.tab,self.origin,json.dumps(proposal)],secret,self.socket)
            finally:secret=None
            if not result.get('ok'):raise ValueError('Private browser input failed')
            return result['result']
        if proposal['op']=='visual_click':
            if self.visual_proposal!=proposal or not self.grounding:raise ValueError('visual proposal was not prepared')
            self.visual_proposal=None
            return self.visual_click({k:self.grounding[k] for k in ('capture_id','x','y')})
        if proposal['op']=='read':return {'observed':True}
        if proposal['op']=='find':self.query=proposal['value'];return {'find':self.query}
        if proposal['op']=='navigate':return self.call('navigate',proposal['value'])
        return self.call('execute',proposal)

    def probe(self,checks):
        return self.verify(checks, wait=False)

    def verify(self,checks, *, wait=True):
        results=[]
        for check in checks:
            try:result=self.call('verify' if wait else 'probe',check)
            except Exception as exc:result={'passed':False,'error':str(exc)}
            results.append(result)
        return {'passed':all(r['passed'] for r in results),'checks':results}

    def visual_capture(self):
        return self.call('visual_capture')

    def visual_click(self,proposal):
        if getattr(self,'execution_id',None):
            return self.call('visual_click_once',{'id':self.execution_id,'click':proposal})
        return self.call('visual_click',proposal)

    def recover_visual_receipt(self,execution_id):
        return self.call('visual_receipt',{'id':execution_id})
