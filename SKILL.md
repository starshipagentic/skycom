---
name: skycom
description: Drive the user's Mac with a tiny LOCAL model — give skycom a plain-English task and it issues real tool lanes (native UI, unnamed controls, signed-in Chrome, PDF forms, Keychain secrets) one command at a time. Use when the user wants something done in a desktop app, a form filled, their real browser driven, a login completed, or asks about skycom's dashboard, local-model setup or health.
---
<!-- skycom skill. Code: ~/dev/skycom (live via ~/bin/skycom); EXP31 retains the original. -->

# skycom (mission control for a tiny local model that runs the Mac)

## The recipe (this checkout)

For a requested real Chrome profile, add `--chrome-profile` with the exact Profiles
menu label to `do --structured --chrome-tab ID`. Skycom verifies that tab's selected
profile and pins its window; resume repeats the profile check. A mismatch stops
the task. This verifies the browser profile label, not the signed-in website
account. `--profile` separately selects the controller model configuration.

For structured tasks, `--fallback-profile NAME` permits one explicitly configured
local alternate. The endpoint must be loopback or an SSH tunnel. Handoffs are
visible and journaled; original task authority and uncertain actions survive
resume. This is opt-in, not automatic leaderboard-based routing. Never report an
injected-primary-failure test as evidence that the primary naturally failed.

`--assessor-profile NAME` independently selects a local JSON completion reviewer.
It persists through controller handoffs and resume; the reviewer cannot dispatch
actions. Do not point it at a classification-only endpoint. Fixed `--expect` checks
remain authoritative and do not require model assessment.

For account/scope-sensitive structured tasks, use `--action-review-profile winnow`
with the tested local reviewer. It checks every proposed mutation before dispatch,
stops on deny/uncertain/invalid review, and rejects an allow decision if the page
changes while reviewing. Its original profile persists through handoff/resume.
One denial permits correction within the original task; a second denial on the
same state ends the task, including across resume. Uncertain/invalid review ends
the task immediately. A rejected action itself is never dispatched.
This opt-in semantic check adds latency and is not deterministic account proof;
completion review alone is too late to prevent a wrong-account action. Older runs
without this role do not acquire it automatically on resume.

`--visual-endpoint http://127.0.0.1:PORT` enables controller-selected visual clicks
in structured Playwright tasks with a prestarted specialist. It accepts only
loopback HTTP (SSH tunnels qualify), refuses redirects and image-mismatched
predictions, and rechecks screenshot freshness. This is experimental; development
coverage includes 13 visual cases repeated three times, with 39/39 passes in the
latest frozen run. See `diary/2026-10-11-visual-regression-matrix.md` for earlier
failures and limits; this is not the held-out admission suite. Chrome does not
support this option. The live browser session retains visual click receipts for
controller recovery; a missing or incomplete receipt leaves the action uncertain.

`~/bin/skycom` launches this checkout’s `.venv/bin/skycom`, with Winnow selected by `skycom default winnow`. Use `--profile NAME` for an override. `--menu` is the local HTML task runner; `--tui` is the retro terminal dashboard.

```bash
cd ~/dev/skycom
# Once on a new checkout, with Python 3.12+ and uv installed:
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e '.[browser,pdf,native]'
.venv/bin/python -m playwright install chromium
# Existing tested profile on this Mac (requires the Bertha server + SSH tunnel):
.venv/bin/skycom browser start
.venv/bin/skycom --profile winnow doctor --lane browser
.venv/bin/skycom browser navigate file:///absolute/path/to/your/fixture.html
.venv/bin/skycom --profile winnow do --expect /absolute/path/to/expect.json 'your task'
.venv/bin/skycom browser stop
```

For a new profile, use `--profile NAME configure --provider openai-local --model
MODEL --endpoint URL`; it verifies the route before saving. Ordinary Ollama users
can use `configure --provider ollama --model INSTALLED_MODEL` or guided `setup`.
Named profiles precede the command. The default shared configuration is unchanged.
See README's Winnow recovery commands for the tested server and tunnel.

Doctor first, with `--lane NAME` for the intended lane. Plain doctor verifies
controller inference only; even lane preflight does not prove the requested task.
Use an authorized observation and verify the actual saved outcome. `--expect` takes
owner-defined predicates, not a model-authored definition of success. Dashboard:
`.venv/bin/skycom --profile winnow` (t = task, r = refresh, q = quit).

## What it does per step

