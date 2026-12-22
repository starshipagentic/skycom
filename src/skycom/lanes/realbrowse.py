#!/usr/bin/env python3
"""realbrowse — control existing signed-in Google Chrome through JXA/Apple Events.

Discover a stable tab ID, then explicitly target that tab:
  realbrowse tabs
  realbrowse active                  selected profile and visible tab identity
  realbrowse --tab-id ID focus        bring an observed tab forward; verify with active
  realbrowse where | windows        aliases for tab/window inventory
  realbrowse gmails                 list discovered Gmail account tabs
  realbrowse judge-health           check the configured judge's exact health reply
  realbrowse --tab-id ID save-token REF   authorized token extraction; requires scoped secret destination
  realbrowse --tab-id ID read
  realbrowse --tab-id ID find "Login"
  realbrowse --tab-id ID click r33
  realbrowse --tab-id ID native-click r33
  realbrowse --tab-id ID fill r2 "text"
  realbrowse --tab-id ID navigate https://huggingface.co/settings/tokens

Native click uses the assigned foreground tab and a unique on-screen OCR label;
it can activate Chrome saved autofill when synthetic clicks cannot. Read after actions.
Read observations omit input values and redact Hugging Face token strings.
Missing JavaScript permission is a blocker, never automatic permission to enable it.
Freeform goals additionally require Laya and the configured Skycom judge.
For a restricted model run use skycom do --chrome-tab ID [--secret-path PATH].
"""
import argparse, json, math, os, re, subprocess, sys, time, urllib.request


def osa(script, *args):
    r = subprocess.run(["osascript", "-"] + [str(x) for x in args], input=script,
                       capture_output=True, text=True, timeout=30)
    if r.returncode: raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout.strip()

# JXA resolves the installed Chrome instead of AppleScript's ambiguous name
# binding when several Chrome processes are running. Stable tab IDs fail closed.
def jxa(body, *args):
    script = 'function run(argv) { var app = Application("com.google.Chrome"); ' + body + ' }'
    r = subprocess.run(['osascript', '-l', 'JavaScript', '-'] + [str(a) for a in args],
                       input=script, capture_output=True, text=True, timeout=30)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout.strip()


def run_js(tab_index, js):
    try:
        pinned = os.environ.get('SKYCOM_CHROME_TAB')
        if pinned:
            return jxa('var t=app.windows().flatMap(w=>w.tabs()).find(t=>String(t.id())===argv[0]); '
                       'if(!t) throw Error("assigned tab id no longer exists"); '
                       'return t.execute({javascript:argv[1]});', pinned, js)
        return jxa('var ts=app.windows().flatMap(w=>w.tabs()); '
                   'var i=Number(argv[0]); if(i<1 || i>ts.length) throw Error("tab missing"); '
                   'return ts[i-1].execute({javascript:argv[1]});', tab_index, js)
    except RuntimeError as exc:
        if 'turned off' in str(exc):
            raise SystemExit('Browser access blocked: JavaScript from Apple Events is off for '
                             'the selected tab. Stop; do not change security settings automatically.')
        raise


def tab_index_by_id(tab_id):
    return int(jxa('var ts=app.windows().flatMap(w=>w.tabs()); '
                   'var i=ts.findIndex(t=>String(t.id())===argv[0]); '
                   'if(i<0) throw Error("assigned tab id no longer exists"); return i+1;', tab_id))


def tabs():
    return json.loads(jxa('var i=0; return JSON.stringify(app.windows().flatMap(w=>'
        'w.tabs().map(t=>({index:++i,id:String(t.id()),window_id:String(w.id()),'
        'title:t.title(),url:t.url()}))));'))


def active_tab():
    from skycom import native_chrome as c
    from skycom.native_app import ui_pid
    from skycom.native_chrome_profile import selected
    pid=ui_pid('Google Chrome');windows=c.snapshot(pid)['windows']
    if not windows:raise ValueError('Chrome has no visible target window')
    w=windows[0];t=w['tabs'][w['active_tab_index']-1]
    return dict(profile=selected(pid),window_id=w['id'],tab_id=t['id'],url=t['url'],title=t['title'])


