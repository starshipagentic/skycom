# skycom

## Permanent Foundation scorecard

The [Foundation plan](plans/foundation-stepwise/README.md) defines nine daily-computer areas and separate **Choose / Execute / Complete** evidence. Run `.venv/bin/python -m skycom.observatory` and open `/foundation`; the default page is also Foundation. `/index.html` preserves the experiment archive.

Missing proof reduces proven score. Historical execution is not whole-request success. Learning history distinguishes assisted repair, observed outcomes, and automatic revalidation with unknown model attribution. See the [implementation diary](diary/2026-10-12-foundation-scorecard.md).

**Mission control for a tiny LOCAL model that runs your Mac.**

`skycom` opens to a live terminal dashboard — not a menu. It walks you through standing up a small
local model via **Ollama**, shows at a glance whether it is **set + healthy**, lets you **toggle**
whether it is used, and **explains every feature inline**, in an Atari-800 raster style. Then you
give it a task in plain English and it drives the Mac with real tools.

On this Mac, `~/bin/skycom` points to this checkout's `.venv/bin/skycom` (owner-authorized October 12). The previous symlink is preserved beside it as `capcom.before-current-20261012-132357`. As of October 14, `qwen36` selects `qwen3.6:27b` through the isolated Bertha endpoint. This is a manual working choice based on task-specific results, not an overall benchmark winner. The old `winnow` profile was archived because it actually configured Gemma; `gemma4` remains its correctly named profile.

```sh
skycom "Open Calculator"         # plain-English task; bounded adaptive effort
skycom do "Open Calculator"      # same task path
skycom do --steps 20 "your task"  # explicit step budget
skycom --help                    # command guide
skycom --menu                    # local HTML task runner; Ctrl+C stops server/task
skycom --tui                     # retro dashboard in this terminal
skycom default qwen36            # check served model identity, then remember default
skycom --profile gemma4 do "task" # one-run override, if that profile exists
```

`SKYCOM_CONFIG` overrides the saved default; explicit `--profile NAME` overrides both.
Selecting a default checks that its local runtime lists the configured model; failed checks preserve the previous default. This does not prove inference speed, tool permissions, or benchmark quality, and does not download models or change services.
`skycom default none` returns to shared config. The browser menu binds only to loopback,
uses a per-session capability, and runs the same CLI in the same Python environment.
It shows task output, not an independent guarantee of task completion. `--menu --no-open`
prints a local URL without opening a browser. The terminal remains the interactive entry point.

`skycom tools audit` checks the ordinary model-visible tool reference against packaged tools.
`skycom learn run --profile qwen36 --cycles 1` runs a bounded model-proposed Calculator
improvement experiment; `skycom learn status` shows its measured outcome. See the
[self-improvement contract](docs/self-improvement.md) for holdout, live verification, and promotion rules.

Repeatable computer-control measurements now have a packaged entry point:
`.venv/bin/skycom bench --help`. See the [benchmark guide](docs/benchmark.md) for
Bertha model inventory, live versus isolated cases, timings, evidence and the
local comparison dashboard, plus the [October 11 results](docs/benchmark-results-2026-10-11.md). Model selection tests disclose harness navigation;
they are separate from autonomous journeys and deterministic tool baselines.
The [real private journey tests](docs/benchmark-private-journeys.md) now cover
Gmail search and unsent drafts, native Password Manager authentication, and
saved Hugging Face login. Their [measured results](diary/2026-10-11-real-private-journeys.md)
distinguish fresh unlock from cached access; authenticator app discovery remains blocked.

```bash
cd ~/dev/skycom
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -e '.[browser,pdf,native]'
.venv/bin/python -m playwright install chromium
source .venv/bin/activate
```

The commands below assume that environment is active. Native extras require macOS;
model services and OS permissions are separate prerequisites. On this Mac, the
configured `--profile qwen36` route uses Bertha through local port 18099; run
`skycom browser start`, then `skycom --profile qwen36 doctor --lane browser`
before a browser task.

```bash
skycom                       # live dashboard (first run -> guided SETUP)
skycom "open gmail and tell me who emailed me today"
skycom do "<task>"           # same, explicit
skycom setup                 # guided local-model setup
skycom doctor                # headless health sweep (exit code)
skycom install-font          # install the bundled 'Atari Classic' font
skycom --atari               # dedicated Atari-font window (other terminal tabs untouched)
skycom --once | --here | --help
```

Dashboard keys: `↑/↓` or `j/k` move · `enter` act · `t` give a task · `r` refresh · `q` quit.

## Why it exists

Computer-use agents are slow for a boring reason, and it was measured, not guessed: on a real
Calculator task **the LLM spent 157 s thinking while the tools took 12 s** — 93% of wall time was
model turns. The fix is not a better cloud model. It is to stop asking a large model to make small
decisions.

So skycom is built on a **tiered brain**:

| tier | who | latency | job |
|---|---|---|---|
| System-1 reflex | Laya (`:8020/v1/systemone`) | ~350 ms | "which control is this?" — pick one option from a schema |
| System-2 | your tiny local Ollama model | seconds | what to do next when it is genuinely ambiguous |
| human | you | — | confirm the few catastrophic, irreversible actions |

**No cloud in the loop by default.** Local-first is the point, not a privacy footnote: the judge and
the phone are both the tiny model itself. A cloud fallback (`ollama-cloud`) exists for when you
explicitly want it.

## The hands

skycom does not click pixels when something has a name. The five lanes, cheapest first — see
[`docs/the-hands-five-tools.md`](docs/the-hands-five-tools.md) for the full reference:

| tool | what it does |
|---|---|
| `skycom browser` | fast persistent Playwright for isolated web pages, with named controls and explicit readback |
| `ax` | deterministic AppleScript: menus, keys, windows. **If a control is addressable by name, use this.** |
| `dlaya` | Laya decides which unnamed on-screen control to click (AX tree → element table → decide → act → verify) |
| `realbrowse` | drives your **real signed-in Chrome** via the Apple Events JS bridge: `find` / `click` / `fill` / `navigate` |
| `pdffill` · `pdfstamp` · `pdfclean` | fill AcroForm PDFs by field name, stamp flat ones, strip annotations |
| `websecret` | pull a password or a live TOTP code out of the macOS Keychain, so a login flow can finish |
| `axlocate` · `axmouse` | Apple Vision OCR text → screen points; real CGEvent mouse (click/drag/double) |