One shell command per turn, then it reads the output back: `RUN: <cmd>` → output → … → `DONE:
<answer>`. It is required to verify by reading back before it says DONE. Max 12 steps by default.

The structured Chrome lane additionally waits for the page to *settle* after a click/fill/select:
`Chrome.settle()` polls a DOM signature every 150 ms for up to 2 s and records `settled_ms` on the
result, so the next observation already shows the dialog or new control instead of the old page.

## The lanes it has (and which to ask for)

**Isolated web page → `skycom browser` (Playwright). Named native control → `ax`. Unnamed control → `dlaya`. Pixel-only → `axlocate` + `axmouse`. Browser is
its own lane (`realbrowse`).** Full reference: `docs/the-hands-five-tools.md` in this repo.

| ask for | when |
|---|---|
| `skycom browser` | fast isolated Chromium with named controls; no existing Chrome logins |
| `ax` | menus, keyboard, windows of a native app — anything addressable **by name** |
| `dlaya` | an on-screen control with no name; author `--criteria` or it will pick the wrong thing |
| `realbrowse` | the user's **real signed-in** Chrome; prefer `find`/`click`/`fill`/`navigate` over a freeform goal |
| `pdffill` / `pdfstamp` | run `pdffill fields <pdf>` first — empty means flat, so stamp instead of fill |
| `websecret` | to finish a login: `user` → `get` → `code` (2FA). Reads only; the owner stores |
| `axlocate --left/--right` | the clickable thing is usually *beside* the text you can read |

## Safety

`SAFETY` on (the default) is a confirm-gate over a short catastrophic list — `rm -rf /`, `mkfs`,
`dd of=/dev/…`, `diskutil erase`, `drop database`, `truncate table`, fork bombs, `shutdown`/`reboot`.
Everything else runs. With no tty the gate **blocks**. Do not advise turning it off, and do not
suggest routing around it.

## Gotchas worth knowing before you debug

- **Silent success is the default failure.** A tool call that returns "ok" has told you nothing. Prove the
  world changed - the dialog is present, the row is gone, the file exists, the project is on PyPI. A
  suspiciously stable timing is usually a stable no-op.
- **A web state change lands in ~250 ms, so never verify with a single read.** Poll a predicate, bounded:
  `for _ in range(15): if predicate(): break; sleep(0.2)`. The structured lane now does this in
  `Chrome.settle()` after click/fill/select/set_checked and reports `settled_ms`; a one-shot read after
  an action is what made the controller repeat itself until the step budget died.
- **Refs are renumbered every observation.** Never reuse a ref across observations, and never re-click
  a control because the first click "looked like nothing happened" - re-read instead.
- **Waiting from outside beats waiting inside.** In-process waits poll; anything slower than a couple of
  seconds gets a watcher (`tool.monitor` on a command, path, or child session), not a sleep loop.
- **Stale environment is the most common "bug".** Wrong tab, wrong Chrome profile, page mid-navigation,
  element not yet rendered. Read the state at the moment you need it; never trust a remembered id.

- **Slow does not mean "use a bigger model."** The measured cause of slow computer-use was *every
  step being an LLM turn* (157 s thinking vs 12 s tools). The fix is a cheaper decision, not a
  smarter one. Check which lane is being used before blaming the model.
- **"Slow cloud browser" was once a benchmark artifact**, not the design — a fallback judge pinned to
  cloud firing ~7× with a 45 s timeout. Check `judge` and `use_local` in the config first.
- **A terminal font is global.** skycom cannot style only its own tab. For the pixel font without
  touching other tabs: `skycom --atari`. The `FONT` tile only records a preference.
- **Config** is `~/.config/skycom/config.toml`, a `key = "value"` subset — editable in-panel.
- **Missing tools grey out** rather than crashing; `skycom doctor` names which.
- The core uses stdlib only; the browser/PDF extras deliberately add optional dependencies.

## Do not

- Do not propose running the loop as a **pi extension** — measured dead, see
  `diary/2026-09-28-dlaya-desktop-decisions.md`.
- Do not publish to PyPI, push to GitHub, or delete the EXP31 copy. All
  gated on the owner; see `CONTEXT.md`.

## New checkout capabilities (post-breakout)

- `./skycom do --model gemma4:e4b "task"`: choose an installed local model for one run.
- `./skycom browser start [--headed]`: start/reuse a detached optional Playwright session;
  `status` reports readiness and PID, `stop` closes it. Use `serve` for foreground logs.
  It has its own browser context;
  use its named-control commands for that context and `realbrowse` for signed-in Chrome.