def focus_tab(tab_id):
    from skycom import native_chrome as c
    from skycom.native_app import ui_pid,activate_pid
    pid=ui_pid('Google Chrome');windows=c.snapshot(pid)['windows']
    matches=[(w,i) for w in windows for i,t in enumerate(w['tabs'],1) if str(t['id'])==str(tab_id)]
    if len(matches)!=1:raise ValueError('Observed tab is missing or ambiguous')
    w,index=matches[0]
    c.event(pid,'core','setd',{'----':c.prop('acTI',c.by_id('cwin',w['id'])),'data':c.D.descriptorWithInt32_(index)})
    c.front_window(pid,w['id']);activate_pid(pid)
    result=active_tab()
    if str(result['tab_id'])!=str(tab_id):raise RuntimeError('Requested tab did not become active')
    return result


def navigate_id(tab_id, url):
    return jxa('var t=app.windows().flatMap(w=>w.tabs()).find(t=>String(t.id())===argv[0]); '
               'if(!t) throw Error("assigned tab id no longer exists"); t.url=argv[1]; '
               'return "navigated";', tab_id, url)

NATIVE_LABEL_JS = r'''(function(){
var e=document.querySelector(SELECTOR);
if(!e || !e.isConnected || !e.getClientRects().length || getComputedStyle(e).visibility==="hidden") return "";
var text=(e.innerText||"").trim();
if(text) return text;
var labels=Array.from(e.labels||[]).filter(l=>l.getClientRects().length && getComputedStyle(l).visibility!=="hidden");
if(labels.length===1) return labels[0].innerText.trim();
return e.matches(":placeholder-shown") ? (e.getAttribute("placeholder")||"").trim() : "";
})()'''


def native_click(tab_id, ref, before_click=None):
    """Use a unique OCR label only after activating and checking the assigned tab."""
    from skycom.lanes.axlocate import capture_main, ocr, screen_point
    from skycom.lanes import axmouse
    label = run_js(tab_index_by_id(tab_id), NATIVE_LABEL_JS.replace('SELECTOR',json.dumps('[data-rbref="%s"]' % ref)))
    if not label or len(label) > 80:
        raise ValueError('Native click requires a short visible text label.')
    context = json.loads(jxa('for(var w of app.windows()){var ts=w.tabs();for(var i=0;i<ts.length;i++){'
        'if(String(ts[i].id())===argv[0]){w.activeTabIndex=i+1;w.index=1;app.activate();'
        'return JSON.stringify({window:String(w.id()),bounds:w.bounds()});}}}throw Error("missing tab");', tab_id))
    b = context['bounds']
    region = [b['x'], b['y'], b['width'], b['height']]
    with capture_main(region) as (picture, region):
        hits = [(t, box) for t, box in ocr(picture) if t.casefold() == label.casefold()]
    if len(hits) != 1:
        raise ValueError('Native click needs exactly one visible OCR match; found %d.' % len(hits))
    active = jxa('return String(app.frontmost())+"|"+String(app.windows[0].activeTab.id());')
    if active != 'true|' + str(tab_id):
        raise ValueError('Assigned tab lost foreground; no click was posted.')
    if not axmouse.Q.CGPreflightPostEventAccess():
        raise ValueError('Mouse event permission missing.')
    x, y = screen_point(hits[0][1], region)
    if before_click is not None:
        before_click()
    axmouse.click(x, y)
    return 'Native click posted; read the page to verify the outcome.'

def auth_recovery_required(text):
    lower = text.lower()
    return 'password' in lower and ('you must set a new password' in lower or
                                   'password has been exposed in known data breaches' in lower)


OBSERVE_JS = r'''JSON.stringify((function(){
  var out={url:location.href,title:document.title,text:(document.body?document.body.innerText:"").slice(0,3000),actions:[]};
  var i=0;
  document.querySelectorAll('a,button,input,select,textarea,[role=button],[role=link],[onclick]').forEach(function(el){
    if(!el.offsetParent || el.matches(':disabled') || el.getAttribute('aria-disabled')==='true') return;
    el.setAttribute('data-rbref','r'+i);
    var t=((el.labels&&el.labels.length?Array.from(el.labels).map(l=>l.innerText).join(' '):'')||el.getAttribute('aria-label')||el.getAttribute('placeholder')||el.innerText||el.getAttribute('title')||el.name||'').trim().slice(0,80);
    if(el.tagName==='INPUT') t += ' [filled='+Boolean(el.value)+', savedAutofill='+el.matches(':-webkit-autofill')+']';
    var tag=el.tagName.toLowerCase();
    var role=el.getAttribute('role')||(tag==='a'?'link':tag==='button'?'button':(tag==='input'||tag==='textarea')?'textbox':tag==='select'?'combobox':'');
    var kind=(tag==='input'||tag==='textarea')?'fill':tag==='select'?'select':'click';
    out.actions.push({index:'r'+i,node:'r'+i,kind:kind,tag:tag,text:t,role:role,type:el.type||'',checked:('checked' in el)?el.checked:el.getAttribute('aria-checked')});
    i++;});
  return out;})())'''

