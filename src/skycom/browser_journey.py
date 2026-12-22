"""Scoped owned Chrome tabs and value-free control selection for real journeys."""
import contextlib
import json
import time
from skycom import native_chrome as chrome
from skycom.bench_errors import WrongSelection

def tab_identity(snapshot):
    return {w['id']:[t['id'] for t in w['tabs']] for w in snapshot['windows']}

def wait_for_restoration(snapshotter,expected,timeout=3):
    end=time.monotonic()+timeout
    while True:
        actual=tab_identity(snapshotter())
        if actual==expected or time.monotonic()>=end:return actual==expected,actual
        time.sleep(.05)

@contextlib.contextmanager
def owned_tab(record, url, profile, *, incognito=False, keep_verified=False):
    from skycom.native_app import ui_pid
    from skycom.native_chrome_profile import select as select_profile, selected as selected_profile
    def click_profile(pid,label):return select_profile(label,pid=pid)
    if keep_verified and incognito:raise ValueError('A retained session requires a regular browser tab')
    pid=ui_pid('Google Chrome');initial=selected_profile(pid)
    click_profile(pid,profile)
    def stable_snapshot():
        for attempt in range(20):
            try:return chrome.snapshot(pid)
            except RuntimeError:
                if attempt==19:raise
                time.sleep(.1)
    before=stable_snapshot();window=before['windows'][0]
    wid=window['id']
    if incognito:
        props=chrome.D.recordDescriptor()
        props.setDescriptor_forKeyword_(chrome.D.descriptorWithString_('incognito'),chrome.code('mode'))
        created=chrome.event(pid,'core','crel',{'kocl':chrome.D.descriptorWithTypeCode_(chrome.code('cwin')),'prdt':props})
        wid=chrome.get(pid,chrome.prop('ID  ',created))
        new=next(w for w in stable_snapshot()['windows'] if w['id']==wid)
        if new['mode']!='incognito':raise RuntimeError('Isolated login window is not incognito')
        tid=new['tabs'][0]['id']
        chrome.event(pid,'core','setd',{'----':chrome.prop('URL ',chrome.tab_spec(wid,tid)),
            'data':chrome.D.descriptorWithString_(url)})
        record['starting_state']='Disposable Travis incognito window; regular signed-in session preserved'
    else:tid=chrome.create_tab(pid,wid,url)
    def js(script):
        if selected_profile(pid)!=profile:
            raise RuntimeError('Profile changed during private journey')
        value=chrome.execute(pid,wid,tid,script)
        if value=='true':return True
        if value=='false':return False
        return value
    js.pid=pid
    js.window_id=wid
    js.tab_id=tid
    record['attribution']='Harness opens bound website; JEV selects observed controls; exact-PID/tab Skycom executor acts; DOM outcome checks. No credentials supplied to model.'
    completed=False
    try:
        yield js
        completed=True
    finally:
        keep=completed and keep_verified and record.get('website_account_verified') is True and record.get('verified') is True
        if keep:
            try:
                actual=stable_snapshot();ids=tab_identity(actual);prior=tab_identity(before)
                keep=(selected_profile(pid)==profile and set(ids)==set(prior)
                      and all([t for t in ids[w] if t!=tid]==prior[w] for w in prior)
                      and tid in ids[wid] and actual['windows'][0]['id']==wid)
                active=next(w for w in actual['windows'] if w['id']==wid)
                keep=keep and active['tabs'][active['active_tab_index']-1]['id']==tid
            except (RuntimeError,ValueError,KeyError,IndexError):keep=False
        record['session_retained']=bool(keep)
        if keep:
            record.update(retained_tab_id=tid,retained_window_id=wid,retained_profile=profile)
        else:
            record['restored']=False
            from skycom.bench_private_native import cancel_owned_authentication
            if record.get('saved_entry_found') or record.get('login_submitted_once') or record.get('unlock_prompt_verified'):
                cancel_owned_authentication()
            if incognito:chrome.event(pid,'core','clos',{'----':chrome.by_id('cwin',wid)})
            else:chrome.close_tab(pid,wid,tid)
            chrome.event(pid,'core','setd',{'----':chrome.prop('acTI',chrome.by_id('cwin',window['id'])),
              'data':chrome.D.descriptorWithInt32_(window['active_tab_index'])})
            expected=tab_identity(before)
            restored,actual=wait_for_restoration(stable_snapshot,expected)
            record['browser_restore_expected_ids']=expected
            record['browser_restore_actual_ids']=actual
            click_profile(pid,initial)
            record['restored']=restored and selected_profile(pid)==initial