- Browser actions require a separate `skycom browser read` before DONE is accepted.
- `--decision-endpoint URL` on `do` enables an experimental typed completion check.
  It is a model judgment, not independent proof. Never treat its confidence as calibrated.
- Default local inference context is 8192, configurable with `context_tokens`.
- Model/command errors and unfinished step budgets now exit nonzero. Doctor actually
  attempts generation and checks all nine tool names.
- See `docs/research/2026-10-10-models-and-execution.md` for raw development evidence and
  current runtime handles. Do not mistake historical timings for current capacity.
- Packaged `skycom tool realbrowse` uses Skycom's selected judge, including per-task
  overrides; the unchanged external helper can still default to Groq. Deterministic
  verbs require no model, localdecide, or EXP31 config. Freeform goals use the bundled table builder and need the Laya service. Read/find assigns refs; click/fill preserves them and
  reports a vanished target rather than silently re-numbering the page before acting.

- Packaged `ax` needs macOS permissions but no external executable. `mark` reports
  `selected` separately from `enabled`; a clickable unchecked menu item is not selected.
  Some toggles instead rename their labels: verify with `menu`. Only observations retry
  transient invalid-index errors; actions never repeat automatically.

- `websecret` is packaged and still uses the existing Keychain services. `user` returns
  the stored login comment (or alias); `has` and `list` never fetch password values.
  SKYCOM_KEYCHAIN selects an explicit Keychain file; no default/search-list edits occur.
  Use only credentials authorized for the current task; setup commands remain the owner's.

- `axmouse` is packaged with skycom[native] (macOS/Python 3.10+). Prefer named controls
  when available. Its zero exit proves event posting, not the requested app outcome.
  Read back after actions. Manual down/up must be paired; forced termination can
  prevent automatic cleanup even though Python errors release click/drag buttons.

- Packaged axlocate captures the main display, or --region X Y W H within it. It returns
  screen points, not Retina pixels. Multiple matching lines return exit 2 and no point;
  use --all, --exact, or a smaller region. Never reinterpret that failure as coordinates.

- `dlaya` is packaged with skycom[native]. Exact app names or --pid avoid ambiguous
  processes. Destructive-label guards are on by default. Exit 0 reports an action
  and state change, not goal completion; independently inspect the result.

- Use `doctor --lane NAME` for packaged-lane prerequisites. A missing service, dependency,
  permission, or unverified Apple Events grant returns nonzero even if inference works.
  It never prompts for permissions or starts services. Plain doctor success proves only
  controller response, not usable tools. Follow preflights with an authorized observation.

- For repeatable workflows, supply owner-authored `do --expect FILE` checks. Browser
  checks pin the URL and a unique visible result element; PDF checks read the named
  saved file. Prefer saved confirmation over editable values. Expectations freeze at
  task start; failures block DONE and request correction. Passing proves the specified
  predicates only, not unlisted requirements or independent backend persistence.

- Playwright popups: `browser tabs` lists session-stable IDs, title, URL and active flag;
  `browser tab ID` selects one. New tabs never silently take over. Read after selection.
  A closed ID fails and is never reused; list again for asynchronously opened tabs.
  One-name click accepts a unique button or link, rejecting ambiguous matches.
  Start tasks on existing pages with an explicit current-page/read-first instruction:
  Winnow has been observed inventing a URL despite the general prompt prohibition.

- A browser `--expect` contract now supplies an initial real page observation before
  the first model turn. No extra current-page wording was needed in the verified popup
  rerun. Tasks without such a browser contract still do not receive that observation;
  make their starting context explicit. This is grounding, not navigation enforcement.

- Long pages: browser responses include `snapshot_chars` and `next_offset`. Continue
  with `browser read OFFSET` until next_offset is null when the needed content is
  beyond the first chunk. Offsets are character positions in the current snapshot,
  not DOM IDs; page changes can shift them. Plain successful offset reads count as
  separate readback, but do not prove content outside the requested chunk.

## Restricted signed-in Chrome tasks

Use `realbrowse tabs` to select the actual stable tab ID, then run:

```sh
.venv/bin/skycom --profile winnow do --chrome-tab TAB_ID \
  --secret-path ~/.config/skycom/secrets/huggingface-token 'your authorized task'
```

This mode accepts only validated `realbrowse` commands for the assigned tab and
initial HTTPS origin. Shell/native-settings commands are rejected. It is a narrow
command boundary, not a general browser security sandbox. The ordinary unrestricted
`do` mode still has arbitrary shell access.