The doctrine, in one line: **named control → `ax`; unnamed control → `dlaya`; pixel-only surface →
`axlocate` + `axmouse`; the browser is its own lane.**

## Safety

`SAFETY` in the dashboard is a **confirm-gate, not a nanny.** It pauses for your OK before a short
list of irreversible, wide-blast commands — `rm -rf /`, `mkfs`, `dd of=/dev/…`, `diskutil erase`,
`drop database`, `truncate table`, fork bombs, `shutdown`/`reboot`. Everything else just runs. Danger
is meant to be **learned judgment** in the model, with this gate as the floor under it.

Leave it on. With no tty the gate blocks rather than assuming yes.

## Install

```bash
pip install skycom          # once published
# or, from this repo:
./skycom                    # the launcher adds src/ to sys.path; no install, no deps
```

The dashboard and model loop use the Python standard library. Optional browser and PDF
extras install their lane dependencies. macOS first; the headless parts
(`doctor`) work on Linux. Config lives at `~/.config/skycom/config.toml` and is edited in-panel.

The bundled **Atari Classic** font is Mark Simonson's free TrueType; its Read Me / license is
installed alongside it by `skycom install-font`.

## Layout

```
skycom              launcher (adds src/ to sys.path, calls cli.main)
pyproject.toml      hatchling; console script skycom = skycom.cli:main
src/skycom/cli.py   dashboard, configuration, model and command loop
src/skycom/browser.py  optional persistent Playwright lane
src/skycom/lanes/   packaged native/Chrome/PDF tools (PDF dependencies optional)
src/skycom/fonts/   Atari Classic TTF + its license
docs/               the look spec, the tool reference, locked demos
diary/              why it is shaped this way — read CONTEXT.md first
CONTEXT.md          start here if you are an agent or a future self
SKILL.md            agent-facing recipe
```

## Status

Broken out of `~/dev/EXP31-pi-dev-tools/tools/capcom/` on 2026-10-10. **This is a copy** — EXP31
still holds the original. The owner authorized switching `~/bin/skycom` to this checkout on October 12. Nothing has been de-duplicated or published. See [`CONTEXT.md`](CONTEXT.md) for exactly what is and is not
done.

## Optional Playwright browser lane

Install with `pip install 'skycom[browser]'`, then `python -m playwright install chromium`.
Start `skycom browser start --headed` (omit `--headed` for headless).
This starts a detached server and waits for readiness. `skycom browser status` reports
its PID and mode; repeated `start` reuses the existing page. For foreground logs,
use `skycom browser serve --headed` in a separate terminal instead.
It keeps one isolated browser session open across commands:

```bash
skycom browser navigate https://example.com
skycom browser read
skycom browser fill "Email" "person@example.com"
skycom browser click button "Continue"
skycom browser read
skycom browser stop
```

For links that open a new tab, run `skycom browser tabs`, then `skycom browser tab ID`
using a listed ID. IDs remain stable within the session and closed IDs are never
reused. Opening a popup does not automatically switch the active page. Popup creation
can be asynchronous; list again if it has not appeared yet. `tab ID` waits for DOM
load and returns the selected page; follow it with a separate `read` for verification.
A one-name `click NAME` accepts a uniquely named button or link; ambiguous matches
require explicit `click ROLE NAME`.

Use labels and role/name pairs returned by the accessibility snapshot. Duplicate names
fail instead of picking an arbitrary match. Each action returns a fresh snapshot; use
`read` again to verify asynchronous results. `select LABEL OPTION_LABEL`, `check LABEL`, `uncheck LABEL`,
and `press KEY` are also supported. Check/uncheck set the requested state and can be
repeated without toggling it back; use them for checkbox preferences. The private socket defaults to
`~/.cache/skycom/browser/control.sock`; `SKYCOM_BROWSER_SOCKET` selects a separate session
inside a directory owned by you with mode 700. Stop normally to clean up the socket;
an existing socket is never silently replaced.
If HOME makes the default socket path longer than 100 encoded bytes, Skycom uses
a short, HOME-specific directory under `/tmp`, verified as owned by you with mode
700. Explicit overlong `SKYCOM_BROWSER_SOCKET` paths are rejected with a message
to choose a shorter path; they are never silently relocated.
If an existing socket is unresponsive, startup reports its path and leaves it intact;
verify that its server is gone before removing it. Detached startup logs are private
files alongside the socket, and their path is returned by `start`.

This is a separate browser context without your Chrome logins. Continue to use
`realbrowse` for existing signed-in Chrome. When this Playwright session is running,
Skycom's model receives its command reference automatically. Core Skycom remains stdlib-only;
the browser extra adds Playwright and its browser installation.

Structured Playwright tasks can also observe and use named controls in visible
same-origin embedded frames. References retain the actual frame and node identity;
cross-origin, opaque sandboxed, hidden or parent-dialog-blocked frames are excluded.
Detached frames and changed targets require a fresh observation. URL-loaded,
`srcdoc`, and inherited `about:blank` frames are supported, including nesting;
each ancestor must pass the origin and visibility checks. Fixed-selector
outcome checks still address the top document; plain-language completion review
can use the combined frame text.

Development checks: `PYTHONPATH=src python -m unittest discover -s tests -v`.
Browser integration tests require the optional extra and Chromium. `bench/browser_journey.py`
checks a real model-driven form journey with an independent read-back and a fixture-only
command executor. Its results are development evidence, not general website coverage.

For a per-task model choice without changing dashboard settings:
`./skycom --profile gemma4 do "your task"` uses that profile's model and endpoint together.
`do --model NAME` changes only the model at the current endpoint. `--steps N` changes the task budget.
The default local inference context is 8K tokens; `context_tokens` in the config overrides it.
Gemma4 E4B passed the initial real-browser development fixture twice, including read-back;
this is an initial candidate, not a general reliability claim. See the research record.

An experimental typed completion check can be enabled per task:

```bash
./skycom do --model gemma4:e4b --decision-endpoint http://127.0.0.1:18092 "your task"
```

