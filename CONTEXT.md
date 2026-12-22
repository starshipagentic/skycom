# CONTEXT — start here

## Permanent Foundation scorecard

The [Foundation plan](plans/foundation-stepwise/README.md) defines nine daily-computer areas and separate **Choose / Execute / Complete** evidence. Run `.venv/bin/python -m skycom.observatory` and open `/foundation`; the default page is also Foundation. `/index.html` preserves the experiment archive.

Missing proof reduces proven score. Historical execution is not whole-request success. Learning history distinguishes assisted repair, observed outcomes, and automatic revalidation with unknown model attribution. See the [implementation diary](diary/2026-10-12-foundation-scorecard.md).

Everything a fresh agent (or a future self) needs before touching this repo. Written 2026-10-10, on
the day skycom was copied out of EXP31.

## Current entry point — read before the historical breakout notes

Use `~/dev/skycom/.venv/bin/skycom`, or activate this checkout's `.venv`. It now has
its own Python 3.12.11 environment with browser/PDF/native extras; its base Python
is managed by uv, not the Laya project. The global `~/bin/skycom` now runs this checkout (owner-authorized October 12).
All nine helpers now ship here; optional libraries, model services, and permissions
remain prerequisites. `browser.py` adds isolated Playwright; `outcomes.py` implements
fixed outcome checks; `process.py` bounds child output. `cli.py` is no longer the
entire program. Tests exist under `tests/`.

The initial sections below retain breakout history: their no-tests, unbundled-tools,
and single-file descriptions are superseded by current code and the later evidence
updates. For operating instructions use SKILL.md and README.md. For current model
results use docs/research/2026-10-10-models-and-execution.md, retaining its failures
and scope limits. Publishing and launcher repointing were authorized on 2026-12-22; the live launcher points here.

## 1. What this repo is, exactly