JXA now reaches the installed Chrome where name-based AppleScript reached a second
Chrome instance. Never infer a missing permission in Travis from another instance.
The page reader omits input values; autofill status is boolean. Saved autofill may
need `native-click REF`, which uses unique OCR text after checking the assigned tab
is foreground. It does not prove login: read back. Known forced-password-reset
messages stop scoped runs immediately. A third identical action is blocked.

`save-token REF` transfers a Hugging Face token directly from the selected field to
the owner-specified unused file, verifies legacy write access or fine-grained
owner-repository read/write permissions via whoami-v2, and writes mode 600 in a
mode-700 directory. It does not print the token. The October 11 token was created by
Skycom/Winnow and saved through Skycom with operator assistance; do not claim an
autonomous full production pass. See the token-delivery diary.

## Opt-in structured controller

`skycom do --structured --chrome-tab ID 'TASK'` takes plain English, builds its own
checklist, and executes structured actions with automatic readback. No task contract
or additional approval prompt is required. Use this checkout's `.venv/bin/skycom`.
`skycom task show ID` displays progress; `skycom task resume ID` resumes with the
stored model route and target. Never substitute another profile/tab during resume.
Optional `--expect` now accepts `kind: chrome`, `tab_id`, exact `url`, `selector`,
and one text/value/checked predicate. Fixed checks end a successful run automatically;
without them, completion remains labeled model-interpreted observed evidence.
Controller decisions are attributed to Skycom/model; invoking and resuming it is the
assistant/operator's action. Preserve that distinction in the play-by-play.

## Model storage

Run `skycom storage status` and `inventory` on the storage host before model work.
Bertha's archive is `/Volumes/TM-ML-WORLD/ML-World/models/skycom`; T7 is the active tier.
`archive NAME` copies an existing active model and verifies destination bytes; `restore
ASSET_ID --name NAME` restores a verified archive. Neither removes original models.
`admit TIER --peak-bytes N` checks current capacity but does not reserve it for another
program. The repository benchmark download scripts now call this manager; copies of older scripts
and arbitrary runtime/conversion cache placement remain outside it.

Use `storage run NAME -- COMMAND...` for foreground consumers of managed model copies.
Use `storage prune NAME` only for restored copies: it rejects an active lease or missing
verified archive and preserves unmanaged originals. Every consumer must cooperate with
the lease; this is not detection of arbitrary processes reading model files.

For new public pinned assets, use `storage fetch NAME --manifest source.json`; its
source manifest declares revision, file paths, HTTPS URLs, exact sizes and upstream
hashes. It downloads without SDK caches under the configured fast-store reserves.
It does not manage arbitrary conversion processes or external copies of old downloaders.

## Structured isolated Playwright

Use `do --structured --browser-tab ID` after `browser start`, `navigate`, and `tabs`.
It shares durable checklist/action/readback recovery with structured Chrome. The run
is bound to the browser session, socket, tab and origin; a replacement session cannot
resume an old run. Use `kind: browser` fixed checks without a tab ID. This isolated
lane shares no Chrome logins and does not support `save_token`.

### Existing-session-only handoff

`huggingface-login-handoff-v1` version 2 accepts `--existing-only` (typed route binding: `existing_only: true`). It stops if the bound account is not already signed in, without selecting saved credentials or submitting login. Default handoff still permits a saved-login attempt. Qualification currently supports only the existing-only contract; never use that admission as proof of fresh authentication. Qualification performs three independently checked live handoffs and closes its own retained test tabs afterward; ordinary execution leaves the verified tab open.

The CLI now preserves handoff profile/account/policy for `qualify`, `status`, `promote`, and explicit foreground `maintain`. Example: `.venv/bin/skycom procedure maintain --allow huggingface-login-handoff-v1 --profile-label 'Travis' --account 'ACCOUNT EMAIL' --existing-only`. Maintenance requalifies changed/aged source, retains current admission without repeating UI work, and does not automatically promote. Scheduled maintenance remains separately scoped; this command does not change its configuration.

Login procedure routing now classifies the requested outcome before final procedure selection. The finite outcomes distinguish existing-only reuse, a usable session, disposable saved-login testing, explicitly fresh retained login, and unsupported/no-action requests. Code filters the catalog against the bound existing-only policy; the model still must match profile/account/site in final selection. Do not select a router solely from UI-control benchmark speed: stock Gemma E4B passed the everyday workflow battery but failed identity/surface mismatches in the separate login-routing challenge. These model decisions do not create authority or establish general planning reliability.