def observe(tab):
    raw = run_js(tab, OBSERVE_JS)
    try:
        # Do not send API tokens to the controller or its logs.
        return json.loads(re.sub(r'hf_[A-Za-z0-9]{10,}', '[REDACTED_TOKEN]', raw))
    except Exception:
        raise SystemExit(
            "Could not read tab %s — Apple Events returned %r.\n"
            "Likely causes: an agent Chrome instance hijacked Apple Events, the AE JS toggle is off\n"
            "for this profile, or the tab is not ready.\n"
            "Preflight:  realbrowse where        Stop agents:  chrome-agent stop <label>"
            % (tab, str(raw)[:60]))

READY_JS = "document.readyState"
def wait_ready(tab, timeout=8.0, interval=0.25):
    """Poll until the tab is loaded; return as soon as it is, not on a fixed sleep."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            if run_js(tab, READY_JS) == "complete":
                return time.time() - t0
        except Exception:
            pass
        time.sleep(interval)
    return time.time() - t0

CLICK_JS = ("var el=document.querySelector('[data-rbref=\"%s\"]'); if(!el){'GONE'}else if(el.matches(':disabled') || el.getAttribute('aria-disabled')==='true'){'BLOCKED'}else{"
            "['mousedown','mouseup','click'].forEach(function(ev){el.dispatchEvent(new MouseEvent(ev,{bubbles:true,cancelable:true,view:window}));});"
            "var a=el.closest?el.closest('a[href]'):null; var h=a?a.href:'';"
            "if(h && !h.startsWith('javascript')){ location.href=h; 'NAV '+h.slice(0,80); }"
            "else { 'CLICKED'; }}")
SIG_JS = ("(function(){var e=document.querySelectorAll('a,button,input,select,textarea');"
          "return location.href+'|'+document.title+'|'+e.length+'|'+"
          "(document.body?document.body.innerText.length:0);})()")
# a read-intent goal must never be routed to TYPE_TEXT (that lands in a search box and
# "answers" from the wrong page). Guard it, then let the judge extract from the live page.
READ_RE = re.compile(r"(?i)^\s*(report|read|summari[sz]e|tell me|what|which|who|list|show me|find out|explain)")
SCROLL_DOWN_JS = "window.scrollBy(0, Math.round(window.innerHeight*0.9)); 'SCROLLED'"
SCROLL_UP_JS   = "window.scrollBy(0, -Math.round(window.innerHeight*0.9)); 'SCROLLED'"
TYPE_JS = ("var el=document.querySelector('[data-rbref=\"%s\"]'); if(!el){'GONE'}else if(el.matches(':disabled') || el.getAttribute('aria-disabled')==='true'){'BLOCKED'}else{"
           "if(el.type==='password') throw Error('Password entry blocked; use saved autofill'); el.focus(); el.value=%s; el.dispatchEvent(new Event('input',{bubbles:true}));"
           " el.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',keyCode:13,bubbles:true}));"
           " el.dispatchEvent(new KeyboardEvent('keyup',{key:'Enter',keyCode:13,bubbles:true}));'TYPED'}")

# ── which account is which tab (Gmail's avatar chip aria-label) ─────────────
ACCOUNT_JS = ("(function(){var a=document.querySelector('[aria-label^=\"Google Account\"]');"
              "return a?a.getAttribute('aria-label'):'NOCHIP';})()")

def gmails():
    found = {}
    for t in tabs():
        if "mail.google.com" in t["url"]:
            try: lbl = run_js(t["index"], ACCOUNT_JS)
            except Exception: lbl = "NOCHIP"
            m = re.search(r"[\w.+-]+@[\w.-]+", lbl) or re.search(r"[\w.+-]+@[\w.-]+", t["title"])
            found[t["index"]] = (m.group(0) if m else "signed-out?", t)
    return found

def agent_chromes_running():
    """Labels of ChromeAgent CDP Chromes currently running.
    While any are up, Apple Events can bind to one of THEM instead of the real
    Chrome: they are JS-OFF (the AE toggle is per profile) and logged out, so
    Google serves bot-checks. Stop them before AE work."""
    try:
        out = subprocess.run(["ps", "ax", "-o", "command"], capture_output=True,
                             text=True, timeout=10).stdout
    except Exception:
        return []
    # anchor on the flag + path so this can never match its own command line
    # (the path contains a space: ".../Application Support/ChromeAgent/<label>/...")
    return sorted(set(re.findall(r"--user-data-dir=.*?/ChromeAgent/([A-Za-z0-9._-]+)", out)))

# The packaged judge follows Skycom's explicitly selected route, never JUDGE from
# the shell or an unrelated helper's default cloud provider.
def judge_config():
    from skycom.cli import load_cfg, model_route
    encoded = os.environ.get("SKYCOM_TOOL_CONFIG")
    cfg = json.loads(encoded) if encoded else load_cfg()
    model_route(cfg)
    return cfg


def flash(prompt, max_tokens=200):
    from skycom.cli import _chat
    return _chat(judge_config(), [{"role": "user", "content": prompt +
                       "\nReturn a brief answer, at most %d tokens." % max_tokens}])


def laya_decide(state, questions):
    body = {"state": state, "model": "laya", "questions": questions}
    req = urllib.request.Request("http://127.0.0.1:8020/v1/systemone", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=20))

# Match complete action words, not truncated stems followed by a word boundary.
DESTRUCTIVE = re.compile(r"(?i)\b(delete|deleting|remove|removing|trash|archive|archiving|"
                         r"unsubscribe|send|reply|forward|sign[ -]?out|log[ -]?out)\b")
SUPPORTED = {'CLICK', 'TYPE_TEXT', 'SCROLL_DOWN', 'SCROLL_UP', 'WAIT', 'DONE', 'BLOCKED'}


def decision_target(table, questions, response):
    """Reject unoffered operations/targets before any executor or judge redirect."""
    try:
        answers = response['answers']
        answer = answers['operation']
        op, confidence = answer['choice'], answer['confidence']
        if op not in SUPPORTED or op not in questions['operation']['criteria']:
            raise ValueError('unoffered operation')
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError('invalid confidence')
        target = None
        if op in ('CLICK', 'TYPE_TEXT'):
            name = op.lower() + '_target'
            index = str(answers[name]['choice'])
            target = table.by_index().get(index)
            if index not in questions[name]['criteria'] or target is None or op not in target.operations or target.disabled:
                raise ValueError('target does not support the operation')
        return op, confidence, target
    except (KeyError, TypeError, AttributeError, ValueError) as exc:
        raise ValueError('invalid browser decision: ' + str(exc)) from exc


def guard_target(target, allow_destructive=False):
    if target is not None and DESTRUCTIVE.search(target.label) and not allow_destructive:
        raise ValueError('destructive browser target refused: ' + target.label +
                         ' (requires --allow-destructive)')


def main():
    ap = argparse.ArgumentParser(
        description="Drive your REAL logged-in Chrome via the Apple Events JS bridge.",
        epilog="one IMPERATIVE step per goal (\"Click X\", \"Type Y into Z\"). "
               "Preflight with `realbrowse where`. Depth: see the module docstring.")
    ap.add_argument("goal", nargs="?", default="")
    ap.add_argument("--account", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--tab", type=int, default=0, help="current global tab index")
    ap.add_argument("--tab-id", type=int, default=0, help="stable Chrome tab ID; re-resolved before every step")
    ap.add_argument("--steps", type=int, default=8)
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument("rest", nargs="*", help="verb arguments: find <text> | click <ref> | fill <ref> <text> | navigate <url>")
    a = ap.parse_args()
    if a.goal == 'active':
        print(json.dumps(active_tab()));return 0
    if a.goal == 'focus':
        if not a.tab_id:ap.error('focus requires an observed --tab-id')
        print(json.dumps(focus_tab(a.tab_id)));return 0

    if a.goal == "judge-health":
        result = flash("Reply with only REALBROWSE_JUDGE_OK. Do not use tools.", 30)
        if "REALBROWSE_JUDGE_OK" not in result:
            sys.exit("selected judge failed exact health response")
        print("judge ok: configured Skycom route")
        sys.exit()

    # ── deterministic verbs: the model drives directly, no Laya, no judge, no cloud ──
    #    read  → numbered element table + visible text     find <text> → matching refs
    #    click <ref>     fill <ref> <text>     navigate <url>      (refs are per-read; re-read after each act)
    if a.goal in ("read", "find", "click", "fill", "navigate", "save-token", "native-click"):
        if not (a.tab_id or a.tab):
            sys.exit("deterministic verbs need --tab-id <id> (or --tab <index>); see: realbrowse where")
        vidx = (lambda: tab_index_by_id(a.tab_id)) if a.tab_id else (lambda: a.tab)
        origin = os.environ.get('SKYCOM_CHROME_ORIGIN')
        if origin:
            current_origin = run_js(vidx(), 'location.origin')
            if current_origin != origin:
                sys.exit('Assigned tab left the authorized origin; stopped before action.')
            if a.goal == 'navigate' and a.rest:
                from urllib.parse import urlsplit
                target = urlsplit(a.rest[0])
                if target.scheme + '://' + target.netloc != origin:
                    sys.exit('Navigation outside the authorized origin is blocked.')
        if a.goal == 'native-click':
            if not a.tab_id or len(a.rest)!=1 or not re.fullmatch(r'r\d+',a.rest[0]):
                sys.exit('native-click requires stable tab ID and one observed reference')
            print(native_click(a.tab_id, a.rest[0])); sys.exit()
        if a.goal == 'save-token':
            from skycom.token_store import save_from_tab
            if len(a.rest) != 1 or not re.fullmatch(r'r\d+', a.rest[0]):
                sys.exit('save-token requires one observed field reference')
            print(json.dumps(save_from_tab(vidx(), a.rest[0])))
            sys.exit()
        if a.goal in ('click', 'fill') and (not a.rest or not re.fullmatch(r'r\d+', a.rest[0])):
            raise ValueError('use an element reference from read/find, for example r7')
        if a.goal == "navigate":
            if not a.rest: sys.exit("navigate needs a URL")
            url = a.rest[0]
            navigate_id(a.tab_id or tabs()[a.tab - 1]['id'], url)
            wait_ready(vidx()); print("navigated", url); sys.exit()
        # Only discovery assigns references. Re-tagging before an action could
        # make the same r7 silently refer to a different element after a re-render.
        obs = observe(vidx()) if a.goal in ('read', 'find') else {}
        acts = obs.get("actions", [])
        if a.goal == "read":
            print("URL: %s\nTITLE: %s" % (obs.get("url", ""), obs.get("title", "")))
            for e in acts:
                lbl = (e.get("text") or "").replace("\n", " ")[:70]
                print("%-5s %-9s %s%s" % (e.get("node"), e.get("role") or e.get("tag"), lbl, (" [type=%s checked=%s]" % (e.get("type"), e.get("checked"))) if e.get("checked") is not None else ""))
            txt = (obs.get("text") or "").strip()
            if txt: print("--- TEXT ---\n" + txt[:3000])
            if auth_recovery_required(txt):
                print('ACCOUNT_RECOVERY_REQUIRED: site requires a password reset. Stop; owner action needed.')
                sys.exit(77)
            sys.exit()
        if a.goal == "find":
            needle = " ".join(a.rest).lower()
            hits = [e for e in acts if needle in ((e.get("text") or "") + " " + (e.get("role") or "")).lower()]
            if not hits: print("no match for %r among %d elements" % (needle, len(acts)))
            for e in hits[:25]:
                print("%-5s %-9s %s" % (e.get("node"), e.get("role") or e.get("tag"), (e.get("text") or "")[:70]))
            sys.exit()
        if a.goal == "click":
            if not a.rest: sys.exit("click needs a ref, e.g. r7")
            r = run_js(vidx(), CLICK_JS % a.rest[0]); print(r); sys.exit(0 if r == "CLICKED" or str(r).startswith("NAV ") else 5)
        if a.goal == "fill":
            if len(a.rest) < 2: sys.exit("fill needs <ref> <text>")
            r = run_js(vidx(), TYPE_JS % (a.rest[0], json.dumps(" ".join(a.rest[1:])))); print(r); sys.exit(0 if r == "TYPED" else 5)
    if a.goal == "tabs":
        for t in tabs(): print("tab-id", t["id"], "|", t["title"][:60], "|", t["url"].split("?")[0]);
        sys.exit()
    if a.goal in ("where", "windows"):
        # which Chrome windows can this tool actually drive? (AE JS is a per-profile toggle)
        for t in tabs():
            print('tab-id %s | %s | %s' % (t['id'], t['title'][:80], t['url'].split('?')[0]))
        sys.exit()
    if a.goal == "gmails":
        for idx, (acct, t) in gmails().items(): print("tab %d: %s | %s" % (idx, acct, t["title"][:50]))
        sys.exit()

    from skycom._vendor.laya_page import build_element_table, table_to_questions
    judge_config()  # Refuse an unset/disabled route before any page action.

    # Pick by stable ID when supplied; --url then navigates THAT tab, never a new one.
    if a.tab_id and (a.tab or a.account):
        sys.exit("--tab-id cannot be combined with --tab or --account")
    tab = tab_index_by_id(a.tab_id) if a.tab_id else a.tab
    def target_index():
        return tab_index_by_id(a.tab_id) if a.tab_id else tab
    if not tab and not a.url:
        if not a.account: sys.exit("give --account or --tab, or open a page with --url (see: realbrowse tabs)")
        for idx, (acct, _) in gmails().items():
            if acct.lower() == a.account.lower(): tab = idx; break
        if not tab: sys.exit("no logged-in tab for %s — open mail.google.com in that profile's window once (it is already logged in — one ⌘T + url, or let me open it: --url)" % a.account)

    goal = a.goal
    if a.url:
        if not a.tab_id:
            sys.exit('Navigation requires --tab-id from realbrowse tabs; never choose an implicit profile.')
        navigate_id(a.tab_id, a.url)
        wait_ready(target_index())
        if a.account:
            for idx, (acct, _) in gmails().items():
                if acct.lower() == a.account.lower(): tab = idx; break

    answer = ""
    acted = False   # has any click/type actually executed this run?
    read_mode = bool(READ_RE.match(goal))
    prev_sig = None
    no_progress = 0
    if read_mode:
        print("read-intent goal → refusing TYPE_TEXT; will extract from the live page")
    _agents = agent_chromes_running()
    if _agents:
        print("⚠️  agent Chrome(s) running: %s" % ", ".join(_agents))
        print("    Apple Events may bind to one of them (JS-OFF, logged out -> bot-checks).")
        print("    Fix: chrome-agent stop %s      preflight: realbrowse where" % " ".join(_agents))
    for n in range(1, a.steps + 1):
        obs = observe(target_index())
        table = build_element_table(obs)
        qs = table_to_questions(table, goal=goal)
        qs['operation']['criteria'] = {k:v for k,v in qs['operation']['criteria'].items() if k in SUPPORTED}
        lay = laya_decide(obs, {k: {"type": v["type"], "instructions": v["instructions"], "criteria": v["criteria"]} for k, v in qs.items()})
        op, p, el = decision_target(table, qs, lay)
        rows = table.by_index()
        ref = el.handle if el else None
        label = el.label if el else op
        print(" step %d: %s %r p=%.2f" % (n, op, label[:50], p))

        if (p < 0.5 or (op == "DONE" and not acted)) and not read_mode:
            # The redirect only supports clicks. Never silently reinterpret a
            # field or dropdown target as a clickable control.
            clickable = {k:r for k,r in rows.items() if 'CLICK' in r.operations and not r.disabled}
            listing = "\n".join("%s: %s [%s]" % (k, r.label[:60], r.role) for k,r in clickable.items())[:3000]
            v = flash("Goal: %r\nControls:\n%s\nWhich control next, or NONE if goal met? 'INDEX <number>' or 'NONE', plus reason." % (goal, listing), 70)
            print("   redirect ask:", v[:90])
            if v.upper().startswith("NONE"): break
            m = re.search(r"INDEX\s+\W?(\d+)", v.upper())
            if m:
                el = clickable.get(m.group(1))
                if not el:
                    raise ValueError('judge redirected to an unoffered click target')
                ref = el.handle; op = "CLICK"; label = el.label
            else:
                continue

        # The final target, including judge redirects, must pass the same gate.
        # A model's APPROVE text is not an operator's explicit opt-in.
        guard_target(el, a.allow_destructive)

        if read_mode and op == "TYPE_TEXT" :
            print("   read goal: refusing TYPE_TEXT (that reaches a search box, not the content)")
            op = "DONE"                      # fall through to extraction

        if op == "CLICK" and ref:
            r = run_js(target_index(), CLICK_JS % ref)
            if r == "GONE":                  # app re-rendered between observe and act
                obs_s = observe(target_index())
                matches = [e for e in build_element_table(obs_s).elements
                           if e.label == label and 'CLICK' in e.operations and not e.disabled]
                if len(matches) != 1:
                    raise ValueError('stale click target has no unique replacement; read again')
                m2 = matches[0]
                guard_target(m2, a.allow_destructive)
                if m2.handle:
                    print("   stale ref → re-mapped by unique label, retrying")
                    r = run_js(target_index(), CLICK_JS % m2.handle)
            if str(r) != "CLICKED" and not str(r).startswith("NAV "):
                raise ValueError('browser click was not executed: ' + str(r))
            acted = True
            print("   →", r)
        elif op == "TYPE_TEXT" and ref:
            txt = flash("Goal: %r. What exact text should be typed into the field? Reply TEXT: <the text> only." % goal, 40)
            m = re.search(r"TEXT:\s*(.+)", txt, re.S); text = m.group(1).strip() if m else ""
            r = run_js(target_index(), TYPE_JS % (ref, json.dumps(text)))
            if r != "TYPED":
                raise ValueError('browser fill was not executed: ' + str(r))
            acted = True
            print("   →", r, repr(text[:40]))
        elif op in ("SCROLL_DOWN", "SCROLL_UP"):
            r = run_js(target_index(), SCROLL_DOWN_JS if op == "SCROLL_DOWN" else SCROLL_UP_JS)
            acted = True
            print("   →", r)
        elif op.upper() == "DONE":
            v = flash("Goal: %r\nPage: %s | %s\nText: %s\nAnswer the goal from THIS page. "
                      "Reply exactly 'DONE | <answer>' (with the answer), or 'KEEP' if it is not visible here."
                      % (goal, obs.get("url", "")[:70], (obs.get("title") or "")[:50],
                         (obs.get("text") or "")[:2400]), 240)
            print("   extract:", v[:200])
            if v.upper().startswith("DONE"):
                answer = v; break
            break
        else:
            print("   (no action — waiting)"); time.sleep(0.25); continue
        wait_ready(target_index())
        obs2 = observe(target_index())
        # reload-on-no-progress: two steps with an identical DOM signature means we are acting
        # on a ghost view (hash navigation leaves the previous view mounted). reload() is the
        # only reliable reset.
        sig = run_js(target_index(), SIG_JS)
        no_progress = no_progress + 1 if sig == prev_sig else 0
        prev_sig = sig
        if no_progress >= 2:
            print("   no progress x%d → reloading tab to clear the ghost view" % no_progress)
            run_js(target_index(), "location.reload(); 'reloading'")
            time.sleep(2.5); wait_ready(target_index())
            prev_sig = None; no_progress = 0
            obs2 = observe(target_index())
        v = flash("Goal: %r\nPage now: %s | %s\nText: %s\nGoal COMPLETE? DONE or KEEP (+reason). If read/tell-me goal, put the answer after DONE | ."
                  % (goal, obs2.get("url", "")[:70], (obs2.get("title") or "")[:50], (obs2.get("text") or "")[:2200]), 260)
        if v.upper().startswith("DONE"):
            answer = v; print(" judge:", v[:180]); break
    # Resolve ONCE. This used to sit INSIDE the generator, so every tab re-ran an
    # osascript tab-index lookup just to print a debug line (16 tabs -> 16 spawns,
    # measured 5.5s -> 1.1s per invocation). Output is unchanged.
    _final_index = target_index()
    print("\nfinal tab state:", next((t for t in tabs() if t["index"] == _final_index), {}))
    if answer:
        print("\nANSWER:", answer)
        return 0
    return 1

if __name__ == "__main__":
    raise SystemExit(main())