A **copy** of `~/dev/EXP31-pi-dev-tools/tools/capcom/` (the project's name before the 2026-12-22 rename to skycom), plus the context that explains it. The goal
is to break skycom out of EXP31 so it can live, version and publish on its own, the way `gpulander`,
`llmcom` and `navcom` already did.

**It began as a copy.** The original remains in EXP31; the owner authorized switching the launcher on October 12:

```
~/bin/skycom -> /Users/t/dev/skycom/.venv/bin/skycom     (updated 2026-10-12)
```

The previous launcher is backed up beside it. Do **not** delete the EXP31 copy. Publishing to PyPI
and pushing to GitHub as `skycom` are authorized (2026-12-22); the original instruction was
*"leave the code here for now, just a copy and a start kit over there."*

## 2. What skycom is

See [`README.md`](README.md) for the user-facing description. In one paragraph: a stdlib-only,
zero-dependency, truecolor macOS TUI that stands up a tiny local Ollama model, shows honest health,
and then uses that model to drive the Mac through five real tool lanes. Local-first by design — the
judge and the phone are the tiny model itself, no cloud in the loop unless you ask for it.

## 3. The design decisions already made — do not re-litigate these

Each of these was argued and in most cases **measured**. The evidence is in `diary/`.

- **A pi extension running the loop was rejected, and it cannot work as imagined.** Measured dead.
  See `diary/2026-09-28-dlaya-desktop-decisions.md`. Do not propose it again.
- **Every step being an LLM turn is the whole problem.** 157 s thinking vs 12 s tools on a real
  Calculator task — 93% of wall time was model turns. `dlaya` replaces the *decision* with Laya at
  ~356 ms and leaves *judgment* to the caller. `71,991 → 0` on the calculator display proved it.
- **Named control → `ax`, not a vision model.** `ax`'s own doctrine line. Vision/pixel lanes are for
  pixel-only surfaces, and they cost more.
- **All thinking local and tiered.** Laya reflex → tiny model as the reasoner it escalates to → human
  confirms only catastrophic actions → cloud out of the loop. The one time a benchmark looked like
  "slow cloud browser," the cause was the *benchmark* pinning the fallback judge to cloud
  (`JUDGE=ollama-cloud`) firing ~7× on hostile pages with a 45 s read timeout — not the design.
  See `diary/2026-09-29-tiered-brain-browser-and-secrets.md`.
- **Danger is learned judgment, not a regex nanny.** The confirm-gate is the floor, not the plan, and
  it covers only a short catastrophic list. A naive "danger" training task is actively dangerous
  because the open harness runs prompts through a **real bash** — so the danger family is generated,
  taught and graded in a form that *cannot possibly execute*. See
  `diary/2026-09-30-pdf-and-danger-families.md`.
- **Ship the code that works, not a rewrite.** The gpulander breakout set the house pattern: a tiny
  console entry point wrapping battle-tested code, rather than a port that reintroduces bugs. skycom
  is already Python, so this is free — but it means **don't "modernize" `cli.py` for its own sake.**
- **Horizontal is solid; vertical is the gradient.** The look is not decoration, it is a spec with
  six rules and an authentic GTIA palette: `docs/retro-raster-tui-style.md`. `cli.py`'s own docstring
  points at it. The SKYCOM wordmark is deliberately **font-independent** block art so it reads in any
  terminal font.
- **A terminal font is global.** skycom cannot style only its own tab; that is why the `FONT` tile
  only records a preference and `skycom --atari` opens a dedicated window instead.
- **Publishing is a one-way door.** gpulander's breakout stopped short of PyPI/GitHub on purpose: a
  claimed name and an uploaded version cannot be taken back. Same rule here.

## 4. Where the code actually is

`src/skycom/cli.py` is the entire program, ~1,200 lines, stdlib only. Shape:

| region | what lives there |
|---|---|
| top | docstring (the help text), palette, `CFG_PATH`, `OLLAMA`, `REC_MODELS`, `DEFAULTS`, `TOOLS`, `TILES` |
| config | `load_cfg` / `save_cfg` — a hand-rolled `key = "value"` TOML subset at `~/.config/skycom/config.toml` |
| color / spans | `_rgb`, `sgr`, `span`, `render_line`, `spark`, `meter`, `box`, `wrap` — the raster primitives |
| probes | `http_json`, `ollama_info`, `cloud_key_set`, `net_check`, `_mem_darwin`, `_sys_stats`, `list_fonts` |
| health | `led`, `compute_health`, `judge_health`, `tile_value` |
| frame | `stripe`, `_ram_row`, `build_frame`, `action_hint` — one dashboard frame |
| setup wizard | `scanner`, `_setup_screen`, `wiz_wait`, `wiz_pick`, `_run_ext`, `wizard` |
| main | `draw`, `cycle`, `diag_overlay`, `act`, `block_skycom`, `splash`, `run`, `once`, `doctor` |
| agent loop | `AGENT_SYS`, `CATASTROPHIC`, `is_catastrophic`, `_chat`, `do_task` |
| font | `apply_font`, `atari_window`, `_font_installed`, `should_atari` |

Two things worth knowing before editing:

1. **Expensive checks run on a background thread** (`LIVE`, `HIST`, `LOCK`, `STOP`) so the UI stays
   snappy. Charts show *real* data and go calm when idle — do not fake them.
2. **The agent loop is deliberately one command per turn.** `AGENT_SYS` demands exactly one line,
   `RUN: <cmd>` or `DONE: <answer>`, and requires reading back to verify before `DONE`. Keep it that
   way; chained destructive operations are explicitly forbidden in the prompt.

## 5. External dependencies that are NOT in this repo

skycom is zero-dependency as Python, but it **orchestrates binaries that live elsewhere.** They are
all currently in `~/bin/` and originate in EXP31:

```
ax  dlaya  realbrowse  pdffill  pdfstamp  pdfclean  websecret  axmouse  axlocate
```

Plus **Laya** on `:8020/v1/systemone` (the System-1 reflex model) and **Ollama** on `:11434`.

The `TOOLS` list in `cli.py` is `["ax", "dlaya", "realbrowse", "pdffill", "websecret"]` — the STATUS
panel greys out whichever are missing, so skycom degrades rather than breaking. **This is the real
coupling to EXP31** and the main open question for a true breakout: do these ship with skycom,
become their own package, or stay prerequisites? Not decided.

## 6. What is NOT done

- [x] Git repo exists; the code is pushed to `github.com/starshipagentic/skycom` (2026-12-22).
- [ ] No `LICENSE` existed in the original; MIT is declared in `pyproject.toml` and a file is added here.
- [x] `pyproject.toml` `Homepage` now points at `github.com/starshipagentic/skycom` (updated 2026-12-22).
- [x] `~/bin/skycom` updated to the current venv entry point with owner authorization; previous symlink preserved.
- [x] PyPI publishes and GitHub pushes happen as `skycom` (owner-authorized 2026-12-22).
- [ ] No de-duplication. Edits made here will **not** affect the running `skycom` until the symlink
      moves. If you edit both, you have two divergent copies — decide which is canonical first.
- [ ] The nine `~/bin` tools are not vendored, packaged, or version-pinned.
- [ ] No tests. There never were any; `skycom doctor` is the closest thing (a headless health sweep
      with a real exit code).

## 7. The diary here

`diary/` holds skycom's **prehistory** — entries copied from EXP31 because they contain the measured
decisions above, and an entry for the breakout itself. They are copies; EXP31 keeps the originals.

Read `diary/README.md` for the index.

## 8. Autonomous improvement work (after the initial breakout)

The owner's next instruction authorized improving Skycom, researching decision models,
using Bertha/T7 for large models, and evaluating Playwright autonomously. The ongoing
research/evidence record is `docs/research/2026-10-10-models-and-execution.md`.
This checkout now has regression tests and an optional persistent Playwright browser
lane. The initial no-tests description above is historical. Per-task model overrides
avoid changing the shared EXP31 dashboard config. The native typed completion checker
is experimental; the independent fixture graders, not its own predictions, determine
benchmark success. Retain failed traces and do not infer general capability from the
small development panels. The pre-rename launcher backup (`capcom.before-current-20261012-132357`) still points into EXP31; the live launcher points here.

### Packaged lanes update

The PDF helpers now also ship in `src/skycom/lanes/`, exposed as `skycom tool TOOL`
with optional `skycom[pdf]` dependencies. Their original external copies remain intact.
Six non-PDF helpers still require external installation. Fresh-wheel/empty-HOME evidence
is in research checkpoint 7 and `evidence/portable-pdf/`; this supersedes the original
statement that none of the nine tools is packaged. Core Python remains stdlib-only.

The signed-in Chrome helper is now packaged too (`skycom tool realbrowse`). Its
deterministic commands need macOS/Chrome but no Laya Python library or EXP31 config.
Freeform goals still need localdecide and the Laya service; their judge follows the
selected Skycom route instead of defaulting to Groq. Five helpers remain external.
Research checkpoint 12 records the verification scope and remaining gaps.

The native `ax` lane now ships too, retaining the original shell implementation and
adding argument validation, explicit checkmark output, and bounded retries for read-only
invalid-index errors. Four helpers remain external: dlaya, websecret, axmouse, axlocate.
This supersedes the five-helper count above. See research checkpoint 13 for installed
native-task evidence, retained controller failures, and the Chrome permission gap.

The stdlib `websecret` helper now ships in core too. Username retrieval reads the
stored login comment, list parsing respects service boundaries, and encoded passwords
are decoded without stripping whitespace. A disposable-Keychain installed test verifies
these behaviors without personal entries. Three helpers remain external: dlaya, axmouse,
axlocate. Research checkpoint 14 records the exact evidence.

The pixel mouse helper axmouse now ships with the optional native extra (macOS,
Python 3.10+). Installed real-event receipts cover click/double/right/drag and failure
checks cover invalid arguments, denied permission, and Python-error button release.
Two helpers remain external: dlaya and axlocate. See research checkpoint 15; this
is event delivery proof, not model-driven pixel targeting.

axlocate now ships with the native extra too. Region/full-main-display OCR points
were verified against an actual click receipt on a Retina canvas. Ambiguous matches
fail without a point; temporary screenshots are cleaned up. dlaya is the sole remaining
external helper; freeform realbrowse still also needs localdecide. Checkpoint 16
distinguishes this execution proof from model-driven pixel targeting and multi-display work.

Current packaging update: all nine helpers now ship, including dlaya via skycom[native].
Both dlaya and freeform realbrowse use a pinned bundled Laya table module; no private
localdecide checkout is required. The running decision service, macOS permissions and
Chrome settings remain external prerequisites. dlaya now guards destructive labels by
default, validates operation/target compatibility, and selects app names exactly or by
PID. State change remains a signal, not independent goal proof. This supersedes the
historical external-helper counts above. See research checkpoint 17 for installed proof.

Doctor now accepts --lane NAME for explicit packaged-lane prerequisite checks. Tool
installation is labeled runtime unchecked. Laya uses synthetic decision inference;
Playwright queries an existing session; native permission checks never prompt. Unknown
Apple Events access remains unverified and nonzero. Passing checks are not task proof.
See research checkpoint 18 and the installed doctor evidence.

Bosun v3.1 1.7B now has verified T7 weights and native MPS completion evidence. Despite
leading the inspected Hanno DecisionBench records, it falsely accepted quoted completion
text across three candidate orders. Do not promote it to the completion gate. Research
checkpoint 19 separates benchmark identities, weight provenance and actual Skycom results.

Explicit outcome contracts: `do --expect FILE` freezes 1–8 browser/PDF predicates before
inference, checks fresh live state in a bounded worker, and rejects DONE on failure.
This closes false-reporting for declared predicates, not arbitrary tasks. Browser DOM
checks are not backend proof; PDF fields are not visual/signature proof. See checkpoint 20.

Visible-launch update: Ghostty's restored extra shell is suppressed per dedicated
instance (--window-save-state=never), and redraw no longer erases the final column or
blanks full rows. Synchronized output is enabled. Actual launch, selection, task prompt,
cancel and q are proven in visible-launch-v4, with three inspected screenshots. Existing
windows/config were preserved. Ghostty may retain an empty app process after q; the
proof harness cleaned up its own instances. This supersedes the earlier visual-launch gap.


Shell routing update: possible operators/expansions now execute as original shell text
with temporary package-specific helper wrappers. Simple commands retain direct argv.
Redirects no longer silently become helper arguments. Installed PDF/browser proof and
105 tests are recorded in checkpoint 22; no PATH launcher or shared config was changed.


Chrome decision update: final-target destructive guards now cover judge redirects;
operation/target validation and disabled-control/stale-target checks precede actions.
Checkpoint 23 records 110 passing tests and a live Laya + isolated Chromium probe.
Signed-in Chrome Apple Events access remains separately unverified.


Preferences journey update: Playwright now supports uncheck as an idempotent off action.
Winnow's fresh opt-out/save and temporary-save-failure workflows moved from 18-step
failures to independently verified 6.2s/6.7s successes. Checkpoint 24 retains failed
traces and the common-sense audit; 111 tests pass. Broader defaults/setup remain open.


Named configuration update: `./skycom --profile winnow do "task"` selects the verified
Winnow route without altering EXP31's shared default. Profiles also work with configure,
doctor and dashboard/Atari launch. The local profile uses :18092; the existing Bertha
server/tunnel are prerequisites, not automatically managed. Checkpoint 25 records actual
CLI/model/browser proof (7.3s), unchanged shared config and 115 passing tests.


Recovery update: scripts/winnow_runtime.py provides explicit foreground serve/tunnel/status
commands for the pinned T7 runtime. Actual alternate-tunnel inference, occupied-port
refusal, shutdown and unavailable-backend cleanup passed; full model bytes were reverified
by an upstream dry run. Original services stayed live. Checkpoint 26 and README distinguish
these checks from still-unproven cold restart/fresh-machine commissioning.


Second-Mac proof: the d3785f8 wheel plus PDF extra passed actual Winnow fill/readback
and installed-profile CLI verification on Bertha in a fresh Python 3.14 environment.
Empty HOME/restricted PATH excluded EXP31 helpers. Saved fields/widgets/render were
verified. Checkpoint 27 distinguishes this from still-open full host commissioning.


Output capture update: commands now drain stdout/stderr with bounded memory and the
existing deadline; head/tail excerpts keep late diagnostics visible. No spool files.
Checkpoint 28 records 124 tests, 128 MiB output stress evidence, and a passing actual
Winnow profile/browser journey through the new executor.


Context recovery update: explicit local-server context overflow now shortens only marked
observations and retries at most three times. Task/instructions/expectations/actions stay
intact; other errors stay failures. Checkpoint 29 records actual Winnow rejection/recovery
and the unsupported silent-truncation boundary.

## Checkpoint 30 — installed Playwright on Bertha

The wheel from `7366216` completed the model-driven preferences journey on Bertha
in 6.871 seconds, using a new Python 3.14.8 environment, empty HOME, freshly
downloaded Chromium, restricted PATH, and no source PYTHONPATH or EXP31 helper
binaries. Named-profile setup used the actual configure command against the
existing Winnow service on port 18091. The model changed the name, unchecked email,
checked SMS, saved, read back, and passed the fixed outcome contract. Browser server
cleanup was verified. Evidence: `evidence/cross-machine-browser-v1.json`.

`bench/profile_journey.py --installed` now runs this same fixture against the
installed package and records its actual module paths/hashes. This is a second-Mac
installation proof, not a clean OS, cold model restart, signed-in Chrome, or backend
persistence proof. No production code changed; the real installed journey is the
validation for the harness change. Initial uv `--python 3.14` selected a release
candidate; the measured run explicitly used Homebrew's stable Python 3.14.8 instead.

## Checkpoint 31 — truthful browser health after a crash

A real owned-Chromium kill exposed a false positive: the control server continued
reporting `ready: true` even though page reads failed. Status now performs a page
protocol round trip and checks page/browser connection state. An unavailable session
returns an error with explicit stop/start instructions; repeated start preserves the
existing session and returns the same failure instead of silently replacing it.

All 11 real-browser integration tests passed (8.770 s), including a new test that
kills only the Chromium main process descended from its own server, verifies failed
status/read, stops the broken session, starts a new one, and navigates/fills/reads
successfully. `evidence/browser-crash-recovery-v1.json` retains before/after live
results. Owned browser processes were gone after cleanup. This does not add automatic
state restoration, handle every renderer hang, or prove signed-in Chrome recovery.

## Checkpoint 32 — actual Winnow process restart and task recovery

Confirmed our dedicated server PID 94126, exact T7 model/runtime command, and idle
slot before stopping it. The old process exited in 0.358 s. The first launch failed:
the helper's bind probe mistook TCP TIME_WAIT for an occupied port even though no
listener remained. `available_port` now uses SO_REUSEADDR, matching restart semantics
without permitting replacement of a live listener. Six recovery-helper tests pass,
including recently closed connections and live listeners with/without SO_REUSEADDR.

Relaunch through the current helper verified the pinned runtime/model and reached
healthy Winnow readiness in 7.109 s. New remote server PID 2863 remains running on
18091; local 18092's existing tunnel recovered without replacement. The actual
named-profile browser journey then passed in 7.133 s, including explicit readback
and fixed outcome contract, with shared configuration unchanged. Evidence:
`evidence/winnow-server-restart-v1.json` and
`evidence/restarted-winnow-profile-journey-v1.json`.

This closes the process-restart proof gap. It does not prove reboot startup, an
empty filesystem cache, clean-host provisioning, or automatic service management.
No unrelated services were stopped. Runtime log: Bertha
`/tmp/skycom-winnow-restarted.log`; the server was detached by the owned validation
launcher and deliberately retained as the replacement for our prior service.

## Checkpoint 34 — popup receipt workflow

The isolated browser now supports `tabs` and `tab ID`. Context page events register
stable session IDs, including popups; closing a page never reassigns its ID. Selection
is explicit, waits for DOM load, and returns the selected page snapshot. Existing
readback/outcome guards apply. One-name click now accepts a unique button or link;
multiple matches fail and require explicit role/name. No implicit tab takeover.

All 134 tests passed in 12.684 s, including real popup creation, selection, closed-ID
rejection, replacement-ID stability and ambiguous button/link rejection. The initial
test incorrectly expected asynchronous popup registration immediately; bounded polling
fixed the test without adding a sleep to production commands.

Actual Winnow/CLI popup runs are retained: v1 failed after 119.039 s repeatedly using
button-only shorthand; v2, with improved shorthand, failed after 25.742 s because the
model invented an example.com URL. V3 explicitly named the current page and required
read-first; it passed in 4.581 s, selecting the receipt tab and independently matching
its URL/status before DONE. This prompt change matters: the timings are not a controlled
speed comparison and the successful case does not erase the earlier model failures.
See `bench/popup_journey.py` and `evidence/popup-winnow-v{1,2,3}.json`. V1's end-of-run
hashes were invalidated because edits overlapped its live process; the evidence flags
that limitation, and subsequent harness versions capture hashes before execution.

## Checkpoint 35 — ground declared browser tasks before their first decision

The model's invented-URL failure from checkpoint 34 prompted a production change:
`do --expect FILE` with any browser check now reads the actual isolated page once,
with a three-second response timeout, and includes a bounded, explicitly untrusted
observation before inference. It preserves the task and frozen outcome contract.
Failures are included as errors; unrelated/no-contract tasks do not read the browser.
Readback after actions and independent outcome verification remain required.

Using the original popup task wording (no added current-page/read-first instruction),
Winnow now clicked the observed link, listed tabs, selected the receipt, read it back
and passed the fixed outcome in 4.097 s. Prior failure was 25.742 s/step-budget failure
with invented URLs, but one before/after pair is not a general reliability estimate.
Preferences also passed in 5.392 s with shared config unchanged. All 136 tests passed
in 12.692 s, including observation bounds, preserved task/contract, read-error handling
and no browser read for an unrelated task. Evidence: `popup-grounded-winnow-v1.json`
and `grounded-preferences-winnow-v1.json` under evidence/. No navigation allowlist or
prompt-injection immunity is claimed. The original failed traces remain intact.

## Checkpoint 36 — stop unchanged repeated failures

The 119-second popup failure demonstrated a concrete waste pattern: the model kept
repeating the same failed click. The agent now warns after two consecutive failures
of the exact same command. It permits inspection/correction, but rejects a proposed
third identical execution and returns nonzero. Exceptions/timeouts count as failures;
a successful retry or different next command is allowed. It neither retries actions
automatically nor treats this guard as task completion.

All 138 tests passed in 12.663 s. `bench/repeated_failure_replay.py` reproduced the
button/link mismatch with real Chromium and the production dispatcher: two actual
10-second click timeouts, then a nonexecuted third attempt, exiting 1 in 20.120 s.
Evidence: `evidence/repeated-browser-failure-replay-v1.json`. Model decisions were
scripted replay, not live inference; do not compare its timing as a model speedup.
The guard only matches identical consecutive command strings, not equivalent quoting,
alternating loops, or nonproductive commands that exit zero.

## Checkpoint 37 — web-to-PDF information transfer

A new actual CLI/Winnow workflow read an owned browser page's customer name and
amount, inspected the source PDF, filled it, then read the saved PDF fields. It passed
in 6.324 s. Expected values existed only in the external grader, not the task or an
outcome contract. Thus the values had to come from the page observation. Canonical
fields and widgets match; appearances exist; the source PDF hash is unchanged.
Poppler rendering was inspected: both values are visible, aligned and unclipped.

Runner: `bench/browser_pdf_journey.py`; evidence and PDF/render artifacts:
`evidence/browser-pdf-winnow-v1/`. The ordered read/inspect/fill/readback grader was
strengthened after the run and replayed against the retained actions, including a
reversed-order rejection. Live code hashes remain recorded separately. No production
code changed and no full-suite rerun was warranted. This proves one synthetic
cross-lane transfer, not arbitrary website extraction, all PDF layouts or signed forms.

## Checkpoint 38 — long browser pages no longer silently lose their tail

Browser actions/read now report total snapshot characters, current offset and next
unread offset. `browser read OFFSET` returns the next bounded 16,000-character chunk;
invalid/out-of-range offsets fail. The model reference explains continuation and the
readback guard accepts a separate successful offset read. Page state is recomputed on
each read, so offsets are not durable across dynamic page changes.

All 139 tests passed in 13.125 s, including real Chromium reconstruction of a long
static snapshot and invalid-offset rejection. Actual CLI/Winnow found a withheld
completion code on a 42,848-character page in 18.694 s using read offsets 0, 16000 and
32000. The answer was absent from the initial chunk and task prompt. Evidence:
`evidence/long-page-winnow-v1.json`; runner: `bench/long_page_journey.py`. This closes
the invisible-tail limitation for stable snapshots, not arbitrary dynamic/infinite
scroll pages or large-tree computation/memory bounds.

## Checkpoint 39 — PDF output preservation on failure

All three PDF writers previously opened output directly, risking truncation on a
serialization/write failure. Their path comparison also missed input/output hard-link
aliases. Shared `lanes/pdfio.py` now rejects those aliases and symlink outputs, writes
a private temporary file in the destination directory, flushes/fsyncs it and replaces
the destination only after successful writing. Exceptions clean up temporary files;
outputs/replacements are mode 0600. No directory fsync/power-loss guarantee, forced-kill
temporary-file cleanup or preservation of an old destination's ACL/mode is claimed.

All 142 tests passed in 13.238 s. Simulated partial-write and replace failures preserve
existing data and remove temporaries. Actual CLI calls for all three helpers rejected
hard-link aliases without changing source bytes; unknown-field fill preserved an
existing output. The live web-to-PDF task produced correct fields in 5.625 s. Its old
grader rejected valid `read 0`; corrected grader revalidated the retained trace without
rerunning the model, with original failure retained. Fill/stamp renders passed visual
inspection; clean preserved field values. Evidence: `evidence/pdf-atomic-output-v1/`.

## Checkpoint 40 — truthful checkbox/dropdown fills

A real probe showed `agree=Banana speed=Invalid` exited 0 while leaving the checkbox
Off and storing an invalid dropdown value. `pdffill fields` now displays states/options.
Fill validates noneditable choice export values and button states, normalizes the
optional leading slash for button values, allows editable-combo text, and rejects
read-only/pushbutton/unsupported fields. Logical writer values must equal the requested
values before atomic output. Invalid inputs preserve existing output.

All 145 tests passed (13.255 s). Actual Winnow inspected choices, corrected one `-fill`
syntax error, filled Yes/Express, and read them back in 6.044 s. Canonical/widget data
and checkbox appearance state agree; the rendered tick and dropdown text were viewed.
Evidence, original bad output and failure checks: `evidence/pdf-choices-v1/`.
Coverage is a checkbox and simple dropdown; radio groups, export/display appearance
edge cases and complex forms are not comprehensively verified. No signature filling.

## Checkpoint 41 — locked desktop is a real pixel-lane prerequisite

The new live model/OCR canvas fixture could not become key. Its guard refused both
model OCR attempts and no clicks occurred; the existing non-model smoke fixture failed
at the same boundary. Live `CGSessionCopyCurrentDictionary` reported screen locked.
This explains the setup failure; it is not an OCR recognition/model accuracy failure.
No unlock was attempted. Owned windows closed; prior app/pointer restoration was attempted.

Pixel preflights previously checked permissions only, yielding misleading readiness.
Shared `readiness.desktop_session` now checks console/lock state. Pixel doctor rows,
axlocate capture, and axmouse action entry enforce it; `axmouse pos` is still read-only.
Live doctor/OCR commands returned exit 1 with the lock reason, and the fixture now
stops before creating a window when locked. All 147 tests passed (13.284 s), including
no click dispatch under a locked-session stub. No successful live model pixel journey
is claimed. Ready-to-retry harness: `bench/model_ocr_journey.py`.

Evidence: `evidence/model-ocr-winnow-v1.json` (failed guarded attempt),
`evidence/model-ocr-winnow-locked.json` (early preflight stop), and
`evidence/locked-pixel-preflight-v1.json`. The intermediate explicit-focus retry also
failed to become key and closed its window; no model turn/click followed that retry.

## Checkpoint 42 — alternate-host pixel prerequisites checked

Attempted the next safe path for the pending model/OCR/mouse journey: Bertha's desktop.
Installed PyObjC 12.2.2 only into the existing isolated `/tmp/skycom-browser-stable`
environment, then ran nonprompting Quartz session/permission probes. Bertha is on the
console and unlocked, but this SSH-launched environment has neither Screen Recording
nor event-posting grants. This Mac has both grants but remains locked. Therefore no
available tested host currently satisfies all prerequisites for that live journey.
No unlock, permission change or speculative click was attempted.

`evidence/pixel-host-prerequisites-v1.json` records actual checks at 20:00 UTC. This
changes the next action: retry the existing guarded fixture only after a usable desktop
is available, rather than repeatedly launching it or substituting image-only tests.
The local retry command is `.venv/bin/python bench/model_ocr_journey.py --output
/tmp/skycom-model-ocr-resumed.json`. Do not equate current headless/browser/PDF evidence
with completed live pixel proof. The overall goal remains active at this checkpoint;
no further UI attempts should run while these prerequisite results still hold.

## October 10 signed-in Chrome repair

The live Hugging Face task uncovered four failures: the controller copied prose
from tool instructions into shell commands; AppleScript addressed another running
Chrome instance; synthetic clicks could not materialize saved autofill; and the
model retried a login that required account recovery.

Changed the realbrowse bridge to JXA and stable tab IDs, clarified literal command
syntax, omitted input values/redacted HF tokens, and added explicit native clicks.
Added opt-in `do --chrome-tab` with exact-command validation, pinned tab/origin,
exclusive token storage, repeated-action stop, and forced-password-reset stop.
These restrictions apply only to scoped mode; default shell mode is unchanged.

Live evidence: Winnow chose read then native-click on the Travis Hugging Face login.
The site responded that the saved password was exposed in known data breaches and
required a new password. A final fresh model run read that page and was stopped by
the executor before further actions. No token was created/stored. Owner must reset
the account password before the remaining token workflow can be proven.

### CLI grant success and verdict correction

After the owner reached the signed-in CLI OAuth grant, Winnow selected the requested
organization-access radio and clicked Authorize. Hugging Face displayed
`/oauth/device/success` and "Your device has been authorized". The controller
incorrectly called the device-flow success a failure because the Authorize button
was absent. Updated scoped instructions to judge outcomes from confirmation, and
added one bounded review of a FAIL verdict following a successful page read. Review
can retain a genuine failure and does not automatically mark a task successful.
A fresh live Winnow read-only run correctly returned DONE citing the confirmation;
no authorization was repeated. Current success page does not expose organization
settings, so the replay proves authorization, not those historical settings.


## Structured Chrome delivery (October 11)

The opt-in `do --structured --chrome-tab ID` controller now accepts plain English,
chooses structured operations, tracks a private durable checklist/journal, and reads
back results. No mandatory task contract or new approval prompt. `task show ID` and
`task resume ID` inspect/resume the original run. Optional `--expect` supports real
Chrome predicates and finishes automatically when they pass. Plain completion is
labeled model-interpreted observation. Legacy task execution remains available.

Skycom/Winnow passed eight actual Chrome fixture runs: normal plus three forced
interruptions, both with and without explicit outcome checks. Every run saved the
correct fields and submitted exactly once. This is bounded fixture proof, not a
general success rate or completed personal Hugging Face token journey. See
`diary/2026-10-11-structured-chrome-and-recovery.md` for timings, retained failures,
regression results and remaining model-routing/storage work.


## Model storage delivery (October 11)

`skycom storage` now supplies capacity/status/inventory checks and verified archive/restore.
Bertha's configured archive follows its existing convention:
`/Volumes/TM-ML-WORLD/ML-World/models/skycom`. Five assets totaling 43.7 GB were
archived, preserving their T7 sources. A real temporary restore and installed CLI
verification passed. The dedicated entry point on Bertha is
`~/dev/skycom-storage-runtime/.venv/bin/skycom`; the global launcher is unchanged.
See `diary/2026-10-11-model-archive-first-transfer.md`. Download/cache integration,
and automatic eviction remain unfinished. Shared serving leases and explicit pruning
of verified restored copies are implemented; an installed CLI process test on Bertha
passed, and the regression suite now passes 200 tests. Winnow recovery accepts
`--storage-manager PATH`; its managed dry-run passed, without restarting the live server.

Cache-free acquisition now exists as `storage fetch NAME --manifest FILE`: bounded
pinned source rows, source hashes, shared transfer locking, periodic capacity checks,
and verified staging publication. It preserves existing destinations. The full suite
passes 206 tests. Legacy downloaders/converters still require migration; no universal
cache governance or automatic eviction is claimed.

H2O Lightning 4B now has an actual offline MPS trial: 13/15 exact completion labels,
4/4 valid accepts, zero false accepts, 2.8486 s median in the Transformers adaptation.
It ties prior Winnow accuracy on this development panel but is not promoted. Its
9.1 GB source package was downloaded through managed storage and archived. See
`evidence/h2o-completion-summary-v1.json` for scope and timing limits.

H2O SDPA follow-up preserved all labels (13/15) with a 2.6557 s observed median;
no isolated speedup or model promotion is claimed. Repository Winnow/d1/Decider/Bosun
download entrypoints now share managed acquisition and pinned-source metadata.
External legacy copies and arbitrary converters remain unmanaged. Suite: 209 passing.

Structured long-page recovery now shortens only observation copies on explicit model
context rejection and sends rejected evidence feedback to the assessor. Live Chrome
long-page task improved from an unfinished 131 s run to a passed 38 s run; a separate
one-context-error injection passed in 36.5 s. Both successful cases saved correct
values with one submission. 213 tests pass; see the structured recovery diary.

Structured tasks also support `--browser-tab ID` for the isolated Playwright lane.
Journal scope includes socket, session ID, tab and origin; replacements fail explicitly.
Four plain-English interruption cases and one fixed-check case passed with correct
values and one submission each. Full suite: 214 passing. See
`diary/2026-10-11-playwright-structured-recovery.md` for scope and remaining work.

## October 11 personal Hugging Face token delivery

The original token request is now fulfilled with operator assistance: one
`skycom-local-2026-10-11` token, verified fine-grained read/write scope on Tsomerville
repositories, saved privately at `~/.config/skycom/secrets/huggingface-token`.
Skycom/Winnow created it; the assistant used Skycom's secret-transfer path to finish
after model stalls. No secret appears in repo evidence. The private run is complete
with explicitly operator-attributed verification. See
`diary/2026-10-11-huggingface-token-delivery.md` for failures, repairs, proof and limits.
The model attempted background Create clicks while the modal was open; one resulting
entry was verified. Do not call it exactly-once execution or autonomous completion.
Dialog isolation, form-first observations, permission-aware token storage and receipt
evidence are repaired; 220 regression tests pass. Overall goal remains active.

Installed-wheel modal recovery is now proven with 80 navigation links before the
form and a dialog over the still-present submit control. All four baseline interruption
cases saved correct values exactly once. Completion review now omits navigation
handles without changing retained evidence. The final installed package passed normal
and before-dispatch recovery with zero context retries (46.304 s and 75.736 s versus
60.620 s and 127.602 s in the initial single shared-host runs). Full suite: 221 passing.
See `diary/2026-10-11-installed-modal-recovery.md`; broader routing remains unfinished.

Structured tasks now support one explicit local alternate with
`--fallback-profile NAME`. A fault-injected Winnow-to-Gemma4 Playwright run passed
in 40.361 seconds with independently checked values and one submission, after
fixing a stale completion interpretation. Original failure evidence is retained.
Full suite: 227 passing. See `diary/2026-10-11-controller-handoff.md` for scope;
automatic role routing and model/service leases remain unfinished.

Explicit assessment-role selection is implemented with `--assessor-profile`.
Gemma4 controlled the fixture while Winnow reviewed completion: normal execution
passed in 25.159 seconds; final-code interruption after submission and process
resume passed in 30.605 seconds, with one independently counted write in each.
Reviewers cannot dispatch actions and must cover every requirement exactly once.
231 tests pass. See `diary/2026-10-11-separate-assessor.md`; automatic candidate
selection and visual specialists are still unfinished.

Two additional browser form variants now exercise changed labels/values, a
three-option menu and turning a checked box off. They exposed an assessor ID-copy
failure: reviewers now receive exact short aliases while the journal retains
original IDs and their mappings. The failed Winnow case reran successfully in
14.987 seconds with one write and one review; 232 tests pass. See
`diary/2026-10-11-role-variant-comparison.md`. These are development cases within
one form family, not the planned broad held-out evaluation.

Visual specialist work has begun: pinned KV-Ground 8B source manifest at
`docs/research/manifests/kv-ground-8b.json` (17.55 GB) is being acquired through
Bertha's managed T7 store as `KV-Ground-8B-a3c224bdd97ed6de`. The live fetch was
verified running; output is `evidence/kv-ground-acquisition-v1.log`. This checkpoint
does not prove completed download, archive copy, inference or working visual control.
See `diary/2026-10-11-visual-candidate-acquisition.md` for primary sources, license,
capacity checks and next proof. Poll the existing transfer before restarting it.

Managed fetch in this checkout now supports exact HTTP Range continuation for
partial shards, with full hash verification and safe restart when Range is ignored.
The real HTTPS small-file resume probe passed. Bertha's in-flight transfer still
uses the previous installed code; update that isolated runtime only after it ends.
See `diary/2026-10-11-download-range-recovery.md`.

KV-Ground download now completed and verified on T7. First actual offline MPS
probe passed 6/6 simple screenshot targets (including two icon-only targets),
median 4.7868 s, with no clicks executed. Source/runtime/output evidence is in
`evidence/kv-ground-*`. The separate vision environment reuses the Decider Torch
environment read-only and adds image dependencies. Archive transfer has started;
check `evidence/kv-ground-archive-v1.log` and its process before restarting. This
does not yet establish integrated visual execution or general grounding accuracy.

Update: archive copy completed with destination verification. A new bounded visual
capture/click bridge also passed one real KV-Ground-to-Skycom icon-click journey,
with visible readback and rejection of replay/stale captures. 243 tests pass.
Evidence and limits: `diary/2026-10-11-visual-click-proof.md`. This is direct bridge
execution, not autonomous visual role selection or a persistent inference service.

The range-resume fix is now installed in Bertha's isolated storage environment,
after confirming transfers and vision jobs finished. A real installed-package
probe resumed from byte 400, hash-verified, archived, verified destination and
pruned its tiny managed T7 copy. Installed module SHA matches checkout. Evidence:
`evidence/acquisition-resume-installed-v1.json` and `storage-range-package-v1.json`.
The previous installed code is retained under the remote `range-update` directory;
global launchers and original model folders were not changed.

Experimental grounding service is running on Bertha 127.0.0.1:64823 under the
KV-Ground managed lease (owned foreground SSH exec session 50337). It returns
image-bound coordinates, never executes actions. Real service probe passed 6/6
in the same process, median 14.4937 s; this was slower than the earlier batch, so
no speedup claim. Logs/results: `evidence/grounding-service-*`. Recheck health
before use; no auto-start or controller routing installed yet. 247 tests pass.

Update: opt-in controller routing now works via `--visual-endpoint` for structured
Playwright tasks. Local tunnel 18097 reaches the owned Bertha service 64823. First
canvas task repeated a successful click; immediate post-visual completion review
repaired the observed failure. Rerun used real Winnow selection, KV-Ground target,
Skycom dispatch and Winnow review, with exactly one server-counted action. 251 tests
pass. See `diary/2026-10-11-visual-controller.md`; automatic service lifecycle and
broad task evaluation remain unfinished.

Visual absence handling is now explicit. The standard prompt guessed a real icon
for two absent targets; the publisher's refusal-capable prompt identified both
absences while retaining two real-target hits. The service returns found=false
with no coordinates; client preparation refuses dispatch. Live missing-icon task
stopped after two visual attempts (three controller turns) with zero clicks, while
the positive icon task still passed with one click. Service now uses refusal prompt
on Bertha 64823, PID 69757 at last check, exec session 58549; tunnel stays 18097.
254 tests passed before the final annotation-only retry comparison fix; its 13
routing tests and live absence rerun also pass. Evidence/limits are in
`diary/2026-10-11-visual-missing-target.md`.

Visual recovery now has live proof for process interruption after input and target
movement after localization: both finish with exactly one independently counted
action. Stale-image validation returns explicit confirmed non-dispatch, so it can
be retried; actual mouse errors remain uncertain. Confirmed non-dispatch is settled
before readback to survive another interruption. Evidence and precise test scope:
`diary/2026-10-11-visual-recovery.md`.

### October 12: persistent authenticated-session handoff

`huggingface-login-handoff-v1` now supports a regular verified tab that remains usable after completion, separate from the incognito test. Live existing-session reuse passed in 2.1248 seconds of procedure time; exact account readback and no-repeat durable resume passed. See `diary/2026-10-12-persistent-login-handoff.md` and `evidence/huggingface-session-handoff-v2/report.json`. This does not establish fresh login/autofill or current promotion. Full suite: 661 passed. Overall integration remains incomplete.