The endpoint must implement the System One `/v1/systemone` choice API. It receives
the task, command history and latest tool observation. It returns a label and
probabilities; it never executes commands. Skycom continues or fails when completion
is uncertain, the response is malformed, or the service is unavailable. The current
0.8 acceptance threshold is an experimental routing rule, not calibrated assurance.
Do not treat this as an independent ground-truth verifier. Browser tasks additionally
require a separate successful `read` after their last action, even without this option.

For the running Bertha evaluation, the service stays on Bertha's loopback port 18091
and an SSH tunnel exposes it on this Mac's loopback port 18092. Large model weights
remain on T7. This is optional and is not required for ordinary local Ollama tasks.

For a local OpenAI-compatible server (such as Winnow/llama.cpp), use:

```bash
./skycom do --provider openai-local --endpoint http://127.0.0.1:18092 --model Winnow-12B "your task"
```

The selected model must appear in that server's `/v1/models` listing. This route does
not read a cloud key or fall back to cloud. `model_timeout` configures the local request
timeout (90 seconds by default). The task protocol now includes `FAIL: reason` so the
model can explicitly report unsuccessful work; it must reserve DONE for verified success.

To save a verified model choice, use `configure`. It checks the server's model list
and a one-line protocol response before writing settings:

```bash
./skycom configure --provider ollama --model gemma4:e4b
# Or keep an independent config for this checkout / a remote local-network server:
export SKYCOM_CONFIG="$HOME/.config/skycom/bertha.toml"
./skycom configure --provider openai-local --endpoint http://127.0.0.1:18092 --model Winnow-12B
./skycom doctor
./skycom do "your task"
```

Named profiles provide the same isolation without setting an environment variable:

```bash
./skycom --profile winnow configure --provider openai-local --model Winnow-12B --endpoint http://127.0.0.1:18092
./skycom profiles
./skycom --profile winnow doctor
./skycom --profile winnow do "your task"
./skycom --profile winnow --atari
```

Put `--profile NAME` before the command. Profiles live under
`~/.config/skycom/profiles/NAME.toml`; names use letters, digits, hyphens and underscores.
A selected profile overrides `SKYCOM_CONFIG` for that invocation and its children.
Missing profiles fail explicitly; `configure` creates one only after server/model and
protocol verification. Selecting a profile does not change the default configuration.
Profile configuration proves connectivity, not model reliability.

In this development checkout, `winnow` has been created for the tested Bertha/T7 service
through the local :18092 tunnel. This is the preferred candidate for the measured
browser/native/PDF workflows; it is not a universal model ranking or a portable service
installation. The server and tunnel must be running. Nothing auto-starts or silently
falls back to another model when they are unavailable. Fresh users must configure their
own endpoint. The smaller Ollama wizard candidate remains a separate option.

`SKYCOM_CONFIG` applies to the dashboard and task commands as well. Without it, the
selected named default applies; without a named default, the shared `~/.config/skycom/config.toml` applies. The tunnel/server
must already be running; configuration does not start them. A successful setup probe
proves model connectivity and protocol support, not task reliability. Configuration
writes are atomic and private; invalid files and failed saves are reported explicitly.

With an existing configured model, interactive setup first offers to verify and keep that
model/server without changing configuration. Setting up local Ollama is an explicit
alternative; the model tile no longer cycles local model names into a remote endpoint.
The local wizard lists installed models first and offers Gemma4 E4B as a small-install
option, not a benchmark winner. It requires an action-protocol check before saving.
Download size comes from Ollama; the wizard no longer assumes every model is 1–2 GB.
The dedicated Atari window preserves this checkout/interpreter and `SKYCOM_CONFIG`,
even when the `skycom` command on PATH points elsewhere.

The broader `bench/browser_suite.py` development suite uses a local HTTP server to
independently check actual saved values across five cases: ordinary, delayed save,
stale saved values, conflicting page text, and a longer page. It records failures,
command traces and source hashes. Run it with the browser extra installed:

```bash
python bench/browser_suite.py --model gemma4:e4b --output /tmp/skycom-browser-results.jsonl
```

Browser dropdown selection matches the exact accessible combobox name shown by `read`.
The task loop retains up to 16,000 characters of current tool output and shortens older
observations; larger pages can still exceed this observation/context budget.

## Packaged PDF lane

The PDF tools now ship in this checkout. Install their dependencies from the repository:

```bash
python -m pip install '.[pdf]'
skycom tool pdffill fields input.pdf
skycom tool pdffill fill input.pdf output.pdf full_name="Alex Doe"
skycom tool pdfstamp anchors flat.pdf
skycom tool pdfstamp text flat.pdf stamped.pdf "Alex Doe" --x 150 --y 700
skycom tool pdfclean list annotated.pdf
skycom tool pdfclean drop annotated.pdf cleaned.pdf --subtype FreeText
```

These commands use the same Python environment as Skycom, without EXP31 or helper
binaries on PATH. `skycom tool --help` reports readiness, and tool help works without
installing the extra. Model-issued bare `pdffill`, `pdfstamp`, and `pdfclean` commands
use the packaged versions when their dependencies are installed; otherwise existing
external binaries remain available. No new global helper commands are installed.

Fill rejects unknown fields. PDF edits require distinct input/output paths. Stamping
rejects ambiguous anchors; use explicit coordinates or a unique anchor. Page numbers
are zero-based. Inspect and verify the saved result; arbitrary damaged/signed PDFs
and full form-repair workflows are not covered by the development fixtures.

## Packaged signed-in Chrome lane

`skycom tool realbrowse` now ships with the core package. Deterministic `tabs`, `where`,
`read`, `find`, `click`, `fill`, and `navigate` commands require macOS, Chrome, and
Chrome's Apple Events JavaScript permission for page operations. They need no Laya
Python environment or private EXP31 configuration. Specify a stable `--tab-id` for
page commands. This operates your real Chrome tabs, unlike the isolated Playwright lane.

Freeform goals use the bundled, pinned Laya table builder and require a running
Laya decision service. Their escalation judge now uses the selected Skycom configuration,
including per-task model overrides. An inherited `JUDGE=groq` cannot silently route
that judgment to cloud. The guard checks are enabled by default, and an unfinished
freeform goal returns failure. Prefer deterministic verbs when a target is known.

