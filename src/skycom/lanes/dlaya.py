#!/usr/bin/env python3
"""dlaya — local model decision control of native macOS apps.

Default: use the invoking Skycom model configuration, or the selected default
profile when run directly. This is constrained JSON generation, not JEV scoring.
An unavailable configured model is an error, never a silent switch to Laya.

HOW: AX tree -> observed action choices -> local model selection -> AX action -> readback.

  dlaya "Clear the display" --app Calculator
  dlaya "Click the digit 7" --app Calculator --criteria "the numeric keypad digit, NOT a bit toggle"
  dlaya "Turn on Light appearance" --app "System Settings" --steps 6
  dlaya "..." --dry            # decide only, DO NOT act (see what it would click)
  dlaya "..." --json           # machine-readable trace
  dlaya "..." --decision-backend systemone  # explicitly use the legacy Laya service
  dlaya "..." --decision-backend jev --decision-endpoint URL --decision-model MODEL

GUARDS (on by default; these are not optional in practice — a lab run picked "Force Quit Calculator"
at p=0.61 for "clear the display"):
  * the menu bar is excluded from the table (that is where Force Quit lives)
  * destructive labels (quit/delete/remove/erase/shut down/sign out/uninstall/close window)
    are REFUSED unless --allow-destructive
  * every action re-observes and reports whether anything changed

Exit codes: 0 acted+state changed (or successful dry decision) · 3 no supported decision
4 refused (guard) · 5 no change detected. State change does not prove the goal is met.

Uses a bundled table builder; no Laya checkout needed. Backend/model identity
is reported. Generative decisions have no calibrated confidence score.
--pid selects an exact running app process when --app would be ambiguous.
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request, math

import ApplicationServices as AS
from skycom._vendor.laya_page import build_element_table, table_to_questions

DECIDE_URL = os.environ.get("DLAYA_DECIDE_URL", "http://127.0.0.1:8020/v1/systemone")

# Menu bar is where "Force Quit <app>" lives — never offer it to the decider.
SKIP_SUBTREES = {"AXMenuBar", "AXMenu", "AXMenuBarItem"}
INTERACTIVE = {"AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXTextField",
               "AXTextArea", "AXLink", "AXMenuItem", "AXMenuButton", "AXSlider", "AXComboBox",
               "AXSearchField", "AXDisclosureTriangle", "AXIncrementor", "AXCell"}
FILL_ROLES = {"AXTextField", "AXTextArea", "AXSearchField", "AXComboBox"}
DESTRUCTIVE = re.compile(
    r"(?i)\b(quit|force quit|delete|remove|erase|trash|uninstall|shut ?down|restart|log ?out|"
    r"sign ?out|empty|reset|format|disconnect|eject|move to trash|close window)\b")


def attr(el, name):
    err, val = AS.AXUIElementCopyAttributeValue(el, name, None)
    return val if err == 0 else None


def app_pid(name):
    from AppKit import NSWorkspace
    matches = [int(app.processIdentifier()) for app in NSWorkspace.sharedWorkspace().runningApplications()
               if app.localizedName() == name]
    if len(matches) > 1:
        raise ValueError('multiple apps have that name; select the intended --pid')
    return matches[0] if matches else None


def enumerate_app(pid, max_nodes=4000, max_depth=40):
    """Return (actions, handle->AXUIElement). Window-only; menu bar skipped."""
    root = AS.AXUIElementCreateApplication(pid)
    actions, handles, queue, seen = [], {}, [(root, 0)], 0
    while queue and seen < max_nodes:
        el, depth = queue.pop(0)
        seen += 1
        role = attr(el, "AXRole") or ""
        title = attr(el, "AXTitle") or ""
        desc = attr(el, "AXDescription") or ""
        value = attr(el, "AXValue")
        label = (title or desc or (value if isinstance(value, str) else "") or "").strip()[:80]
        if role in INTERACTIVE and label and attr(el, 'AXEnabled') is not False:
            handle = f"e{len(actions)}"
            actions.append({"node": handle, "kind": "fill" if role in FILL_ROLES else "click",
                            "role": role, "label": label, "value": str(value) if value is not None else '',
                            "index": str(len(actions) + 1)})
            handles[handle] = el
        if depth < max_depth:
            for ch in (attr(el, "AXChildren") or []):
                if attr(ch, "AXRole") in SKIP_SUBTREES:
                    continue
                queue.append((ch, depth + 1))
    return actions, handles


def decide(actions, goal, criteria=None, *, backend='systemone', endpoint=None, model=None):
    """Ask Laya which element to act on. Returns (op, confidence, row, element)."""
    table = build_element_table({"actions": actions})
    if backend == 'configured':
        from skycom.native_json_decision import configuration,choose
        started=time.monotonic()
        choice,row=choose(table,goal,criteria,configuration(endpoint,model))
        return choice.split(':',1)[0],None,row,(time.monotonic()-started)*1000
    if backend == 'jev':
        from skycom.native_decision import choose
        started = time.monotonic()
        (choice, probability), _ = choose(endpoint, actions, goal, criteria, model=model)
        op, _, handle = choice.partition(':')
        row = next((r for r in table.elements if r.handle == handle), None) if handle else None
        if handle and (row is None or op not in row.operations):
            raise ValueError('JEV target does not support the selected operation')
        return op, probability, row, (time.monotonic()-started)*1000
    if backend != 'systemone':
        raise ValueError('unknown native decision backend')
    qs = table_to_questions(table, goal=goal)
    # This executor only implements AXPress and AXValue. Do not offer scrolling
    # or SELECT merely because the browser-oriented table builder knows them.
    qs['operation']['criteria'] = {k: v for k, v in qs['operation']['criteria'].items()
                                   if k in ('CLICK', 'TYPE_TEXT', 'WAIT', 'DONE', 'BLOCKED')}
    payload = {k: {"type": v["type"], "instructions": v["instructions"], "criteria": v["criteria"]}
               for k, v in qs.items()}
    if criteria:                      # the LLM's lever: append authored guidance to the shared rules
        for q in payload.values():
            ins = q.get("instructions")
            if isinstance(ins, dict) and isinstance(ins.get("rules"), list):
                ins["rules"].append(f"USER CRITERIA (obey): {criteria}")
            elif isinstance(ins, dict):
                ins["criteria_note"] = criteria
    body = {"state": {"actions": actions}, "model": model or "laya", "questions": payload}
    req = urllib.request.Request(endpoint or DECIDE_URL, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    ans = json.load(urllib.request.urlopen(req, timeout=30)).get("answers", {})
    ms = (time.time() - t0) * 1000
    op = ans.get("operation", {}).get("choice")
    if op not in qs['operation']['criteria']:
        raise ValueError('decision returned an unoffered operation')
    conf = ans.get("operation", {}).get("confidence", 0.0)
    if isinstance(conf, bool) or not isinstance(conf, (int, float)) or not math.isfinite(conf) or not 0 <= conf <= 1:
        raise ValueError('decision returned invalid confidence')
    ref = ans.get((op or "").lower() + "_target", {}).get("choice")
    by_index = {e.index: e for e in table.elements}
    row = by_index.get(str(ref))
    if op in ('CLICK', 'TYPE_TEXT'):
        if str(ref) not in qs[op.lower() + '_target']['criteria'] or row is None or op not in row.operations:
            raise ValueError('decision target does not support the selected operation')
    else:
        row = None
    return op, conf, row, ms


def act(el, fill_text=None):
    if fill_text is not None:
        return AS.AXUIElementSetAttributeValue(el, "AXValue", fill_text) == 0
    err = AS.AXUIElementPerformAction(el, "AXPress")
    if err != 0:
        err = AS.AXUIElementPerformAction(el, "AXConfirm")
    return err == 0


def signature(pid):
    """A change signal that can see custom-drawn displays: interactive labels PLUS every
    AXStaticText value (Calculator's display is a static text — there is no other readout)."""
    root = AS.AXUIElementCreateApplication(pid)
    sig, queue, seen = set(), [root], 0
    while queue and seen < 4000:
        el = queue.pop(0); seen += 1
        role = attr(el, "AXRole") or ""
        v = attr(el, "AXValue")
        if role == "AXStaticText" and isinstance(v, str) and v.strip():
            sig.add("T:" + v.strip()[:30])
        elif role in INTERACTIVE:
            t = (attr(el, "AXTitle") or attr(el, "AXDescription") or "")
            if t: sig.add(f"{role}:{str(t)}:{v}:selected={attr(el,'AXSelected')}")
        for ch in (attr(el, "AXChildren") or []):
            queue.append(ch)
    return frozenset(sig)


def main():
    if any(x in ("-h", "--help") for x in sys.argv[1:]):
        print(__doc__); sys.exit(0)
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument("goal", nargs="?")
    ap.add_argument("--app")
    ap.add_argument('--pid', type=int)
    ap.add_argument("--criteria", default="")
    ap.add_argument("--text", default=None, help="text to enter when the decision is TYPE_TEXT (empty string clears)")
    ap.add_argument("--steps", type=int, default=1)
    ap.add_argument("--dry", action="store_true", help="decide but do not act")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument('--decision-backend', choices=['configured','systemone','jev'], default='configured')
    ap.add_argument('--decision-endpoint', help='JEV base URL or SystemOne full request URL')
    ap.add_argument('--decision-model', help='Explicit served model identity for JEV')
    ap.add_argument("-h", "--help", action="help")
    a = ap.parse_args()
    if a.decision_backend=='configured':
        from skycom.native_json_decision import configuration
        effective=configuration(a.decision_endpoint,a.decision_model)
        a.decision_endpoint=effective['compute_endpoint'];a.decision_model=effective['compute_model']
    if a.decision_backend == 'jev' and not (a.decision_endpoint and a.decision_model):
        ap.error('JEV requires --decision-endpoint and --decision-model')
    if not a.goal or not (a.app or a.pid):
        print(__doc__); sys.exit(2)
    if a.steps < 1 or a.steps > 50:
        ap.error('--steps must be between 1 and 50')
    if not AS.AXIsProcessTrusted():
        raise RuntimeError('Accessibility permission is missing for the host terminal/app')

    pid = a.pid or app_pid(a.app)
    from AppKit import NSRunningApplication
    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid) if pid else None
    if app is None or (a.app and app.localizedName() != a.app):
        raise ValueError('requested app/PID is not running or does not match')
    if not pid:
        print(f"dlaya: app not running: {a.app}"); sys.exit(3)

    trace = {"app": a.app, "pid": pid, "goal": a.goal, 'decision_backend':a.decision_backend,
             'decision_model':a.decision_model or 'laya', 'decision_endpoint':a.decision_endpoint or DECIDE_URL, "steps": []}
    if not a.json:
        print('Native decision: '+trace['decision_backend']+' · '+trace['decision_model'])
    for n in range(1, a.steps + 1):
        actions, handles = enumerate_app(pid)
        if not actions:
            print(f"dlaya: no interactive elements found in {a.app}"); sys.exit(3)
        op, conf, row, ms = decide(actions, a.goal, a.criteria or None,
                                 backend=a.decision_backend, endpoint=a.decision_endpoint, model=a.decision_model)
        label = row.label if row else "-"
        confidence=f'{conf:.2f}' if conf is not None else 'not scored'
        step = {"n": n, "op": op, "p": conf, "label": label, "ms": round(ms)}
        if DESTRUCTIVE.search(label) and not a.allow_destructive:
            step["refused"] = "destructive label"
            trace["steps"].append(step)
            print(f"REFUSED (destructive): {label!r} — pass --allow-destructive if you mean it")
            print(json.dumps(trace) if a.json else "", end="")
            sys.exit(4)
        if a.dry or not row:
            step["acted"] = False
            trace["steps"].append(step)
            print(f"would {op} {label!r}  (p={confidence}, {ms:.0f}ms, {len(actions)} candidates)")
            if a.json:
                print(json.dumps(trace))
            sys.exit(0 if a.dry else 3)
        is_fill = op == 'TYPE_TEXT'
        if is_fill and a.text is None:
            step["acted"] = False
            trace["steps"].append(step)
            print(f"needs --text: Laya chose TYPE_TEXT on {label!r}")
            sys.exit(5)
        before = signature(pid)
        if app.isTerminated() or attr(handles[row.handle], 'AXEnabled') is False:
            raise RuntimeError('target app exited or control became disabled')
        ok = act(handles[row.handle], fill_text=a.text if is_fill else None)
        deadline=time.monotonic()+2
        changed=False
        while time.monotonic()<deadline:
            if signature(pid)!=before:
                changed=True;break
            time.sleep(.1)
        step.update({"acted": ok, "changed": changed})
        trace["steps"].append(step)
        print(f"{'acted' if ok else 'FAILED'}: {op} {label!r}  (p={confidence}, {ms:.0f}ms, "
              f"{'state changed' if changed else 'no change detected'})")

    if a.json:
        print(json.dumps(trace, indent=2))
    last = trace["steps"][-1] if trace["steps"] else {}
    sys.exit(0 if last.get("acted") and last.get("changed") else 5)


if __name__ == "__main__":
    main()