def wait_for(js, expression, timeout=20):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        value=js('Boolean('+expression+')')
        if value is True or value=='true':return True
        time.sleep(.2)
    return False

def controls(js):
    # No input values, page prose, mailbox contents, passwords or OTPs.
    return json.loads(js('''JSON.stringify(Array.from(document.querySelectorAll('input,button,[role="button"],[role="textbox"],textarea')).filter(e=>e.getClientRects().length).map((e,i)=>{
      e.dataset.skycomBench=String(i);
      return {node:String(i),kind:(['INPUT','TEXTAREA'].includes(e.tagName)||e.isContentEditable)?'fill':'click',role:e.getAttribute('role')||e.tagName.toLowerCase(),label:e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.getAttribute('name')||(['BUTTON'].includes(e.tagName)||e.getAttribute('role')==='button'?e.innerText.slice(0,60):'')};
    }).filter(e=>e.label))'''))

def step(js,decider,goal,label,kind='click',value=None,*,precondition='true'):
    end=time.monotonic()+10
    while True:
        actions=controls(js)
        matches=[a for a in actions if a['label']==label and a['kind']==kind]
        if len(matches)==1 or time.monotonic()>end:break
        time.sleep(.2)
    if len(matches)!=1:raise RuntimeError('Expected unique observed control: '+label)
    target=matches[0];expected=('TYPE_TEXT:' if kind=='fill' else 'CLICK:')+target['node']
    # Account menu labels are not needed by the model.
    actions=[a for a in actions if not a['label'].startswith('Google Account:')]
    choice=decider.select(actions,goal,criteria='Select the visible '+kind+' control whose label is exactly '+json.dumps(label)+'. Use TYPE_TEXT for a fill field and CLICK for a button; do not substitute a neighboring control.',direct=expected)
    if choice!=expected:raise WrongSelection('Model selected a different control for '+label)
    fresh=controls(js)
    matches=[a for a in fresh if a['label']==label and a['kind']==kind]
    if len(matches)!=1:raise RuntimeError('Browser target changed during control selection')
    target=matches[0]
    selector='[data-skycom-bench="'+target['node']+'"]'
    guard='''if (!('''+precondition+''')) throw Error('Bound browser precondition changed');
    const e=document.querySelector('''+json.dumps(selector)+''');
    if(!e||!e.getClientRects().length)throw Error('Observed browser target disappeared');
    const label=e.getAttribute('aria-label')||e.getAttribute('placeholder')||e.getAttribute('name')||((e.tagName==='BUTTON'||e.getAttribute('role')==='button')?e.innerText.slice(0,60):'');
    const kind=(['INPUT','TEXTAREA'].includes(e.tagName)||e.isContentEditable)?'fill':'click';
    if(label!=='''+json.dumps(label)+'''||kind!=='''+json.dumps(kind)+''')throw Error('Observed browser target changed');
    '''
    if kind=='click':
        js('(()=>{'+guard+'e.click();return true})()')
    else:
        js('''(()=>{'''+guard+'''e.focus();
          if(e.isContentEditable){e.textContent='''+json.dumps(value)+''';}
          else {const proto=e.tagName==='TEXTAREA'?HTMLTextAreaElement.prototype:HTMLInputElement.prototype;
          Object.getOwnPropertyDescriptor(proto,'value').set.call(e,'''+json.dumps(value)+''');}
          e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return true})()''')