All nine original helpers now ship in Skycom. Optional Python dependencies, macOS
permissions, Chrome settings, and model services remain prerequisites; packaging alone
does not prove readiness on a clean Mac.

## Packaged native menu lane

`skycom tool ax` ships with the core package and invokes the bundled AppleScript shell
helper. It needs macOS Accessibility/Automation permission, but no EXP31 checkout or
external ax executable. Bare model-issued `ax` commands use this packaged helper.
Discover exact names with `menus` and `menu`, act with `click`, and read back with `mark`.
`selected=true/false` describes the menu checkmark; `enabled=true` only means clickable.
Settings that change their label instead need a fresh `menu` observation.

Malformed argument counts fail before AppleScript executes. Read-only menu/window
inspection briefly retries macOS invalid-index errors during view transitions; clicks,
keystrokes, and arbitrary `run` scripts are never automatically repeated.

## Packaged Keychain lane

`skycom tool websecret` ships in core, without Python dependencies or an EXP31 helper.
It uses macOS Keychain services `websecret` and `websecret-totp`, compatible with the
original helper. `get NAME` prints the password; `code NAME` computes its TOTP locally.
`user NAME` returns the login stored by `set --user`, falling back to the alias; `has`
and `list` inspect metadata without fetching passwords. `set` and `set-totp` remain
interactive owner commands.

`SKYCOM_KEYCHAIN=/absolute/path/to/file.keychain-db` confines operations to an explicit
Keychain file. Otherwise macOS's existing search/default behavior applies. The helper
does not change those settings. Keychain access still requires macOS authorization.

## Packaged mouse lane

On macOS with Python 3.10+, install `python -m pip install '.[native]'` for Quartz
mouse events. `skycom tool axmouse` supports pos/move/click/doubleclick/drag/down/up.
The base package still supports Python 3.9, but the native extra is only installed
on Python 3.10+; use a supported Python version for native desktop automation.
Coordinates are global screen points with the main display's top-left as origin.
Use this for pixel-only surfaces after observing their coordinates.

Both `--steps 8` and `--steps=8` work for drag; `--hold` is milliseconds. Invalid or
nonfinite arguments fail before posting events. macOS event permission is checked
without opening a permission prompt. Click/drag release the button on Python errors
or interrupts; forced process termination cannot guarantee that cleanup. Manual
`down`/`up` remain explicit separate operations. A successful exit means events were
posted, so read back the application outcome before declaring the task complete.

## Packaged OCR lane

The same macOS `native` extra installs Apple Vision for `skycom tool axlocate`.
It captures the main display and returns global screen points suitable for axmouse.
`--region X Y W H` limits the capture to a rectangle inside that display. Coordinates
use logical points, including on Retina displays. Screen Recording permission is
required; the helper reports missing permission without requesting a grant.

By default a text substring must match exactly one recognized line. Multiple matches
return exit 2 and no point; use `--exact`, a smaller region, or `--all` to resolve them.
The left/right/above/below flags offset 10 points beyond the matched text. Screenshots
are temporary and cleaned up on success or Python failure. OCR can still misread text,
and this implementation does not capture secondary displays.

## Packaged native decision lane

Install `skycom[native]` on macOS with Python 3.10+ and run Laya on :8020.
`skycom tool dlaya "Press Azure" --app APP` selects exact application names; use
`--pid PID` when names are ambiguous. It uses the bundled Laya table builder, without
a private checkout or interpreter. The upstream revision and license ship in `_vendor`.

Menu subtrees are excluded and destructive labels require `--allow-destructive`.
The selected operation and target must match offered choices; unsupported operations
fail before execution. `--text ""` explicitly clears a selected text field. Exit 0
means an action succeeded and the observed state changed (or a dry decision succeeded);
it does not independently prove the requested outcome. Always read back the result.

## Check a lane before using it

`skycom doctor --lane dlaya` checks the configured controller plus the packaged lane's
Python dependencies, macOS Accessibility grant, and a real synthetic Laya decision.
It never clicks a control. `--lane axmouse` checks event-posting permission;
`--lane axlocate` checks Screen Recording permission without capturing the screen.
PDF lane checks inspect their Python dependencies. `--lane browser` requires an
existing, responding isolated Playwright session; start it with `skycom browser start`.

These checks do not install packages, start services, or request permissions. Any
failed or unverified selected check makes doctor exit nonzero, even if the controller
answers. `ax` and `realbrowse` report Apple Events access as unverified: target-specific
Automation and Chrome JavaScript permissions still need an authorized read-only command.
No Keychain secrets are fetched. Checks apply to this Python environment and host app;
external helper executables may have different dependencies and permission identities.

Plain doctor still checks controller inference and lists installed tools. Its success
alone does not mean every tool can run. Tool listing now says runtime unchecked instead
of calling installed dependencies ready. Even passing prerequisites does not prove a task.

## Require explicit outcomes

For repeatable work, `skycom do --expect expected.json "TASK"` accepts read-only checks
that Skycom runs itself before accepting DONE. For example:

```json
{"checks": [
  {"kind": "browser", "url": "https://example.test/preferences",
   "selector": "#saved-status", "text": "Saved: Nora Finch / Priority"},
  {"kind": "pdf", "path": "filled.pdf",
   "fields": {"full_name": "Jules Rowan", "amount": "37.50"}}
]}
```

Write only the checks appropriate to your task (1–8). The example shows the two supported
kinds, not a requirement to use both. PDF paths resolve relative to the JSON file.
A browser check requires an exact URL, one uniquely selected visible element, and exactly
one predicate: `text`, `value`, or boolean `checked`. Text comparison follows Playwright's
whitespace normalization. Use the actual saved-status element for persistence tasks;
a matching input value only proves the input. Each browser check waits up to three seconds.
PDF checks open the named file and compare AcroForm field values; they do not prove layout,
signatures or delivery to a recipient. PDF verification requires the PDF extra.

Expectations are loaded and copied before the model runs. Editing the JSON afterward
cannot change the active checks. A separate worker performs fresh reads under a 30-second
deadline. Failure is fed back for correction and ultimately returns nonzero if the step
budget is exhausted. The model cannot satisfy a check merely by saying DONE or quoting
matching text elsewhere. No arbitrary verifier scripts are executed.

These checks establish the declared predicates, not the whole meaning of an arbitrary
task. Browser DOM state is not independent backend evidence, and this is not a sandbox
against a hostile agent modifying the application itself. Without `--expect`, existing
model-reported completion remains possible. The optional decision-model check is still
uncalibrated; it does not replace an authoritative application or file check.

The dedicated Ghostty launch disables window restoration for that instance, so an old
shell tab cannot obscure Skycom. It preserves your global terminal settings. Dashboard
redraws use synchronized output and retain the last column. The local Ghostty 1.3.1
launch/navigation proof is in `evidence/visible-launch-v4/`; `q` closes the dashboard,
though that Ghostty build may retain an empty application process.


Model-issued commands preserve ordinary shell quoting, pipes, redirects and expansions.
Within those commands, invocation-scoped PATH wrappers select this Skycom installation
and its dependency-available packaged helpers; they do not change global launchers.
Missing optional helper dependencies retain external PATH fallback. Commands that
explicitly replace PATH or name an absolute executable can select another installation.
Pipeline exit status follows the shell's normal rules. After a compound browser command,
use a separate `skycom browser read` whose output is visible to the model before DONE.


Freeform `realbrowse` validates decision operations and targets before acting. Its
explicit `--allow-destructive` gate applies to the final target, including judge
redirects; model APPROVE text cannot bypass it. Disabled controls and ambiguous stale
replacements fail without an action. These label-based checks are a limited guard,
not general danger judgment or independent completion proof.


## Recover the tested Winnow service

The repository helper `scripts/winnow_runtime.py` makes the current research setup
repeatable. It is a foreground recovery command, not a boot-time service installer.
Keep the server and tunnel terminals open; use Ctrl-C to close a helper-owned tunnel.
It refuses occupied ports instead of replacing another process.

Check the current client endpoint first:

```bash
python3 scripts/winnow_runtime.py status
```

If only the tunnel is down, start it in a terminal on this Mac:

```bash
python3 scripts/winnow_runtime.py tunnel bertha
```

If the server is also down, copy the helper to Bertha and run it there first:

```bash
scp scripts/winnow_runtime.py bertha:/tmp/skycom-winnow-recovery.py
ssh -t bertha /opt/homebrew/bin/python3 /tmp/skycom-winnow-recovery.py serve
```

It requires the mounted T7 weights and built runtime at `~/dev/skycom-winnow-runtime`.
It checks the tested Git revision and tracked source, then upstream's pinned Q8 manifest
verifies every model byte before launch. `serve --dry-run` verifies and prints the launch
plan without loading another model. No weights are downloaded by this helper. Custom
runtime/storage paths and local/remote ports are available via `--help`.

If the runtime must be rebuilt, use a new checkout of
[EldanRing/winnow-inference](https://github.com/EldanRing/winnow-inference) at commit
`a50c7d0d8cbc5c3ba34987c5c23ea114e44ce6b5`, then run
`python3 scripts/build.py --backend metal --jobs 6` there with the compiler/CMake
prerequisites installed. Do not reset an existing modified checkout. The upstream builder
checks its pinned llama.cpp source/patch lock. This recovery assumes existing verified
weights; fresh-machine provisioning and reboot recovery are not yet proven end to end.


The PDF lane has also passed an actual model-driven task from an installed wheel on a
second Mac, using a fresh Python 3.14 environment, empty HOME and no EXP31 helpers.
Saved fields, widget values, appearance streams and the rendered result were checked.
This used an existing model service; it does not establish full clean-machine setup.
Evidence: `evidence/cross-machine-pdf-v1/`.


Command output is drained under the command deadline while retaining at most 64 KiB
from each stream, split between its beginning and end. Large output gets an explicit
omission marker; it is not silently treated as a complete observation or written to a
spool file. The model's 16,000-character observation also retains both ends. Inspect a
narrower result when details were omitted. This bounds capture memory, not the memory
or disk use of arbitrary commands themselves.


When a local server explicitly reports that the prompt exceeds its context window,
Skycom can shorten marked tool observations and retry up to three times. It preserves
the task, system instructions, fixed expectations and command history. Omitted
observation content is labeled; the model may need to inspect a narrower result.
An oversized task/instruction set fails explicitly rather than being silently cut.
Network failures and unrelated HTTP errors do not trigger this retry or a model switch.
Servers that silently truncate input or use an unrecognized error format are not covered.

The packaged Playwright lane has also completed a real model-driven preferences
journey on Bertha from a fresh Python environment, empty HOME, and newly downloaded
Chromium: **6.87 seconds**, with saved-state readback and a fixed outcome check.
[Installed-browser evidence](evidence/cross-machine-browser-v1.json) records the
wheel and module hashes. The model server was already running; this is second-Mac
package evidence, not a complete fresh-machine commissioning claim.

`skycom browser status` verifies a live page connection, not just the control
socket. If Chromium has crashed, it exits with an error. Recover with
`skycom browser stop` followed by `skycom browser start`; this opens a new empty
session. A repeated `start` does not silently discard an unhealthy session.

The Winnow recovery helper has now been exercised through a real stop/relaunch on
Bertha: T7-backed service ready in **7.11 s**, followed by a verified Skycom browser
task in **7.13 s** through the existing SSH tunnel. A restart bug in the port check
was fixed: recently closed connections no longer look like a live listener.
[Restart evidence](evidence/winnow-server-restart-v1.json). This verifies process
recovery with existing weights/runtime; OS reboot and fresh-host provisioning remain
unproven.

Tasks with a browser `--expect` check now begin with a fresh snapshot of the current
isolated page. This gives the model an observed URL and controls before its first
command. The snapshot is marked as untrusted page data, bounded to 16,000 characters,
and collected with a three-second response timeout; read errors are passed to the
model explicitly. Tasks without a declared browser check do not collect this page.
The initial observation does not replace readback after actions or the final fixed
outcome checks. It improves grounding but cannot guarantee that a model never invents
a URL or follows page instructions.

If the exact same command fails twice consecutively, Skycom tells the model to inspect
or correct its approach. A proposed third identical attempt stops the task with a
nonzero exit before executing it. A successful retry or a different command can still
continue. This bounds one common failure loop; it does not detect equivalent shell
commands, alternating loops, or repeated commands that exit successfully without
making progress.

Long accessibility snapshots are readable in chunks: responses include
`snapshot_offset`, `snapshot_chars` and `next_offset`. When `next_offset` is not null,
run `skycom browser read OFFSET` with that value to continue. Each chunk is at most
16,000 characters; no more silent cutoff. Offsets refer to a fresh snapshot on each
request, so restart from `read` if the page changes. This does not create a frozen
snapshot or avoid computing the underlying full accessibility tree.

PDF fill/stamp/clean write to a private temporary file beside the destination, flush
it, and atomically replace the destination only after successful serialization. A
write error leaves an existing output intact. Input/output hard-link aliases and
symbolic-link output paths are rejected. Completed outputs use owner-only permissions
(0600), including replacements. This is not a power-loss durability guarantee; forced
process termination may leave a temporary file for later cleanup.

`pdffill fields` now prints checkbox states and dropdown options. Use listed export
values for dropdowns; checkbox states accept `/Yes` or `Yes` when `/Yes` is listed.
Invalid states/options fail before output is written. Editable combo boxes can accept
custom text. Read-only fields, pushbuttons and unsupported types such as signatures
are rejected. Before reporting success, filling checks the writer's logical values
against the requested values; saved-file readback remains necessary.

Pixel-lane readiness also requires an unlocked console session. `doctor --lane
axlocate` and `doctor --lane axmouse` distinguish a locked screen from missing
permissions. OCR refuses capture and mouse actions refuse posting when that session
check fails; neither attempts to unlock the Mac. Mouse `pos` remains a read-only query.

## Structured browser tasks and resume (opt-in)

Use this checkout's entry point with an existing tab ID:

```sh
.venv/bin/skycom --profile winnow do --structured --chrome-tab TAB_ID \
  'Choose the requested options, save, and verify the confirmation'
.venv/bin/skycom task show RUN_ID
.venv/bin/skycom task stats RUN_ID
.venv/bin/skycom task resume RUN_ID --steps 12
```

`task stats` separates measured model calls (checklist, controller, completion and
repeat reviews) from browser observation, preparation, execution and fixed checks.
It reports failed and unfinished operations too. Durations exclude startup, pauses,
journal I/O and other uninstrumented work; hard-killed calls retain an unfinished
marker rather than an invented duration. Visual model work can be inside browser
preparation. Older journals without timing records are marked uninstrumented.

Add `--chrome-profile Travis` to verify the assigned tab against the exact label
in Chrome's Profiles menu. This brings that tab forward, checks the selected
profile, and pins its window as well as its tab and origin. Resume rechecks the
profile; a moved tab or mismatched label is refused. It does not select another
profile, open a replacement tab, change Chrome permissions, or establish which
website account is signed in. `--profile winnow` still selects the model profile;
`--chrome-profile` is the separate browser identity check.

Give a plain-English instruction. There is no required task file or new approval
prompt. The existing task commands and their small catastrophic-command brake are
unchanged. Structured mode drives either an assigned real Chrome tab or an isolated
Playwright tab. Real Chrome supports HTTPS plus loopback HTTP fixtures; Playwright
supports HTTP/HTTPS. Other lanes keep their existing commands. The global
`~/bin/skycom` launcher was subsequently updated on October 12; see the quick start above.

For the fast isolated Playwright lane:

```sh
.venv/bin/skycom browser start
.venv/bin/skycom browser navigate https://example.test
.venv/bin/skycom browser tabs
.venv/bin/skycom --profile winnow do --structured --browser-tab 1 'Your task'
```

Its journal binds the socket, session identity, tab ID and origin. Resume requires the
same live browser session; stopping the browser discards it. Existing Chrome sign-ins
are not shared. The Playwright lane uses trusted clicks on retained element handles;
token storage with `--secret-path` remains specific to real Chrome.

Explicit model context-limit errors trigger up to three retries using shorter
observation copies. Task text, checklist, fixed checks and retained journal observations
stay intact. Completion review omits old navigation handles while preserving page
text, URLs, form state and verified receipts; the action planner keeps those targets. Omitted controls can be recovered with `find`. Other model errors do not
silently select a different model or cloud service. If an assessment quotes evidence
that is not present, the next assessment receives that rejection so it can correct it.

The configured model creates a checklist and chooses structured operations, rather
than writing shell commands. Supported operations include filling text, selecting an
option, setting a checkbox/radio state, native clicking for saved autofill, navigation,
and the existing direct token-storage operation with `--secret-path`. Every action
gets readback. Form controls are prioritized over navigation; a visible dialog
limits observed targets and blocks background dispatch. New controls are discovered
again when a target changes. The controller
records matched values that it wrote itself without exposing pre-existing input values.

The original request remains an explicit required outcome alongside the model's
checklist (without duplicating an identical item). Completion review receives the
original wording and must cover every item. This prevents a shortened checklist
from silently deleting account, collection or recipient scope; the final judgment
still depends on the model's interpretation of retained evidence.

Controller requests include a single-operation JSON schema derived from the current
observation: target references, control types and enabled select values constrain
generation. This prevents malformed batches when the local transport honors the
schema; parsing, fresh-state checks and execution validation still apply independently.
Multi-step synthetic permission grants, account mismatch and interrupted-grant
recovery are covered in the [consent journey diary](diary/2026-10-11-consent-controller-schema.md).

For an additional local check before each mutation, add
`--action-review-profile winnow`. This opt-in reviewer compares the proposed action
with the original task and current page, independently of controller output and
completion assessment. Denial, uncertainty, invalid output or an unavailable
reviewer stops the action before dispatch. A denial returns its reason to the
controller so it can correct the form; a second denial on unchanged state ends
the task, with that count preserved across resume. Uncertainty or invalid review
ends the task immediately. Changed page state invalidates an allow verdict.
The role persists through handoff and resume; it never changes the task or asks
for new approval. Evidence references select original task clauses and page lines.
This is model-interpreted scope checking, not deterministic website-account proof,
and adds a model call plus fresh observation per mutation. Textless pages cannot
be approved by this reviewer. Existing tasks without the flag retain prior behavior.

When the task names a website account, the reviewer now explicitly requires
affirmative account evidence before final submission. Missing identity, matching
permissions, or the correct Chrome profile do not establish the signed-in account.
The Qwen 3.6 27B reviewer passed 15 disclosed action checks and three live
save/recovery and negative-control workflows with this clarification; Winnow
retains known recovery-history errors. These are development results, not general
model admission. See [account-evidence results](diary/2026-10-11-explicit-account-evidence.md).

To configure that optional reviewer when Bertha's Ollama is exposed through a
local SSH tunnel on port 18098:

```bash
./skycom --profile qwen36 configure --provider ollama --model qwen3.6:27b --endpoint http://127.0.0.1:18098
```

Then select `--action-review-profile qwen36` on a structured task. The tunnel and
model service must remain available; configuring a profile does not manage them.

Runs live in `~/.local/state/skycom/tasks/RUN_ID/`, or under `SKYCOM_STATE_DIR/tasks`
when explicitly configured. Journals have owner-only permissions, retain action intent
before dispatch, and allow one writer per run. Resume uses the original configuration,
checks the current tab, and reconciles an uncertain submission before retrying. A closed
tab, unavailable model, or unknowable submission outcome produces a concrete unfinished
result and a run ID; it does not launch a permission dialogue. `task show` includes the
retained instruction and redacted observations, so treat it as private task history.

Optional `--expect FILE` checks can independently specify the result in real Chrome:

```json
{"checks":[{"kind":"chrome","tab_id":123,"url":"https://example.test/saved",
"selector":"#confirmation","text":"Saved"}]}
```

For Playwright, use `kind: "browser"` and omit `tab_id`; structured mode evaluates
the check in its assigned tab even if another tab becomes active.

Chrome checks accept one of `text`, `value`, or boolean `checked`, and require one
visible matching element in the assigned tab at the exact URL. These are read-only
comparisons; model text cannot rewrite them. Passing checks finish the run automatically
without waiting for the model to say DONE. Without a file, checklist completion is
reported as **observed, model-interpreted**, not independently specified verification.
A site confirmation alone is not proof of unrelated backend state.

The model remains configurable using existing profiles and per-run overrides. A model
blocker receives one fresh-state review; genuine inability or repeated refusal remains
visible in the journal. No claim is made that every upstream model will comply with
every instruction. `--decision-endpoint` remains a legacy-mode experiment; structured
mode uses readback and the optional explicit outcome checks.

Structured tasks can select one local alternate with `--fallback-profile NAME`:

```sh
.venv/bin/skycom --profile winnow do --structured --browser-tab 1 \
  --fallback-profile gemma4 'Your task'
```

The alternate must already have a configured loopback endpoint (including an SSH
tunnel). Skycom switches after repeated malformed actions, unavailable inference,
or a repeated blocker/no-progress action. It refreshes the page and records the
reason and model. Task scope, tab/session, expectations and uncertain submissions
remain unchanged; resume retains the selected alternate. Only one handoff is
attempted per task. This does not download/start models or automatically select
the best model, and it does not enable cloud fallback.

Selected model profiles own their inference limits. If a fallback or reviewer
profile omits `model_timeout` or `context_tokens`, Skycom uses its standard
90-second timeout and 8192-token context default, rather than inheriting those
limits from the previous controller. Explicit profile values take precedence.
Thinking overrides likewise belong to each model role: explicit `on`/`off` is
preserved, while omission uses the destination runtime default. Controller
handoffs and resume retain that choice; action and completion reviewers do not
inherit the controller's thinking override.

Add `--assessor-profile NAME` to select a separate local completion reviewer.
For example, `--fallback-profile gemma4 --assessor-profile winnow` lets Gemma4
take over actions while Winnow still reviews outcome evidence. The reviewer must
produce the structured JSON progress contract; a typed classification-only endpoint
is not interchangeable. Its frozen configuration survives resume and controller
handoffs. Reviews name their model in the console and journal. The reviewer has no
execution path, must cite retained evidence for every requirement exactly once,
and cannot change fixed `--expect` checks. An unavailable reviewer leaves the task
unfinished without silently switching models. Without this option the controller
also performs completion review, as before.

Named structured clicks also receive a repeat review after a previous click on
the same page has an acknowledged receipt and readback. Skycom checks fresh state
before another click, distinguishes persistent failures from useful retries, and
reviews completion after an approved retry. First clicks incur no repeat-review
call. This remains model-interpreted, with action identity and evidence limits;
see the [named retry diary](diary/2026-10-11-named-click-retry.md).

## Experimental visual control

Experimental visual control is available for structured Playwright tasks through
`--visual-endpoint http://127.0.0.1:PORT`. It requires an already running compatible
local grounding service or SSH tunnel. The controller may choose `visual_click`
with a target description; Skycom captures the assigned tab and asks the specialist
for coordinates. Response identity, image hash, dimensions and bounds must match.
The browser rechecks screenshot freshness before a single-use click. Visual actions
receive immediate completion review to avoid repeating a successful click.
The browser service retains visual execution receipts so a restarted controller
can recover an acknowledged click without repeating it. Receipts last only for
the live page/session; missing or incomplete receipts leave the action uncertain.
Local completion and repeat reviews request schema-constrained JSON, then validate
the returned evidence independently. Model interpretation can still be wrong.
Before repeating a recent acknowledged visual target with the same normalized
description, the selected assessor reviews fresh page evidence and the task.
This can decline an unchanged failed Save while allowing a requested second zoom
step. It remains model-interpreted and does not catch every paraphrase or older action.
Use the refusal-capable grounding prompt: the service reports `found:false` without
coordinates when it cannot locate a target. Repeated misses for the same target on
an unchanged observation produce an unfinished result instead of more clicks.

The service prototype is `bench/grounding_server.py`, launched under `storage run`;
it is not bundled as a default inference runtime. Named controls remain preferred.
This mode is opt-in, supports only the isolated Playwright lane, and does not launch
services, download weights or alter shared profiles. Development evidence includes
successful and failed canvas tasks and interrupted-controller recovery; the
[regression diary](diary/2026-10-11-visual-regression-matrix.md) records the full
denominators and failures. Broad visual-control reliability remains unproven.
See `diary/2026-10-11-visual-controller.md` for setup state and limitations.
For explicit service startup, revision-aware health checks and a foreground SSH
tunnel, use `scripts/grounding_runtime.py`. The tested Bertha commands and dependency
requirements are in [the runtime diary](diary/2026-10-11-grounding-runtime.md).

## Model archive and capacity management

`skycom storage reclaim --peak-bytes N` makes room on the fast tier when needed.
It considers managed copies in usage-recency order, skips active leases, and removes
a copy only after re-verifying its matching retained archive and local contents.
It checks actual free space after each removal; deletion does not guarantee released
space on a snapshotting filesystem. It returns nonzero if admission remains
impossible and reports any copies removed. Unmanaged originals remain untouched.
`storage fetch NAME --manifest FILE --reclaim` opts into the same cleanup before
download. It first checks archive capacity and records a reclamation receipt beside
the storage configuration before starting network transfer. The receipt survives
a later download failure. Default fetch still refuses insufficient capacity without
removing anything. Usage
recency is recorded by `storage run`; older copies fall back to existing timestamps.

Add `--archive` to fetch to require a verified retained copy before acquisition
reports success. Combine `--reclaim --archive` to make room and retain the download
in one locked operation. Archive capacity is checked before download. If the archive
step later fails, the verified fast copy remains, an acquisition receipt records
the incomplete step, and the error supplies `skycom storage archive NAME` for recovery.
The fast copy is not automatically pruned after retention.

Run `skycom storage` on the host physically attached to the drives. On Bertha, the
configured fast store is `/Volumes/T7/Model-Library/Skycom`; the archive follows the
existing drive convention at `/Volumes/TM-ML-WORLD/ML-World/models/skycom`.

```sh
skycom storage status
skycom storage inventory
skycom storage admit fast --peak-bytes 10000000000
skycom storage archive bosun-v3.1-1.7b
skycom storage restore ARCHIVE_ASSET_ID --name model-working-copy
skycom storage verify ARCHIVE_ASSET_ID
skycom storage run model-working-copy -- COMMAND ARGUMENTS
skycom storage prune model-working-copy
```

On a new host, configure explicit roots with `storage configure --fast PATH --archive
PATH`. Configuration records mounted-volume UUIDs; a missing/replaced drive never
falls back to the internal disk. Defaults leave the larger of 200 GiB or 15% free on
the fast store, and the larger of 500 GiB or 10% on the archive pool, plus the remaining
quota of any shared backup volume. Defaults live in `~/.config/skycom/storage.json`
(`SKYCOM_STORAGE_CONFIG` can select a separate configuration). No backup quota or
partition is changed. `admit` is a capacity estimate, not a persistent reservation for
an external downloader.

Archive and restore serialize under a configuration lock. They check capacity before
copying, recheck volume identity and capacity during transfers, and write an incomplete
folder until destination file sets, sizes and SHA-256 hashes verify. Completed files
in interrupted transfers can be reused after verification. Original folders are
preserved. Content-derived asset IDs keep different model revisions separate; original
provenance files are copied as part of the asset. Byte-copy integrity does not by itself
establish model quality or authenticate an upstream publisher.

`inventory` lists sizes and recorded manifests without rehashing every model. Use
`verify` for a fresh content check. `run` holds a shared model lease until its foreground
command exits; the child also inherits the lease descriptor. `prune` removes only a
managed restored copy, takes an exclusive lease, and freshly verifies both its contents
and a retained archive first. Existing original folders are ineligible. Other consumers
must also use `run` for their use to be protected. This version does not automatically
evict models or manage arbitrary conversion processes and their caches. The repository
benchmark download scripts for Winnow, d1, Decider and Bosun now use managed acquisition;
run them with the installed Skycom Python environment. Existing model destinations
are refused rather than overwritten. External copies of older scripts remain unmanaged.

New pinned sources use `skycom storage fetch NAME --manifest source.json`. The source
JSON has `version: 1`, an immutable hexadecimal `revision`, and a `files` list. Each
file specifies `path`, public HTTPS `url`, exact `bytes`, `digest`, and optional
`algorithm` (`sha256` by default, or `git-blob-sha1`). Fetch bypasses SDK caches,
checks the configured reserve while streaming, verifies source hashes, and publishes
only the complete folder. Retries reuse verified complete files and resume partial
files when the server returns the exact requested byte range. Servers that ignore
Range trigger a full-file restart; mismatched ranges are rejected. Complete hashes
are always checked before publication. The supplied source manifest must come from
reviewed upstream metadata.

Local multi-run evidence website: `.venv/bin/skycom bench observatory` → http://127.0.0.1:8046. See [Observatory documentation](docs/observatory.md).


For an ordinary task that should use only reviewed recipes, add
`do --promoted-procedures TASK`. Skycom enforces durable, promotion-gated recipe
execution in code; the model still selects the recipe and fills observed bindings.
This opt-in mode rejects raw tools and shell composition. It permits read-only
recipe/task inspection and resumes only tasks already bound to promotion.

### Active tasks and idle sleep

On macOS, session-wrapped tasks (including ordinary `skycom do` and structured controller sessions) hold `caffeinate -i` while running. The owned helper stops when the task returns or raises; `-w` also ties it to the parent process lifetime. Set `SKYCOM_KEEP_AWAKE=0` to opt out. This does not cover every standalone utility invocation.

This prevents idle system sleep only. It does not keep the display lit, disable locking, unlock the Mac, or provide a privacy cover. A locked screen does not stop all work: our controlled test passed shell calculations and a direct AppleScript getter, while Calculator accessibility discovery failed. Unknown lock signals remain unknown. See the [desktop lock findings](diary/2026-10-15-desktop-lock-decisions.md).

## Architecture Labs

`skycom labs list` shows frozen approaches. See [LABS/README.md](LABS/README.md) for isolated campaigns, pinned Harness² integration, measured limits, and the remaining qualification gates. Observatory `/labs.html` presents the results separately from Foundation coverage.
