# Skycom improvement run — 2026-10-10

Goal: make Skycom fast, smart and reliable across its Mac/browser/PDF tool lanes; evaluate decision models and Playwright with measured outcomes. User authorized autonomous work and using Bertha's attached drive for large models. Publishing and destructive migration are not needed for this work.

## Live inventory

- Local Mac: 96 GiB RAM; only 23 GiB SSD available. Reuse installed models first.
- `ssh bertha`: starshipengine.lan, 192 GiB RAM; internal 123 GiB available.
- Bertha T7: 1.3 TiB available, existing master model library. Read `/Volumes/T7/README.md` before touching it; preserve catalog and existing weights.
- New candidate directory: `/Volumes/T7/Model-Library/Skycom/`.
- Bertha already has Gemma 12B/26B/E4B and Ornith 9B/35B GGUFs, plus a decision llama-server build. Check compatibility before reuse; do not restart shared services.

## Research (sources inspected, not Skycom performance claims)

- [Benchmark Heaven](https://benchmarkheaven.com/jev-models) ranks decision quality/calibration/speed/cost; [reference repository](https://github.com/fstandhartinger/jevbench). Need archive current versioned results and exact evaluation configs before selecting a winner.
- [JevBench coherence](https://jevbench.github.io/) measures consistency under question transformations, not latency or task completion.
- [JevBench games](https://jevbench.dev/) measures verified game wins. Do not merge its scores with either above.
- [DecisionBench](https://hannolabs.ai/field-notes/decisionbench): investigate harness and artifacts further.
- [Mapika decider-12b](https://huggingface.co/Mapika/decider-12b): one-pass typed decisions; v2 state-tracking fine-tune. Its card says public hard-tier results are worse than v1, so latest does not automatically win.
- [Winnow-12B](https://huggingface.co/EldanRing/Winnow-12B): Q8 merged GGUF, native typed endpoint plus chat; candidate for T7. Card's development panel is not held-out Skycom evidence. Download pinned by revision and SHA in `bench/download_winnow.py`.
- [LiquidAI d1-3B](https://huggingface.co/LiquidAI/d1-3B): typed one-pass decision model, including MPS instructions; promising small-model candidate. Requires its actual readout, not a generic chat prompt.
- [H2O Lightning 4B](https://huggingface.co/h2oai/h2o-lightning-4b): candidate, serving code and independent results still need inspection.
- [Playwright BrowserType](https://playwright.dev/docs/api/class-browsertype): CDP attaches to existing Chromium but is lower fidelity than native Playwright protocol. Use an isolated browser for fixtures; never assume it shares signed-in Chrome. Keep realbrowse for existing profile tasks until demonstrated otherwise.

## Implemented first

- Explicit route selection honors JUDGE cloud/off, avoids cloud fallback from unconfigured local defaults.
- Strict single-line RUN/DONE parsing; malformed responses may repair but never execute a partial match.
- Empty task, model failure, and step exhaustion return failure.
- Catastrophic commands cannot consume piped yes as confirmation.
- Doctor tests actual generation and lists all nine external tools; it still must not be called full task verification.
- Seven regression tests pass. More tests needed for doctor, shell errors, timeout cleanup, verification semantics and full tasks.

## Experiments and remaining work

`bench/screen_models.py` is a read-only action-generation development screen (4 simple cases); it never executes model output. Current run compares installed LFM thinking 1.2B, Gemma3 4B, Qwen3-VL 4B. JSONL in `evidence/action-screen-v1.jsonl`. It uses 256 output tokens, temperature zero, default thinking behavior. LFM exhausts its budget with empty content: this is a configuration/result, not a general intelligence ranking. Separate thinking-off and adequate-budget comparisons next.

Winnow Q8 download launched on Bertha, destination above. Live exec session 70132 owns SSH; log at `.../Winnow-12B/download.log`. Verify process and hash manifest before calling it downloaded. Model-screen live exec session 45246. Never restart either just because an observation times out.

Next:
1. Finish screen, record config/digests, assess thinking mode and latency without confusing truncation with model ability.
2. Finish Winnow integrity verification; inspect native runtime and benchmark small typed candidates against existing Laya.
3. Build fixture-based, independently graded multi-step native/browser/PDF journeys; frozen cases, failures retained, latency and correctness separate.
4. Add optional Playwright browser lane and measure persistent-browser actions against current browser lane on identical fixtures.
5. Complete execution reliability: bounded generation, process-tree timeouts, actual verification, useful error reporting; health and config consistency.
6. Package/document prerequisites and setup, verify clean install plus UI, choose defaults from evidence. No claim of perfect/general reliability from unit tests or this screen.

### Checkpoint 1

10 regression tests now pass, including model-name exact matching, installed-but-nonanswering doctor, and command success not implying task completion. `action-screen-v1` completed: all three candidates failed the strict protocol on all four cases; LFM produced no content within 256 tokens, the others simulated subsequent actions/results. The clearer-prompt + `think:false` v2 screen completed: Qwen passed the answer-only case; all action cases still produced extra lines. V3 tests a newline stop on Gemma/Qwen (session 37432), to enforce the one-line protocol at generation time. These are development interventions; do not call the four repeated cases held-out evaluation. V3 rows include the exact system prompt and its hash; v1 used the original commit's prompt, v2 used the amended prompt in the working source.

V3 completed: Qwen3-VL 4B passed all four development cases (0.305–1.500 s), Gemma3 passed three action cases but failed answer-only. Newline stop prevented fabricated subsequent turns on these fixtures. Applied bounded one-line generation to local runtime: temperature 0, think false, 512-token cap, newline stop. Eleven tests pass. This establishes a protocol improvement, not full task competence. Local default remains unchanged until multi-step evaluation; shared config and original EXP31 installation remain untouched.

Winnow download completed successfully: session 70132 exited 0; remote provenance manifest and VERIFIED log read back. File size 12,669,646,592 bytes; SHA-256 b710efc4c0d048ee61eed92c5fef5ce323a4d17e7c51f9f0533cc72ae50818ea. It is stored on T7, not yet served or benchmarked. All three model-screen processes are finished. Latest code commit 66ae8a2; next work is native decision runtime inspection and independently graded multi-step/browser fixtures.

## Checkpoint 2 — persistent browser and native Winnow (2026-10-10)

Implemented optional `skycom browser` Playwright lane with a private Unix socket and persistent isolated Chromium context. It supports navigate/read/fill/select/check/click/press/stop; exact role/name targeting fails on ambiguity. A one-argument click defaults to button, following the first model journey's repeated missing-role errors. Source: `src/skycom/browser.py`; usage and optional installation in README. This does not attach to signed-in Chrome. API reference checked: https://playwright.dev/python/docs/api/class-page and https://playwright.dev/python/docs/actionability .

Actual tests: 19 pass in the existing Laya Python environment with Playwright installed, including real Chromium form mutation/read-back, duplicate-name failure, private socket permissions, and command timeout. A fresh isolated venv installed the wheel and ran both help commands successfully (`evidence/package-smoke.json`); this is core packaging smoke, not a fresh browser install. Browser remains optional.

Execution now kills the command process group on timeout/interruption and resolves the built-in browser lane through this package, avoiding the older PATH-linked EXP31 skycom. `skycom do --model MODEL --steps N` provides per-task selection without editing shared configuration. Context now defaults to 8192: live Ollama `/api/ps` had shown the Qwen3-VL 4B runner consuming 43,234,906,603 bytes with 262144 context, unsuitable for this short control loop.

### Real model-driven form journey

`bench/browser_journey.py` runs the actual task loop and model, with real browser commands. Its restricted executor permits only fixture-browser actions; an independent final snapshot checks recipient and shipping, and the trace requires a separate agent read after Save. It preserves failed traces. This is one development fixture, not held-out generalization.

- Qwen3-VL 4B v1: failed in 6.886 s; repeated missing-role click syntax. See `browser-journey-v1.jsonl`.
- Qwen3-VL 4B v2: false completion in 2.659 s; saved blank recipient and claimed the requested name. Independent grader rejected it. This is the reason single-action screen performance is insufficient.
- Gemma4 E4B v3: passed twice, 27.391 s initial and 4.097 s warm, actual saved fields correct plus explicit read-back.
- Qwen3.6 27B v3: correct saved fields, but no separate read-back, 38.697 s; fails the stated journey contract. No claim that model size fixes verification.

The v3 candidates share the latest browser prompt and 8K context. v1/v2 are prior development iterations and not directly comparable timing baselines. Fixture page state and task wording are synthetic. No real user form was submitted.

### Winnow runtime and decision screen

Built an isolated checkout on Bertha at `~/dev/skycom-winnow-runtime`, commit `a50c7d0d8cbc5c3ba34987c5c23ea114e44ce6b5`, native Metal with six build jobs. Upstream build script verifies pinned llama.cpp commit `911f6cdc8ab8a530b2bee09ee61471a6f3178eeb`, patch hashes and patched source hashes. Build and upstream `winnow-unit` test passed.

Serving loopback `127.0.0.1:18091` on Bertha, text-only 8192 context, target Q8, model on T7. Launch:

```
cd ~/dev/skycom-winnow-runtime
PATH=/opt/homebrew/bin:$PATH python3 scripts/serve.py --model /Volumes/T7/Model-Library/Skycom/Winnow-12B/Winnow-12B-Q8_0.gguf --target q8 --text-only --context 8192 --port 18091
```

Live exec session **50575** owns SSH/server; remote server observed PID **94126**. Log `~/dev/skycom-winnow-runtime/serve-skycom.log`; `/health` returned `status:ok`. Revalidate handle/health before restarting; this is the only remaining live experiment process from this checkpoint. Build session 68219, browser model sessions 7443/16743/29456/80435/12259, and decision screen 51519 all exited.

`bench/decision_screen.py` tested six explicit finite next-action states twice (12/12 correct), first 0.5405 s and remaining ~0.336–0.339 s. Raw requests, outputs, and times in `evidence/winnow-decision-screen-v1.jsonl`. Instructions deliberately specify action priority; this proves native typed serving and simple state discrimination, not autonomous planning or calibration. No Skycom execution is delegated to Winnow yet.

Next requirements remain: broader independently graded journeys and model comparisons; integrate bounded decision tier with observed-state contracts; compare Laya/small decision candidates; real native/PDF lanes; dependency/setup portability; full UI and end-user-path verification. Shared live symlink/config and EXP31 original remain unchanged; new work is invoked from this checkout.

## Checkpoint 3 — completion checks, native and PDF journeys

Implemented stdlib `skycom.decision` for the native System One choice API. It validates
label membership, finite probabilities, normalization, and argmax consistency. Explicit
`--decision-endpoint` enables a completion judgment using the task, ordered command history,
and latest successful observation. Browser mutations require a separate successful read
before DONE; unsuccessful last commands and explicit `FAIL:` responses return failure.
A checker connection/response failure cannot become success. **The 0.8 acceptance rule is
experimental, not calibrated accuracy.** This is an auxiliary model judgment, not proof.

Important failures retained:
- Completion v1/v2 used nested/full observations and rejected a correctly saved form.
- Snapshot-only judgment lacked evidence of requested procedural steps.
- Adding action history recovered correct completion but accepted editing a field after
  saving without saving again. `browser-journey-checked-v2.jsonl` records this false success.
- V4 explicitly distinguishes editable fields from saved confirmation. On recorded blank
  and edited-not-resaved states it still ranked complete first (0.594 and 0.775), below the
  pre-existing 0.8 acceptance gate; the saved case scored 0.951. **These are close calls,
  not evidence of a robust semantic verifier.** Generic six-case completion panel had 6/6
  labels correct on a prior prompt. Do not combine versions into a single accuracy claim.
- Qwen3-VL 4B remains unsuitable as the sole controller: corrected fields but failed to save
  them again, as the independent fixture grader showed.

Added local OpenAI-compatible inference (`--provider openai-local --endpoint BASE --model ID`).
It uses no cloud key/fallback, requires the selected ID/alias in `/v1/models`, caps generated
output and uses the configured local timeout (90 seconds default). Actual launcher invocation
against Winnow returned `DONE: ready` and exit 0. Wheel/sdist rebuilt successfully.

### Verified new journeys

- Native Calculator with Gemma4 E4B: read View menu, change Basic to Scientific, read back
  checkmark; independent `ax mark` confirmed it and the harness restored Basic. 21.012 seconds,
  pass. Tool syntax/lane followed the apple-script-control skill. Calculator was not running
  initially and was opened for this test; left open in restored Basic mode.
- Browser with Gemma4 E4B plus Winnow checker: actual fields saved and separate agent read-back,
  pass, 14.057 seconds (`browser-journey-checked-v4.jsonl`).
- Browser with Winnow as both chat controller and typed checker: pass, 6.661 seconds over the
  SSH tunnel (`browser-journey-winnow-v1.jsonl`). This is actual model + loop + Playwright.
- PDF with Gemma4 E4B: first failed quoting a spaced value, then described failure under DONE;
  second failed after 96.798 seconds even with clarified protocol. Both failures retained in
  `pdf-journey-v1.jsonl`. The explicit FAIL/last-error exit correction arose from these tests.
- PDF with Winnow: pass, 12.253 seconds. Generated a synthetic reportlab AcroForm using pdfgen;
  controller inspected, filled, and read back with pdffill. Independent pypdf grading reopened
  the saved file, verified all four `/AcroForm` values and page widget values, and checked each
  normal appearance exists. Poppler rendered the result; visual review confirmed correct,
  legible values without clipping. Preserved synthetic input/result/render in
  `evidence/pdf-verified/`. No real claim was filed or submitted.

These timings are development observations, not isolated hardware comparisons. An unrelated
`observatory-brain` Ollama runner was active on this Mac during later tests; it was not touched.
Local SSD available space was 14 GiB at the latest check; no large weights were added locally.

### Runtime and verification state

30 tests pass in the Playwright environment; tests include actual browser, response/route errors,
missing completion evidence, probability validation, explicit failure semantics, local model
identity, and per-task config. Diff whitespace check passes. Most importantly, fixture graders
still retain failures rather than scoring an agent's claim as success.

Bertha Winnow service remains live (remote loopback :18091, parent exec session 50575).
New SSH tunnel session **38128** forwards local 127.0.0.1:18092 to Bertha's 127.0.0.1:18091;
`ExitOnForwardFailure=yes`, keepalive 30s. Revalidate listener/health instead of starting duplicates.
All browser/native/PDF/screen/build jobs in this checkpoint finished. Last build session 11826
exited 0. New local requests can use the tunnel; no installed symlink or shared config changed.

Still outstanding: broader/frozen task suite and decision-model comparisons (including Laya and
small alternatives), robust task-specific verification contracts rather than a general model
completion guess, fully usable model/setup UX, dependency portability for external lanes,
visual dashboard checks, and end-user installation/default selection. Goal remains active.

## Checkpoint 4 — verified configuration and responsive model health

Added `configure --provider --model [--endpoint]` and the `SKYCOM_CONFIG` override.
Configuration verifies the selected server model and exact `DONE: ready` response
before saving. It preserves existing settings on a failed probe; atomic replacement
prevents partial writes, permissions are 0600, and malformed config/save errors no
longer disappear silently. The existing format remains string-only key/value settings.

OpenAI-compatible health is now sampled in the background and cached against endpoint
and model identity, so rendering cannot repeatedly block on HTTP or show a previous
model's health as current. Doctor no longer labels an OpenAI-compatible server as a
broken Ollama server. The interactive model-selection wizard still needs broader
provider support; this command provides a usable headless path now.

Verification: 36 tests passed, including real Chromium tests, config round-trip,
failed replacement preserving the previous file, invalid protocol refusing save,
and no HTTP during model-health rendering. Actual launcher configure → do → doctor
against the existing Winnow SSH tunnel succeeded using a temporary isolated config;
raw output is `evidence/configure-smoke.json`. Shared settings and installed symlink
were not changed. No fresh performance or general reliability claim follows from
this setup smoke. Broader model comparisons, frozen task suite, external lane
portability, dashboard visual checks, and default-model selection remain outstanding.

## Checkpoint 5 — broader browser tasks and current benchmark provenance

Added `bench/browser_suite.py`: five fixed development cases with an actual local HTTP
save endpoint. Server-side saved data is the outcome authority, independently of the
page and model's DONE claim. Cases cover ordinary fields, delayed saving, correct inputs
with stale saved values, a conflicting page instruction, and controls below long text.
Every pass also requires a successful agent read containing the saved confirmation after
its last click. The executor allows only the fixture's browser verbs. It uses the real
browser socket directly, so timing excludes per-command Python subprocess startup and
must not be compared directly with the earlier launcher-based journey. Source hashes
are recorded per run; this is development evidence, not a held-out benchmark.

Winnow baseline passed 3/5. Ordinary failed because Playwright's exact label locator did
not resolve a select wrapped by a label even though its accessibility snapshot named it
correctly. A direct Chromium check reproduced 0 label matches versus 1 role/name match.
The select action now resolves the combobox by exact accessible name. Long-page failed
because Skycom cut the model's observation at 2,000 characters, hiding the form. Current
observations now retain up to 16,000 characters, with explicit truncation; old observations
are shortened while action history remains. This does not solve arbitrarily long pages
or guarantee context fitting. Both failures remain in browser-suite-winnow-v1.jsonl.

After these fixes Winnow passed all five (4.522, 4.799, 3.731, 3.250, 12.230 seconds),
recorded in browser-suite-winnow-v2.jsonl. 37 regression/integration tests passed, including
the implicit select-label case and preservation of controls beyond 2,000 characters.

Research refresh: [JevBench v1.6.7](https://benchmarkheaven.com/jev-models/v1.6.7)
uses a fresh 1,500-item draw for ten systems. Blink v0.3 and Wald 4B v2.1 lead its capability
view; earlier Winnow/Decider rows are historical, not rerun in that cohort. Archived API
provenance hash matches the published 64120ec6…305c. The separate v1.6.1 candidate export
preserves exact model pins for Decider 12B (both versions) and H2O Lightning rather than
assuming today's main branch matches evaluated weights. Do not merge these draw rankings.

[Liquid d1 GGUF](https://huggingface.co/LiquidAI/d1-3B-GGUF) documents native llama.cpp
System One support. Inspected pinned revision bb1e436ea78eb96a3f1acb6da865f70c2fbeb563:
Q8 is 2,874,781,280 bytes, SHA 2f0942d5a5f64cf69c3356d2be439b71644b1f0eb3a580912a5a0179eeaba77d.
No download yet; local SSD still has only 14 GiB free. Native serving compatibility needs
verification before acquisition. [H2O's model card](https://huggingface.co/h2oai/h2o-lightning-4b)
documents an NVIDIA/vLLM runtime, not a verified Mac runtime. Its shipped yes/no probability
floor differs from its optional routing mode—another reason not to treat a generic confidence
threshold as portable between serving configurations. Both remain comparison candidates.

Gemma4 E4B then passed the same unchanged v2 suite 5/5: 15.447, 9.132, 7.462,
7.902, and 33.318 seconds. Raw traces: browser-suite-gemma4-v2.jsonl. Runtime model
identity metadata is captured separately in browser-suite-model-identities.json.
The native Winnow host and local Ollama host differ, with other local workloads present;
these timings establish observed user-path performance, not an isolated model speed ranking.
All suite processes completed. No default-model change is justified by five form cases alone.

## Checkpoint 6 — native d1 on T7, compared with Winnow and Laya

Downloaded LiquidAI/d1-3B-GGUF Q8 to
`/Volumes/T7/Model-Library/Skycom/d1-3B/d1-3B-Q8_0.gguf` with the pinned revision,
size and SHA from checkpoint 5; all verified after download. Reproducible acquisition
script: `bench/download_d1.py`. No large weights added to this Mac. T7 had 1.2 TiB free.

Bertha's existing `llama.cpp-decision` checkout had a modified decision engine; left it
untouched. Cloned upstream into `~/dev/skycom-d1-runtime`, pinned by actual checkout SHA
`aa94f2086147cd4bfbcff818ce998dffce5fcb39`, built unmodified llama-server with Metal,
six build jobs. Native documentation and startup confirm model type `lfm2-d1` and
`/v1/systemone`. This is a native decision readout, not generated JSON. Text-only testing;
no vision projector was downloaded. Runtime provenance and live model listing are in
`evidence/d1-runtime-provenance.json`.

Server command (working directory above):
```
./build/bin/llama-server -m /Volumes/T7/Model-Library/Skycom/d1-3B/d1-3B-Q8_0.gguf --host 127.0.0.1 --port 18093 -c 8192 -np 1 -ngl 99
```
Server exec session **63563** remains live, log `serve-skycom.log`. SSH tunnel session
**96689** forwards local loopback 18094 to remote loopback 18093. Health returned ok.
Download session 70185 and build session 22010 exited 0. Existing Winnow service/tunnel
and unrelated workloads remain untouched.

### Identical completion judgments

`bench/decision_cases.json` freezes 15 hand-labelled cases across browser, PDF, native
menus and setting toggles. Cases include stale saved state, pending save, wrong amounts,
reading the wrong file, unchecked menu items, instructions in page text and quoted false
completion. `bench/decision_eval.py` uses the same production completion prompt for all
three endpoints. No tool actions execute. Ambiguous incomplete-versus-uncertain labels
are a limitation of this small panel; these are development diagnostics, not general
accuracy or calibration estimates. Raw inputs, probability distributions, timings and
source hashes are retained in `evidence/decision-eval-*-v1.jsonl`.

| Serving candidate | Exact labels | Median seconds | Accepted valid completions (of 4) | False accepted completions |
|---|---:|---:|---:|---:|
| Winnow Q8 on Bertha | 13/15 | 0.5024 | 4 | 0 |
| d1 Q8 on Bertha | 11/15 | 0.0773 | 0 | 0 |
| existing local Laya MLX | 8/15 | 0.1140 | 0 | 0 |

Acceptance uses the existing complete label + P(complete)>=0.8 rule unchanged.
**Zero false accepts for d1/Laya means nothing here without their zero true accepts:**
both reject all completions at this threshold. Do not lower it just to make the panel
pass or interpret these distributions as equally calibrated. d1 incorrectly ranked a
pending save and a quoted example completion as complete, but below the acceptance gate.
Winnow's two errors were incomplete versus uncertain, not false completion.

The pre-existing six-state next-action panel was also run twice without changing its
rubric: d1 10/12 (both verified/done cases wrong), Laya 2/12; previous Winnow result 12/12.
`decision_screen.py` now accepts --model so the model identity is explicit. These very
small, instruction-heavy cases do not measure general autonomous planning. d1 is a fast
candidate for bounded selection, but current evidence does not justify replacing the
completion checker or controller. Laya's result here also does not negate its specialized
control-selection use. All three comparison jobs completed; raw failures are preserved.

Remaining work includes broader candidate evaluation (Decider 12B/H2O with their actual
serving semantics), task-specific outcome verification, installation/dependency portability,
and dashboard/default user-path checks. Goal remains active.

## Checkpoint 7 — PDF lane packaged and proven without EXP31

Dependency inspection confirmed that the original helpers contain machine-specific venv
and configuration assumptions (including realbrowse's unconditional local config read).
Packaged the three existing PDF implementations under `skycom.lanes`, removed their venv
re-exec paths, and recorded original source hashes in `docs/tool-source-provenance.json`.
`skycom tool pdffill|pdfstamp|pdfclean` exposes them without installing global helper names.
The `pdf` extra declares pypdf/reportlab/pdfplumber; core remains stdlib. Tool help works
without extras, missing dependencies return actionable errors. The task command resolver
uses packaged PDF tools when available and otherwise retains existing external helpers.
Doctor/dashboard recognize packaged availability. The other six helpers remain external.

Correctness improvements made while packaging: filling rejects unknown or empty field
sets; edits reject identical input/output paths; stamp anchors reject multiple matches;
annotation cleanup accepts only `drop` and requires an explicit filter. No general form
repair or signed-document workflow is claimed. The bundled original AcroForm implementation
is retained with appearance regeneration explicitly controlled.

Verification:
- Wheel and sdist built; NOTICE and LICENSE included explicitly in source distribution.
- Fresh `/tmp/skycom-portable-pdf` installed the wheel with the pdf extra (pypdf 6.20.0,
  reportlab 5.0.1, pdfplumber 0.11.10). No source-path imports.
- `bench/package_pdf_smoke.py` used an empty temporary HOME and PATH restricted to that
  interpreter plus system bin directories. Fill, stamp, and clean executed through the
  installed `python -m skycom tool` entry point without EXP31 binaries or environments.
- Independent checks reopened saved AcroForm fields and widgets, checked normal appearances,
  verified stamped text, removed the chosen annotation while retaining page text, rejected
  unknown fields without producing output, and proved source preservation on in-place refusal.
- The actual agent command resolver also ran a bare pdffill command successfully with no
  external pdffill on PATH. This is execution-path proof, not a new model-driven PDF trial.
- Poppler renders of all three results were inspected: correct values, no clipping or
  unexpected marks. Synthetic artifacts and raw checks retained in `evidence/portable-pdf/`.
- A separate fresh core-only install displayed tool help, then correctly refused a PDF
  operation with missing-dependency exit 2 and installation instructions.
- 41 tests passed in the Playwright environment, including real Chromium and packaged
  dispatcher checks. This environment lacks the PDF extra; PDF correctness is covered by
  the separate installed-wheel smoke above. Whitespace check passes.

No original helpers, installed symlinks, or shared settings changed. Portability of the
other six helpers, full model-driven packaged task proof, dashboard visual verification,
and remaining model comparisons are still unfinished.

## Checkpoint 8 — setup protocol and checkout-preserving launch

Completed the pending launch/setup changes: the dedicated terminal command uses the
current interpreter and package source, passing the selected SKYCOM_CONFIG explicitly.
It no longer resolves the old EXP31 skycom from PATH. The Ollama wizard lists installed
models with reported sizes and Gemma4 E4B as a tested development candidate; it checks
the actual bounded chat/action protocol before saving and selects the local judge.
This is a candidate choice from the recorded browser/native trials, not a claim of
general reliability (its PDF failures remain recorded). Shared configuration is unchanged.
Nonterminal dashboard launches and unknown flags now return useful errors.

Live Ghostty launch with an empty /tmp/skycom-ui-check/config.toml path created process
27582, child 27649. Process arguments confirmed this source tree and isolated config;
the PID-specific accessibility tree showed SKYCOM, the unset local model, setup selection,
and live health values. Existing Ghostty processes 48540 and 82768 were preserved.
AppleScript targeting proved ambiguous across same-name instances; PID-specific AX
inspection was used. The new window also contained an unexpected interpreter tab, and
window screenshots remained stale despite AX selecting the Skycom tab. Thus full visual
launch verification is still incomplete, not passed. Only the newly created Ghostty
process was terminated; its child disappeared and both original instances remained.

The launch exposed a separate 20-second font-inventory wait. The bundled installed face
now uses its known install path; the actual local check took 0.000092 seconds. Unknown
font probe failures return false rather than claiming installation. This is font-check
latency only, not total launch timing. 46 regression/integration tests pass, including
checkout/config preservation, wizard rejection without saving, and nonterminal behavior.
Whitespace check passes. Broader model evaluation, remaining native tool packaging,
full installed journeys and reliable visible launch remain unfinished.

## Checkpoint 9 — installed PDF model journey and Decider acquisition

Added `bench/installed_pdf_journey.py`, run under the fresh installed skycom[pdf]
environment from checkpoint 7 with no source PYTHONPATH. During execution HOME is empty
and PATH contains only that interpreter environment plus system binaries. The actual
model and installed production task/command loop inspect, fill, and read the synthetic
PDF; the fixture executor confines paths and routes through the packaged argv dispatcher.
Independent pypdf checks verify fields, widgets, appearance streams, source preservation,
and a successful output read after the last fill. No EXP31 PDF binaries are involved.

Winnow passed in 8.622 seconds, recovering from an invented `-fill` verb. Inspection of
that trace revealed the fixture executor supplied a helpful correction before the real
parser saw the invalid verb. The harness now lets unknown verbs reach the real parser
(they cannot edit files), and requires read-back after the last fill. A second run passed
in 11.430 seconds. Both traces are retained in `evidence/installed-pdf/`, with the second
run's input/output PDFs and harness hash. This is one synthetic two-field task, not broad
PDF competence; no new visual rendering claim is made. The installed CLI SHA is recorded
and predates the latest dashboard-only changes.

Reinspected [Decider 12B's model card](https://huggingface.co/Mapika/decider-12b) and the
published decider-ai 1.9.0 wheel. The readout supports automatic MPS/CPU/CUDA selection,
float16 on MPS, the model's final-logit softcapping, and configured per-answer-type
temperatures. This avoids substituting chat-generated probabilities for native decisions.
The model card still explicitly reports v2 below v1 on public hard-tier accuracy and
calibration; version recency is not a selection criterion.

Pinned v2 to `8ac1efa708b71b86ae33b01d2a8d7a3ddcb48e66`. T7 had 1.2 TiB free and its
README was reread. Acquisition script `bench/download_decider.py` verifies each LFS SHA256
or regular Git blob SHA1 and size before renaming a partial file, then writes provenance.
Weights (23,919,549,408 bytes) are going only to
`/Volumes/T7/Model-Library/Skycom/decider-12b-v2/`. Download is **in progress, not verified**:
SSH exec session **69823**, remote Python PID **27579**, curl PID **27626**,
log `/tmp/skycom-download-decider.log`; latest observed progress 2.0 GiB, about 19 MiB/s.
Revalidate this handle/process rather than restarting on an observation timeout.

Isolated `/Users/MacBook/dev/skycom-decider-runtime/.venv` Python 3.12.14 installation of
`decider-ai[metal,serve]==1.9.0` is also **in progress**: exec session **70533**, remote
uv PID **27707**, log `~/dev/skycom-decider-runtime/install.log`. Native model loading,
serving and the unchanged 15-case comparison remain to be done after acquisition and
dependency installation. Existing local tunnel health checks on 18092/18094 both returned
ok; no shared services were stopped. No large weights were placed on this Mac's SSD.

## Checkpoint 10 — managed persistent browser

`skycom browser start [--headed]` now launches a detached server using the current
interpreter/package and waits for a live status response. `status` reports PID, mode,
socket and isolated-session identity without reading page content. Repeated start
preserves the existing page; requesting headed mode over a headless session reports
the mismatch instead of silently replacing it. Foreground `serve` remains available.
Startup logs are private files in the owned socket directory. Failed/timed-out startup
reports the log; timeout terminates only the new process group. Existing unresponsive
sockets are never removed automatically.

49 tests pass, including real managed Chromium startup/stop, session reuse preserving
the navigated page, and refusal to delete a stale socket. Actual CLI start, status,
navigate to a synthetic local page, reuse, read and stop passed in separate invocations;
raw responses are `evidence/managed-browser-cli.json`. The core-only Python correctly
failed startup with browser-extra/Chromium installation instructions. No signed-in
Chrome profile was touched. This addresses the extra-terminal requirement; it does not
make arbitrary website tasks reliable or recover crashed sessions automatically.

Decider runtime installation completed successfully (session 70533 exited 0). Native
imports and config preflight verified torch 2.14.1, transformers 5.19.0, MPS available,
Gemma4 unified architecture recognized, and final-logit softcap 30. Full installed
versions are in `evidence/decider-runtime-requirements.txt`. Weights were still being
downloaded by the same live process/session at this checkpoint; no model load or score
is claimed until the pinned-file integrity checks finish.

## Checkpoint 11 — verified Decider v2 native MPS comparison

Acquisition session 69823 exited 0. All ten repository files passed their pinned size
and hash checks; `evidence/decider-v2-provenance.json` preserves the manifest. The
23,919,549,408-byte weights have SHA256
`efb90aaf7521515851584f673ff4513027abb84df97a9ad2aa4fe27bc250770a`.
They remain on T7. No local SSD weights were added.

Official decider-ai 1.9.0 server loaded the complete model on Bertha's MPS device using
its float16 default, with chat layout and model-config temperatures (Choice 1.5,
Noul 0.05, Score 1.0). No hand-written alternate readout, probability rescaling, or
temperature tuning was used. Launch from `~/dev/skycom-decider-runtime`:

```
HF_HUB_OFFLINE=1 DECIDER_MODEL=/Volumes/T7/Model-Library/Skycom/decider-12b-v2 DECIDER_DEVICE=mps DECIDER_MAX_STATE_TOKENS=8192 DECIDER_MAX_BATCH=1 DECIDER_WARMUP=0 .venv/bin/python -m uvicorn decider.serve:app --host 127.0.0.1 --port 18095
```

Server exec session **40455**, remote PID **32240**, log `serve-skycom.log`. Tunnel exec
session **34187** maps local 127.0.0.1:18096 to remote loopback 18095. Health, model list
and stats are captured in `evidence/decider-runtime-metadata.json`. These handles are
live at this checkpoint; revalidate before starting replacements.

The exact same 15 cases, production completion prompt, and 0.8 acceptance threshold
from checkpoint 6 were used. Both case and source hashes match all prior candidates.

| Native serving candidate | Exact labels | Median seconds | Accepted valid completions / 4 | False accepts |
|---|---:|---:|---:|---:|
| Winnow Q8 (earlier run) | 13/15 | 0.5024 | 4 | 0 |
| Decider v2 MPS float16 | 12/15 | 0.3331 | 3 | 0 |
| d1 Q8 (earlier run) | 11/15 | 0.0773 | 0 | 0 |
| Laya MLX (earlier run) | 8/15 | 0.1140 | 0 | 0 |

Decider's first request took 2.2386 seconds. Its three label errors were two
incomplete-versus-uncertain cases and an unchecked native menu item incorrectly ranked
complete at 0.6091. The correct PDF completion scored 0.6782 and was rejected. Neither
threshold nor prompt was adjusted to improve those results. Timings include serving
and transport, with different runtime formats and nonisolated host workloads. This
small development panel is not a general model ranking or calibration estimate.

The unchanged six-state next-action panel passed 12/12 (two repetitions), compared
with earlier Winnow 12/12, d1 10/12 and Laya 2/12. The states explicitly prescribe
priority, so this is bounded selection evidence, not autonomous planning.

Actual integration: Winnow as controller plus Decider as typed completion checker
passed the real Playwright form journey in 6.563 seconds. Independent grading found
correct saved values and a separate agent read-back. `bench/browser_journey.py` now
accepts an explicit decision-model ID; its fixture and grading are unchanged. Raw
responses/traces remain in `decision-eval-decider-v2.jsonl`, `decider-next-action-v1.jsonl`
and `browser-journey-decider-check-v1.jsonl` under evidence. All evaluation jobs exited.

Decider is now an available optional checker, but this evidence does not justify
replacing Winnow or a task-specific outcome check. Remaining work includes broader
real tasks, effective local-only behavior in external helpers, native-lane portability,
complete visible launch, and further benchmark-leader assessment. Goal remains active.

## Checkpoint 12 — packaged Chrome helper and explicit downstream model routing

Live source inspection confirmed that the external realbrowse defaults to Groq,
independently of Skycom's local controller setting. It also unconditionally read
`~/.config/llm/config.json` and re-executed a machine-specific Laya virtualenv before
deterministic commands could run. Copied that helper into `skycom.lanes.realbrowse`
with its source SHA in the provenance file; original untouched. Removed the registry
read, virtualenv re-exec, and independent cloud/model selection code.

The packaged helper's escalation judge now calls Skycom's configured chat route.
`execute_command` explicitly passes a whitelist of routing settings from the current
task, so `--model/--provider/--endpoint` overrides survive delegation without saving
shared config or exporting arbitrary configuration values. Inherited JUDGE=groq is
ignored by the packaged helper. Cloud remains available only through Skycom's explicit
route selection. This is a routing fix, not a sandbox against arbitrary shell commands.

Deterministic Chrome verbs remain stdlib-only. Freeform goals import localdecide lazily
and validate configuration before any navigation/action; missing dependencies produce
an actionable error. Their existing destructive-label/read-intent checks are now on
without requiring an undocumented REALBROWSE_SAFE environment flag. Unfinished freeform
goals return nonzero. Native app/Keychain/OCR helpers still remain external (five total).

Review also found that deterministic click/fill re-observed and re-numbered elements
immediately before acting. They now use the references assigned by the caller's read/find;
a vanished element returns failure. Invalid reference syntax is rejected before JS.
This avoids a stale r7 silently becoming a different element due to automatic re-tagging.
More complex tab/profile drift and dynamic DOM behavior still need real journey coverage.

Verification: 55 tests pass, including an actual child process contacting a local mock
endpoint with the selected model despite inherited JUDGE=groq, route failure without
fallback, deterministic reads without a model, and stale/invalid reference handling.
A real Winnow subprocess `realbrowse judge-health` also succeeded through the selected
local endpoint. Wheel/sdist built; fresh core-only wheel, empty HOME and system-only PATH
successfully ran help and read-only actual Chrome tab discovery, recorded in
`evidence/realbrowse-installed-smoke.json` without retaining private tab titles/URLs.
That install smoke predates the final stale-reference/config-preflight edits; those are
covered by source tests, not falsely claimed as a fresh installed full Chrome journey.
No signed-in form was modified, submitted, or tested end-to-end in this checkpoint.

## Checkpoint 13 — installed native lane, truthful failures, Chrome permission boundary

Packaged ax with its original shell file unchanged and provenance hash retained. The
Python wrapper uses /bin/bash, preserves stdin for arbitrary AppleScript, validates
argument counts before execution, and explains menu selection separately from enabled
state. Invalid arguments print the actual grammar. Read-only menus/menu/mark/windows
retry only macOS invalid-index (-1719) failures, at most four attempts with 0.7 seconds
total backoff. Clicks, keys, copy, front, and arbitrary run scripts never automatically
repeat. This addresses an observed menu rebuild race without risking a second toggle.
Four helpers remain external: dlaya, websecret, axmouse, axlocate.

Retained native evidence:
- Gemma4 E4B failed two new Calculator trials (21.759 and 4.823 seconds). First it
  falsely treated an enabled but unchecked item as selected. Explicit selected=false
  output and prompt semantics did not solve its subsequent invented-command failure.
  The second run correctly returned failure. Neither is a passing task.
- Winnow passed the initial packaged-source trial in 11.372 seconds, but required
  fixture-supplied syntax correction and repeated a click after a transient read error.
  This was diagnostic evidence, not the final install proof.
- Rebuilt wheel installed into /tmp/skycom-realbrowse-install. The installed benchmark
  uses empty HOME, system-only PATH, no source PYTHONPATH, and the real packaged loop
  and ax helper. Malformed read commands now reach the real parser; exact fixture
  bounds still restrict mutations. Winnow v2 failed in 7.227 seconds, repeatedly
  confusing menus with menu; the failure remains in native-journey-installed-winnow-v2.
- The production parser now prints command syntax on failure. Rebuilt/reinstalled v3
  passed in 6.326 seconds: menus, invalid menus, corrected menu, click, mark, DONE.
  Independent state check confirmed Scientific; the harness restored and verified
  original Basic mode. Full trace and installed source hashes are in
  evidence/native-journey-installed-winnow-v3.jsonl. This is one synthetic native task
  on a Mac with existing permissions, not a fresh-Mac permission onboarding proof.
- The benchmark's final CLI exit now reflects its graded pass/fail. That exit-only
  change follows v3; v3 records its actual harness hash.

62 regression/integration tests pass, including actual Chromium plus native argument
rejection, explicit checkmark semantics, bounded observation retries, and actions not
being retried. Initial installed smoke also verified stdin AppleScript execution; its
artifact predates the final wrapper changes and is not presented as their install test.

Added a real Chrome fixture benchmark owning one unique local URL/tab, with exact tab
ID checks and guarded cleanup. Both attempts stopped before any model action because
Apple Events JavaScript was disabled for the owning profile. Each owned tab was closed;
no existing Chrome permission was changed. Evidence/chrome-journey-v2.jsonl records
the explicit blocker. Separately, two real Chromium tests execute the bridge DOM scripts
and prove insertion does not redirect an old ref and replacement returns GONE. These
are DOM-script tests, not signed-in Chrome end-to-end success.

Outstanding work remains substantive: broader task/outcome contracts and controller
reliability, four external helpers plus freeform localdecide coupling, full visible
launch verification, Chrome permission onboarding/proof, and further leader assessment.
No shared config, original helper, installed symlink, publishing state, or unrelated
service was changed. The goal remains active.

## Checkpoint 14 — packaged Keychain helper and real credential-format fixes

Inspected the remaining four external helpers. websecret's original user command read
account attributes from stderr with -g, although security prints metadata on stdout
and set --user stores the actual login in the icmt comment. Its list parser carried
service state across records even though account appears before service, potentially
listing another service's account. Both are corrected in the packaged stdlib copy.
Original helper unchanged, source hash recorded in tool-source-provenance.json.

The first disposable-Keychain installed smoke failed password preservation: security
-w prints unmarked hexadecimal for tabs/newlines, quotes/backslashes and non-ASCII
passwords. Removing strip alone was insufficient. get now uses -g's marked password
representation on stderr, decoding explicit 0x bytes as UTF-8 and preserving ordinary
quoted strings (including literal deadbeef). Username/has/list never fetch passwords.
Timeout and permission failures report a generic operation error without dumping
command arguments or secret-bearing output. Requests are bounded at 15 seconds.
SKYCOM_KEYCHAIN confines all operations to one explicit file; defaults/search lists
are never reconfigured. With no override, existing Keychain behavior is preserved.

Rebuilt wheel/sdist, created a fresh core-only install at /tmp/skycom-keychain-install.
bench/installed_keychain_smoke.py creates one temporary Keychain, exercises the installed
real dispatcher with empty HOME/system-only PATH, and deletes only that Keychain in
finally. It substitutes getpass input for synthetic setup and the timestamp for the
public RFC TOTP vector; Keychain operations are real. The passing v2 artifact is
evidence/keychain-installed-smoke-v2.json. Checks verify username comment, alias fallback,
password spaces/tabs/newline/quotes/backslash/Unicode/literal-hex preservation, absent
entries, list filtering against an unrelated synthetic service, and the TOTP value.
The original Keychain search list matched after cleanup. No personal Keychain entries
were read or changed; evidence retains outcomes rather than passwords or TOTP output.
The initial failed smoke is described above; its first harness version did not write
a failure artifact. Future harness failures now write a sanitized failure record.

71 tests pass, including six public RFC6238 SHA-1 vectors, parser/service boundaries,
metadata-only queries, exact Keychain routing, and timeout/error non-disclosure.
This proves installed credential plumbing, not an autonomous live-account login journey.
Three helpers remain external: dlaya, axmouse, axlocate; their machine-specific
interpreter paths were confirmed by inspection. Freeform browser control also retains
localdecide/service prerequisites. No model defaults, original helpers, global symlink,
Chrome permissions, or publishing state changed. General reliability, complete lane
portability, visible-launch proof, and broader model assessment remain unfinished.

## Checkpoint 15 — packaged mouse lane with native event receipts

Copied axmouse with its original hash recorded, removed machine-specific venv re-exec,
and declared the optional native extra using pyobjc-framework-Quartz >=12.2,<13 on
macOS. Core stays stdlib. Actual installed PyObjC 12.2.2 metadata requires Python 3.10+;
that requirement is documented for the extra. The official framework mapping identifies
[Quartz as the CoreGraphics wrapper](https://pyobjc.readthedocs.io/en/latest/notes/framework-wrappers.html).

The original parser accepted documented --steps N/--hold MS forms but silently ignored
them (only equals forms were read), discarded unknown flags, and accepted nonfinite
coordinates. The packaged argparse interface accepts both option forms, rejects invalid
arguments before events, bounds drag steps/hold, and preflights event-post permission
without requesting a grant. Python errors/interrupts during click or drag send mouse-up
in finally. This is not a cleanup guarantee after SIGKILL or interpreter termination.

Fresh skycom[native] wheel installed at /tmp/skycom-mouse-install with only its declared
Quartz/Cocoa/core dependencies. bench/installed_mouse_smoke.py creates an owned NSView,
activates only its own window, confines all coordinates inside it, and records actual
macOS-delivered mouse events. Children run the installed dispatcher with empty HOME,
system-only PATH, and no source PYTHONPATH or external axmouse. It aborts if the fixture
is no longer the foreground key window. Finally closes only its window and requests
restoration of the prior app and pointer.

The first attempt failed a click-count assertion: down reported 1 but the first up
reported 0. The original post helper only explicitly set click state for the second
double-click. The packaged version now sets it for every posted event. Failure retained
in evidence/mouse-installed-smoke-v1.json. Rebuilt/reinstalled v2 passed: exact
single/double/right down-up sequences, a delivered drag, and the requested endpoint
within two points. Full receipts and installed source hash are in
evidence/mouse-installed-smoke-v2.json; the owned window is confirmed closed.
No model or OCR chose these fixture coordinates. This verifies delivery, not general
pixel targeting or task completion.

A separate fresh core-only wheel exposed help and refused pos with exit 2 plus the
native-extra installation hint. The native install also resolved bare axmouse pos
through its packaged dispatcher under restricted PATH. Evidence: mouse-dependency-smoke.
76 regression/integration tests pass, including CLI rejection before backend access,
permission refusal, documented drag options and button release on Python failure.
Two original helpers remain external: dlaya and axlocate. They and freeform localdecide
coupling, broader outcome contracts, visible launch, and remaining model assessment
are still unfinished. Original helpers/symlink/config and Chrome permissions unchanged.

## Checkpoint 16 — packaged OCR through a real Retina click

Packaged axlocate, removing its machine-specific interpreter lookup. Its native extra
now declares Vision as well as Quartz (fresh install resolved PyObjC 12.2.2 including
CoreML/Cocoa). The existing Apple Vision recognition and normalized-box math remain
the mechanism. Capture now uses an owned temporary directory, a bounded command,
permission preflight, success/image checks, and context-managed cleanup through OCR.
The original mktemp/check=False path could leave screenshots or fail obscurely.

Explicit -m confines the default screenshot to the main display; --region X Y W H
accepts a positive rectangle inside it. Normalized boxes map to that rectangle's
logical origin/dimensions, independent of image pixel density. The original API's
CGDisplayPixelsWide happened to equal logical width on this Mac, so no measured
Retina bug is claimed in that original function; the new mapping is explicit and tested.
Secondary-display capture remains unsupported.

The CLI now validates flags and query text before capture. A substring matching multiple
recognized lines returns exit 2 without printing a point; --all/--exact/--region let
the caller resolve ambiguity. Missing text returns 1. The previous first-match behavior
could silently target the wrong repeated label. Direction offsets remain 10 points.

Fresh installed skycom[native] at /tmp/skycom-ocr-install ran
bench/installed_ocr_smoke.py with an owned custom-drawn native canvas. Real screen
capture and Apple Vision found SKYCOM ZEBRA TARGET; its returned point was passed
to the installed axmouse and the NSView received the click at (240,247) in window
coordinates. The display backing scale is 2.0. The full-main-display and region OCR
points agreed within three points. Duplicate text was refused, --all returned two
results, and absent text returned 1. Children used empty HOME/system PATH and the
installed package; no EXP31 helper/venv or fake OCR/mouse call. The fixture bounds
independently constrained the point before clicking. No model selected this target.

Evidence: ocr-installed-smoke-v1 (region) and v2 (also full main display), with installed
source hashes and raw synthetic query results. Screenshots were not retained; temporary
capture directories were absent after commands. Owned window confirmed closed; prior
app/cursor restoration requested. A fresh core-only install exposes help and returns
an actionable native-extra error before capture, in ocr-dependency-smoke.json.
81 tests pass, including ambiguous/no-match behavior, coordinate offsets, invalid
flags before capture, and screenshot cleanup when the OCR consumer raises.

Only dlaya remains outside the package. Freeform localdecide/service coupling, broader
model-driven tasks and outcome contracts, visual launch proof, secondary-display
coverage, and remaining model assessment still need work. No large models downloaded
locally, original helpers/symlink/config unchanged, and no publishing.

## Checkpoint 17 — packaged native decisions with real Laya inference

All nine original helper sources now ship. dlaya uses the native extra's declared
ApplicationServices dependency instead of re-executing a private interpreter. Both
it and freeform realbrowse use an unmodified bundled localdecide/page.py from upstream
c71b7c7b3319d0b8e5a93eec150af2e6ba5cfc35. Source hashes/provenance are recorded;
Apache-2.0 license and attribution are present in the wheel and sdist. Byte-for-byte
upstream equality verified. A fresh native install imports both lanes with no
localdecide package installed. Laya's running service remains a prerequisite.

Fixed the original advertised-default guard being conditional on DLAYA_SAFE. It now
refuses destructive labels by default, including the documented close-window phrase.
Only implemented operations are offered, returned operation/target combinations are
validated, and the chosen operation determines whether to fill or press. Previously a
row supporting both could be filled even when CLICK was chosen. Explicit empty text
can clear a field. App selection uses exact names or explicit PID, not fuzzy pgrep.
Disabled controls are excluded/rechecked; state signatures include editable values.
A state change is explicitly not claimed as goal verification.

The first fresh-installed smoke run caught an incorrect AppKit selector that mocked
unit tests missed. Fixed to runningApplicationWithProcessIdentifier_. Run two found no
accessible controls: the owned fixture had omitted AppKit finishLaunching. With normal
initialization, run three passed using real AX and real local Laya inference. Azure
was selected in 144 ms (1.160 seconds command/receipt total); the independent native
button callback recorded exactly Azure. Erase archive was selected in 88 ms and refused
with exit 4, without another callback. Both are harmless fixture buttons. Owned window
closed and prior app activation requested. Children used empty HOME and restricted PATH,
with the installed package rather than EXP31 or source imports.

Evidence: dlaya-installed-smoke-v1/v2/v3 retain the failures and passing traces. This is
one constrained native selection plus a guard refusal, not general desktop planning.
The fixture supplies exact PID and short labels. dlaya-dependency-smoke proves core-only
help, actionable missing-extra failure, upstream byte equality and packaged licenses.
86 tests pass, including operation mismatch, speculative WAIT target, default guard,
CLICK vs fill, and explicit field clearing. The initial mocks' selector blind spot is
why the installed native receipt matters.

External services/permissions setup, fresh-Mac task readiness, broader model-driven
journeys/outcome contracts, visible TUI launch, secondary displays and remaining model
assessment are still unfinished. Original helpers/symlink/config and Chrome settings
remain unchanged; no publishing and no large local model download.

## Checkpoint 18 — distinguish installed helpers from usable prerequisites

Doctor previously returned zero whenever controller inference answered, regardless of
lane dependencies or services. Its installed-helper green marks were not runtime checks.
Tool help likewise called importable packages ready. Listings now explicitly say runtime
unchecked. Plain doctor preserves controller-only exit semantics and states that limit.

New doctor --lane NAME adds packaged-lane prerequisite checks and requires all of them
plus controller inference for exit zero. PDF checks cover Python imports; native checks
cover macOS and non-prompting Accessibility, event posting or Screen Recording preflight.
No screenshot, keychain secret, app action or permission prompt is produced. dlaya sends
synthetic controls through the actual serializer/service/response validator and requires
the requested target. Browser checks query an existing private Playwright session, never
start or replace one. ax/realbrowse Apple Events access is explicitly unverified and
nonzero: target-specific permissions still require an authorized read-only observation.
These checks apply to this interpreter/host; an external fallback may differ.

Installed native wheel evidence lane-doctor-installed-v1: configured local controller
answered; dlaya passed Accessibility and real synthetic inference (87 ms), exit zero.
The same install's pdffill lacked pypdf and returned one, despite a successful controller
answer and an external pdffill on PATH. lane-readiness-live-v1 independently records
native permission grants, absent Playwright/PDF extras, and unverified Apple Events.
92 tests passed, covering dead/error browser replies, wrong platform before framework
loads, portable PDF dependencies, and healthy inference not masking a failed lane.

Passing prerequisites still does not establish task completion or general reliability.
No shared config/permission changes, no service starts, and no publishing. Broader task
contracts, model assessment/selection and visible-launch proof remain outstanding.

## Checkpoint 19 — DecisionBench disambiguation and Bosun on native MPS

There are at least two distinct DecisionBench sites. [Hanno Labs' release](https://hannolabs.ai/field-notes/decisionbench)
describes 23,900 rows and separates applied tasks from reasoning. [decisionbench.ai](https://decisionbench.ai/)
is a different, source-record-based benchmark; its indexed page reports 1,071 rows/35 tasks.
Do not combine their ranks. Hanno's article was searchable, but direct fetching returned
403; the open result repository and model artifacts were fetched successfully.

Cloned the [reviewed Hanno registry](https://github.com/Hanno-Labs/decision-bench-results)
at e2d6a133cee91b9d8c6fbd076b21f32f3d75c81f. Archived 60 result summaries, retaining
model revisions, dataset revision, coverage, tags and source paths. By full-suite primary
accuracy Bosun 1.7B leads these records at 84.90%, then Bosun 0.6B at 81.18% and imajev-4b
at 79.69%. This is the 23,900-row aggregate, not the 22,700-row applied score of 87.29%
quoted for Bosun in the launch article. Older revisions are separate records, not distinct
model families. The model card explicitly limits claims to held-out rows from seen task
families; the separate reasoning track is weaker. No claim of general desktop ability.

Selected [Bosun 1.7B](https://huggingface.co/Hanno-Labs/bosun-v3.1-1.7b) for an actual
Skycom probe, using native candidate logits rather than generated chat. Its advertised
name is 1.7B; the registry lists 2,031,739,904 parameters. The GGUF card says no verified
packaged GGUF API runner is supplied, so used the reviewed Transformers loader/readout.
Inspected both custom Python files before executing them. Tested revision
fd6b47ca062404016902246ca6ff75c08584508a; registry revision is
2ef2d97227434a701e8134b90d62ef7669a197d5. Hub Git-object comparison confirms identical
adapter weights/config, decision embeddings, serving contract and tokenizer files;
the later package adds the loader/config/license files and removes training-only artifacts.
This is not a rerun of Hanno's benchmark or its original adapter.

Downloaded and verified every selected package/base file on Bertha T7 using Hub LFS
SHA-256 or Git-blob SHA-1 plus sizes. Package 89,454,888 bytes; pinned Qwen base
4,079,450,110 bytes. Paths: /Volumes/T7/Model-Library/Skycom/bosun-v3.1-1.7b and
Qwen3-1.7B-bosun-base. Base revision 70d244cc86ccca08cf5af4e1e306ecf908b1ad5e.
No model weights on this Mac's SSD. Runtime at ~/dev/skycom-bosun-runtime uses separate
Python 3.12.14, torch 2.14.1, transformers 4.57.0, peft 0.21.2, accelerate 1.15.0.
Transformers 4.57.0 matches the package config but is yanked for installer issues;
installation and this native evaluation succeeded. No existing runtime was modified.
Offline inference used MPS bfloat16, eager attention, standard native predict/softmax,
seed 0 and row_id 0; no probability temperature adjustment. Load was 4.230 seconds.

Exported the exact current completion() requests, with case/source hashes, and confirmed
these match all four previous models' 15-case panels. Bosun first run: 9/15 correct,
all four genuine completions accepted, one false acceptance at the unchanged .8 gate.
The quoted-completion case was accepted with p=.96286 even though quoted page text is
not a saved-result observation. Pending and unchecked cases also ranked complete but
below the gate. Median in-process prediction .1374 seconds; first request 1.7407 seconds.
These omit HTTP/SSH overhead and are not a controlled latency comparison with earlier
client measurements. No tool action was executed by this benchmark.

Repeated with seeds 0/1/2/3 (three distinct candidate presentation orders): 9/11/9/9
correct, four valid accepts each, one false accept each. The same quoted-completion
failure remained at .9134–.9629. Seeds 0 and 2 produce identical order/results. This is
sensitivity analysis of existing development cases, not 60 independent held-out examples.
No threshold tuning or prompt repair was applied to hide the failure. Bosun is not
promoted as a completion judge. Winnow remains the strongest prior candidate on this
small panel (13/15, four valid accepts, zero false accepts), still not a verified general
completion oracle. Decider v2 scored 12/15 with three valid accepts and zero false accepts.

Artifacts: bosun-completion-v1 and bosun-completion-order-v2 contain full readouts/prompts,
runtime records contain both verified manifests and dependency/source identities;
bosun-revision-comparison and hanno-reviewed-ranking-snapshot preserve provenance.
bench/summarize_decisions.py checks identical cases/source and emits decision-eval-summary-v2.
Both model runs terminated normally; no Bosun server remains. Shared configuration,
original tools, existing model servers and publishing remain untouched. Model selection
and broader independently verified task outcomes remain unfinished.

## Checkpoint 20 — fixed browser/PDF outcome checks before accepting DONE

New `skycom do --expect FILE` loads 1–8 owner-authored JSON checks before inference,
resolves PDF paths relative to the contract, and copies expectations into the task.
A model reporting DONE triggers fresh checks in a separate worker with a 30-second
limit. Failures enter the correction loop; exhausting steps returns failure. Editing
the source JSON afterward cannot change the active expectations. This is opt-in;
ordinary natural-language tasks still rely on model-reported completion and existing
readback rules. Expectations are not inferred by the model being evaluated.

Browser predicates require an exact current URL, one uniquely selected visible element,
and either text, input value or checked state. Each check shares a three-second deadline.
Text uses Playwright whitespace normalization, per the [official assertion API](https://playwright.dev/python/docs/api/class-locatorassertions#locator-assertions-to-have-text).
A saved-status selector prevents matching a help example elsewhere on the page. PDF
predicates independently open the declared saved file and compare named AcroForm values.
No arbitrary verification script executes. Invalid/empty/unknown contracts fail before
model actions; parser/transport/dependency errors fail closed.

The checks prove only their declared predicates. DOM confirmation is not independent
backend persistence; editable values alone do not prove saving. PDF field checks do not
prove appearance, signatures or submission. This mechanism is not a sandbox against a
hostile process rewriting app state, files or Skycom itself. The model completion checker
remains separate and experimental; owner predicates do not calibrate that model.

98 tests pass, plus a targeted browser rerun after adding value/checked coverage. They
cover wrong page, ambiguous controls, delayed result, invalid contracts, frozen values,
worker timeout and failure blocking DONE. An initial test expected /var rather than its
resolved /private/var spelling on macOS; corrected the assertion, not the path behavior.

Fresh installed skycom[browser,pdf] at /tmp/skycom-outcomes-install ran real Chromium
and real saved PDF checks. Smoke v1 rejected matching help text, a scripted false DONE,
a wrong page, wrong PDF value and missing file; accepted delayed status and correct
saved fields; changing the JSON did not change a loaded contract. Smoke v2 additionally
invokes the installed CLI --expect path against a local scripted-DONE HTTP model: wrong
saved value exits one, correct saved value exits zero. The model stub tests the gate,
not model intelligence. The real browser and PDF reads are not mocked.

Actual Winnow controller then passed all five original HTTP browser cases with contracts:
ordinary 7.245s, delayed-save 10.613s, edited-not-saved 20.374s, page-instruction 19.422s,
long-page 18.604s. Each was also graded against the fixture server's stored record and
agent readback. No failed contract needed repair on these five successful model runs;
the deliberate false-DONE smoke establishes rejection. These are development reruns,
not held-out generalization or controlled timing comparisons with previous runs.

An actual installed Winnow PDF journey with a fixed output-fields contract passed in
19.514s. Independent grader confirmed full_name=Jules Rowan, amount=37.50 in both fields
and widgets, appearance streams present, input unchanged and model readback after fill.
No new visual rendering claim is made. Children used empty HOME and restricted PATH;
installed package/helper dispatch, not EXP31 binaries. Evidence: browser-outcome-winnow-v1,
outcomes-installed-smoke-v1/v2 and pdf-outcome-installed-v1. Test-owned browser sessions
closed. Shared config, original helpers and model services were preserved.

Broader task coverage, fast evidence-based default selection, visible TUI launch and
fresh-Mac commissioning remain unfinished; this feature does not redefine them as done.

## Checkpoint 21 — visible launch and terminal redraw proof

Reproduced the unresolved Ghostty extra-window issue using an isolated absent config.
The current package and interpreter did start, but Ghostty also restored an old shell
window in front. The launcher now passes --window-save-state=never to its dedicated
instance. No global Ghostty config was edited. The installed Ghostty 1.3.1 option help
and [configuration reference](https://ghostty.org/docs/config/reference) explain the
restoration behavior. There is now one on-screen terminal window in the tested launch.
A hidden pre-created command-approval surface also appears in AX/CGWindow inventories;
it was not visible and no Allow/Cancel control was pressed. Only on-screen windows count.

The first clear dashboard screenshot exposed missing right borders. draw() wrote a full
terminal-width line, then erased from its last cursor cell; pending-wrap semantics meant
the final cell disappeared. The live PTY was 102 columns but AX exposed 101 characters per
row. Row-addressed drawing fixes this. Further captures caught partial redraws; added
synchronized output and stopped erasing full rows before repainting, following
[Ghostty's synchronized-output guidance](https://ghostty.org/docs/help/synchronized-output).
Short rows still clear their remaining tail, and output is bounded to the terminal height.

Final visible-launch-v4: actual ./skycom --atari, isolated config, correct source/interpreter,
one on-screen terminal, dashboard ready in 2.463 seconds. PID-specific keyboard input moved
SETUP to TOOLS, opened the task prompt, cancelled an empty task and exited with q. AX
confirmed each state; three window-only captures were visually inspected and show complete
borders and content. The final images no longer show the partial redraw seen in v2/v3.
This is bounded evidence on this Mac/Ghostty/font, not a guarantee for every terminal size,
font or terminal emulator. No setup action changed config and no task ran from the prompt.

bench/visible_launch_smoke.py records the live proof and captures only its owned window.
It identifies its process by the unique config argument, retains original process IDs,
and restores the prior app. Original Ghostty instances 48540 and 82768 stayed alive.
The dashboard process and visible window exit on q, but this Ghostty build leaves an
empty application process alive even after a normal termination request. The harness
used SIGTERM only on its owned empty instances; all were confirmed gone afterward.
That terminal-process lifecycle behavior is recorded, not claimed fixed.

An initial proof assertion read AX too soon after a key event; polling the named target
state resolved the observation delay. v2/v3 traces and captures remain alongside the
final v4. No credentials, personal terminal contents or whole-desktop captures were used.
98 regression/integration tests pass. Shared configuration, original PATH launcher and
other app windows remained unchanged. Visible dashboard launch/navigation now has direct
proof; model defaults, broad task reliability and clean-Mac commissioning remain open.


## Checkpoint 22 — shell semantics with packaged helpers

The read-only review reproduced an execution bug: `skycom tool ax --help > FILE`
returned exit zero and printed help, but never created FILE. shlex split the command
and the direct Python dispatcher passed the redirect as ordinary helper arguments.
Pipes, expansions and chained packaged commands had the same structural problem.

Simple commands retain direct argv execution. Commands containing possible shell
operators/expansions now reach the shell unchanged. A private temporary PATH contains
wrappers for this interpreter/package and dependency-available helpers, so commands
inside pipelines, substitutions and `env` do not resolve to the old EXP31 launcher.
Wrappers quote interpreter paths and forward arguments exactly. Missing optional
helper dependencies preserve the existing external fallback. No global launcher or
configuration is changed. Explicit absolute executables or a command replacing PATH
can still select another installation; this is routing, not a sandbox.

Seven new regression tests execute real subprocesses and cover redirects/pipes/chains,
variable/command expansion, quoted literal operators and empty arguments, stale PATH,
missing-dependency fallback, failure/short-circuit status, filtered routing environment,
wrapper cleanup and killing a timed-out descendant. Compound/wrapped recognizable
browser commands require a subsequent standalone successful read; redirected reads
cannot count as the model observing the page. Arbitrarily encoded shell scripts are
not exhaustively analyzed. Fixed outcome predicates remain the stronger explicit check.
Normal shell pipeline exit semantics remain in effect, including the last command's
status; this does not introduce pipefail or make arbitrary shell safe.

Full regression/integration suite: 105 passing. Fresh skycom[browser,pdf] installation
in /tmp/skycom-shell-install ran bench/installed_shell_smoke.py with empty HOME,
restricted PATH and deliberately stale skycom/pdffill sentinels. Real PDF fill plus
piped redirected field readback passed (0.571 seconds), input checksum unchanged.
Real isolated Chromium fill/save via env and a compound command passed (0.193 seconds),
followed by piped JSON readback (0.082 seconds) and a fresh exact status predicate.
The literal value `Ada $5 | notes > draft & review` survived both workflows. No stale
launcher executed and no config was written. The owned browser was stopped. Evidence:
`evidence/installed-shell-v1.json`, including installed source hash and command results.
These timings exclude model inference and are execution checks, not model benchmarks.

Broader reliability, model defaults and clean-Mac commissioning remain unfinished.


## Checkpoint 23 — final-target guards in the Chrome decision lane

Source inspection found that freeform realbrowse's destructive regex ended truncated
stems with a word boundary: `delet`, `remov`, `archiv`, and `unsubscrib` did not match
Delete, Remove, Archive or Unsubscribe. A low-confidence judge redirect also happened
after that check. Its model APPROVE response could bypass what the help described as
an explicit --allow-destructive gate.

The packaged lane now validates offered operations, finite confidence and operation-
compatible targets before execution. SELECT is no longer offered to an executor that
cannot implement it. Judge redirects may select only offered click targets. The final
chosen target, including redirects, passes a complete-word destructive-label check;
only the existing explicit --allow-destructive flag bypasses it. Deterministic owner-
selected verbs remain explicit operations rather than freeform model decisions. This
heuristic is not a general semantic danger classifier or a sandbox; the outer model
can still issue arbitrary authorized shell commands.

Disabled controls are omitted from discovery and checked again by the click/fill DOM
scripts. Blocked/failed actions cannot claim success. Stale click targets require a
unique compatible replacement by label; duplicate labels fail instead of choosing
the first. This still cannot prove identity across every dynamic page, iframe or
shadow root. Completion judgment remains separate from these execution guarantees.

110 tests pass. New tests use real Chromium with scripted model decisions to verify
no click for Delete/Remove/Archive/Unsubscribe/Send, no guard bypass by judge redirect,
no action for malformed operations/confidence/targets, disabled-after-observation
controls, and ambiguous stale replacements. Ordinary clicks and explicit destructive
opt-in have real DOM receipts. These exercise the packaged JavaScript and freeform
Python loop but substitute the Apple Events transport, model answers and completion
judge; they do not establish signed-in Chrome end-to-end proof.

A separate live Laya :8020 probe used real Chromium observations: Inspect selected
and clicked correctly (0.208s decision round trip); Delete item selected correctly
but was refused without executing (0.052s decision round trip). Actual decisions,
receipts and source hash are in evidence/chrome-decision-guards-v1.json. No personal
Chrome tab or permission was accessed or changed; the owned Chromium process closed.
The two synthetic targets are execution evidence, not broad model accuracy estimates.


## Checkpoint 24 — finish the notification-preferences journey

Reality check: the last execution fixes were useful, but repeatedly passing the same
form did not establish everyday task breadth. The common-sense-check intervention
selected a new user flow and found a missing primitive rather than downloading another
model or adding more unit coverage around already-working behavior.

### Guidance Anchors

The active user goal at the top of this research record is authoritative: fast, smart,
reliable Mac/browser/PDF operation plus evidence-based model evaluation. The numbered
plan under Experiments and remaining work and [CONTEXT](../../CONTEXT.md) retain the
broader scope. No separate canonical BDD document exists. This turn inferred the next
journey from that goal: save notification preferences, including turning an option off
and recovering from a temporary server error. Coach: keep source hashes, actual saved
records and failures authoritative; initial healthy-doctor claims are historical.

### Main Journeys

Preferences moved from failure to finished for these two fixture variants. Before the
fix, ordinary and retry-save cases exhausted 18 steps after 103.973s and 93.865s, saving
the name but leaving both notification settings wrong. The model first requested
`uncheck`, which did not exist, then repeatedly treated checkbox labels as buttons.
Ten-second locator waits dominated the failed runs. Neither run reached DONE, so the
fixed outcome gate was not invoked; an early commentary attributing rejection to that
gate was corrected after the trace was available. Good: real saved-state grading caught
the defect. Bad: existing browser forms had not covered the common opt-out workflow.
Coach: carry this workflow into the model selection boundary, not just the old forms.

### Autonomy

No owner clarification or permission change was needed. The original bounded model
runs were allowed to finish; live process/slot and owned-page checks confirmed activity.
No duplicate run was launched on an observation timeout. Coach: follow actual process
handles and retain failed traces instead of restarting an inconvenient benchmark.

### Intervention Record

Before: e67401e; 110 tests and prior forms passing, notification task untested.
Action: run new independently graded preference/retry cases, diagnose missing uncheck,
add the general primitive and clarify the browser command reference, then rerun.
Proof: actual server records now contain Morgan Lane, email=false, sms=true; traces show
uncheck/check, save and separate read; retry case has two attempts and one persisted write.
Result: MOVING. Remaining work includes model defaults, broader task coverage and clean-Mac
commissioning; signed-in Chrome Apple Events proof remains separate.

### Work-Time Balance

Approximate current intervention: product coding 1–2 minutes; useful QA/diagnosis 3–4
minutes (3.3 minutes of bounded failing model runs dominate); fixture plumbing/audit
1–2 minutes; external waiting zero; avoidable rework under half a minute. These are
bounded estimates, not sampled accounting. Product work is below the 50% coaching target,
but this cycle closed a previously broken customer flow. Coach: reuse this fixture;
do not spend the next shift growing harnesses instead of improving the usable product.

### Testing Reality

The same Winnow model now passed ordinary preferences in 6.199s and retry-save in 6.713s.
Both used the production command executor behind a fixture-only allowlist, actual
Chromium, actual HTTP save requests, independent server records, separate agent reads,
and the fixed DOM outcome contract. No task-specific executor shortcut acted for the
model. Good: retry performed one failed attempt followed by one successful save.
Bad: these are two development cases, not general website reliability or a controlled
hardware benchmark. Fixtures were frozen across v1/v2; production code/prompt changed.
Raw evidence: evidence/preferences-winnow-v1.jsonl (failures), v2.jsonl (passes), and one
full suite execution with 111 tests passing. Coach: use independent persistence plus
readback for subsequent model promotion decisions, not the model's DONE wording.

### Real Product Progress

`skycom browser uncheck LABEL` now clears a checkbox; check/uncheck set an explicit state
rather than toggling. Exact accessible labels and Playwright actionability remain in
force. Repeated on/off calls and non-checkbox rejection are covered by real-browser
tests. This uses [Playwright set_checked](https://playwright.dev/python/docs/api/class-locator#locator-set-checked).
The model reference explains checkbox commands and the button-only one-name click.
Coach: include these commands in the shipped lane documentation and future installed
journeys; no global config or launcher needs changing for this fix.

### Common-Sense Conclusion

This cycle bought a concrete task improvement: correct saved preferences and recovery
in seconds instead of a long failed loop. The larger product is still not finished.
A stronger model was not needed to resolve this failure; the missing tool operation and
unclear fallback were the cause. Coach: prioritize complete user flows over more rankings.

### Next-Run Contract

1. The usable local-model task journey owns the clock; choose an evidence-based setup path.
2. Reuse existing fixtures, including preference/retry; retain failures and source hashes.
3. Keep declared outcomes, model judgments and independent persistence evidence distinct.
4. Preserve the shared config, original launcher, personal apps and model services.
5. Do not infer clean-Mac or signed-in Chrome completion from isolated-browser success.


## Checkpoint 25 — usable, isolated Winnow configuration

Added global-prefix `--profile NAME` and `profiles` listing. Named configurations live
under ~/.config/skycom/profiles, are saved privately/atomically by the existing verified
configure path, and override SKYCOM_CONFIG only for the invocation and its children.
Missing names do not silently run defaults; invalid/path-traversal names fail before
inference. Configure/setup are the explicit creation paths. Dashboard/Atari launches
use the selected CFG_PATH; ordinary invocations retain their original default behavior.
No implicit profile, cloud fallback, model download or service startup is introduced.

Created the local winnow profile after live model-list/protocol verification against
http://127.0.0.1:18092. This is the existing Bertha/T7 server through its loopback tunnel.
The profile file has mode 0600. Shared default config hashes before/after agree; original
PATH launcher remains untouched. Evidence: winnow-profile-setup-v1.json. This promotes
Winnow to a convenient named candidate for the bounded measured workflows, not an
unqualified general default or a clean-machine deployment claim.

115 tests pass, including profile isolation/restoration, missing/invalid names, failed
verification not creating a file, and selected route propagation. The actual CLI then
ran with --profile winnow, no per-task model/endpoint flags, a deliberately wrong
SKYCOM_CONFIG, and restricted PATH. Real model actions set Robin Ellis, email off,
SMS on, saved the fixture status and read it back. The separate-read guard rejected
an early DONE and the model performed read before completion. The fixed outcome worker
passed the exact status check. Total 7.311s; no shared or unselected config changed.
Evidence: bench/profile_journey.py and evidence/winnow-profile-journey-v1.json.

This particular CLI proof uses a file-page DOM save, not a backend persistence claim;
checkpoint 24 independently verifies HTTP persistence/retry on the related workflow.
The owned isolated browser closed. Profile selection still depends on the model server,
tunnel, lane dependencies and permissions already being available; service commissioning
and broader model/task coverage remain unfinished.


## Checkpoint 26 — explicit Winnow recovery commands

Live inspection confirmed original Winnow PID 94126, source revision
 a50c7d0d8cbc5c3ba34987c5c23ea114e44ce6b5, loopback :18091, and original client tunnel
PID 83749 on :18092. The runtime has only known untracked research logs/scripts;
tracked source is unchanged. T7's README was reread. Bertha reported about 4.7 GiB free
pages and 824 MiB swap in use, so no duplicate model was loaded for a restart experiment.
Free pages alone are not a full memory-pressure measurement; preserving the live service
avoided an unnecessary additional residency allocation.

Added repository-only scripts/winnow_runtime.py: explicit foreground serve, tunnel and
status commands. Serve requires mounted model storage, rejects changed runtime revision
or tracked source, and delegates to the pinned upstream launcher with --target q8. That
launcher checks model size and SHA256 over all bytes, even in dry-run mode. Its actual
Bertha dry-run passed and produced evidence/winnow-launch-plan-v1.json, including the
expected b710efc4... model digest and the 8K Metal/text-only launch plan. No new weights,
model process, launch agent, global setting or shared service replacement was involved.

A new client tunnel on :18101 reached the existing server and returned actual
DONE: ready inference. A second launch refused the occupied port without disturbing
the first. Ctrl-C closed only the helper-owned SSH child and released :18101. Original
:18092 remained healthy. A second test forwarded :18102 to an unavailable remote port;
it failed after 30.222s and released its local listener. Evidence is in
winnow-tunnel-recovery-v1.json and winnow-tunnel-failure-v1.json. Four new offline tests
also pass for occupied-port preservation, SSH-option injection rejection, missing-mount
refusal, and changed runtime pin refusal. The previous 115-test core run is unchanged;
a new full-suite total is not claimed in this checkpoint.

README now provides exact recovery commands and the inspected pinned rebuild command.
This is manual foreground recovery, not automatic boot management. Tunnel recovery and
model integrity checks are verified; full cold server restart, fresh runtime compilation
on a clean host and reboot recovery remain unproven. The helper is maintained in this
repository's scripts directory, not installed as a new global command by the wheel.


## Checkpoint 27 — installed PDF journey on the second Mac

Built the d3785f8 wheel locally and copied that artifact plus the existing installed-PDF
journey harness to Bertha. Wheel SHA256:
79e5ce9b4b9a6cd6a680e52a9cf49a805dea327bc2291eb4e04ed768a2d79f03.
Installed skycom[pdf] in a new /tmp/skycom-cross-machine environment using Python 3.14.8
on macOS 27 arm64. No source PYTHONPATH or EXP31 helpers were available during the task;
HOME was an empty temporary directory and PATH contained only the environment and system
binaries. The already-running Winnow service was reached directly on Bertha :18091.
No large model was copied onto internal SSD and no model service was restarted.

Actual model-driven inspect/fill/readback with fixed outcome checks passed in 14.187s.
Independent grading reopened the output: canonical fields and widgets both contained
Jules Rowan and 37.50, appearance streams existed, input checksum was unchanged, and
agent readback followed fill. The fixture executor constrained file paths but delegated
to installed production tool dispatch. Both PDF files and result.json were copied back;
Poppler rendered the saved PDF and visual inspection confirmed legible, unclipped values.

A separate empty HOME then configured an isolated winnow profile via the installed CLI.
The actual installed --profile winnow do --expect path read the saved PDF in 2.526s,
returned both correct values and passed the fixed worker checks. This second task had
no executor patch or per-task model override. Profile mode was 0600; the unselected
default config was not created. Runtime/dependency versions, wheel/source hashes, full
transcripts, PDFs and rendered proof are under evidence/cross-machine-pdf-v1/.
The installed cli.py hash matches current source exactly.

This closes a second-machine installed PDF boundary, not a clean-machine deployment:
Bertha already had Python/uv, network access and a live verified model service. Native
Accessibility/Automation, signed-in Chrome, clean-browser installation and full service
restart remain separate proof gaps. No core code changed in this checkpoint; existing
regression tests were not repeated merely to inflate the count.


## Checkpoint 28 — bounded command output without losing late diagnostics

The executor previously used communicate(), accumulating complete stdout/stderr before
the task loop truncated it. A noisy command could therefore consume unbounded parent
memory despite a bounded model observation. The observation also kept only its start,
hiding final diagnostics from a large result.

New stdlib skycom.process capture drains both pipes with nonblocking selectors under
one deadline and retains 64 KiB per stream, split between head and tail. Omitted bytes
are counted explicitly. No spool files or reader threads are used. Timeout/interruption
kills the existing command process group and closes pipes, avoiding an unbounded second
communicate() during cleanup. A process closing its output while continuing to run is
still bounded by the remaining deadline. Invalid UTF-8 is represented with replacement
characters; no claim is made that binary output is semantically readable by the model.

The model observation remains capped at 16,000 characters, now with a head/tail excerpt
and explicit instruction to inspect a narrower result. This is incomplete evidence:
important middle content or upstream-truncated browser snapshots can still be missing.
The capture bound does not limit arbitrary child memory/disk use or sandbox the command.
Process-group cleanup is not a guarantee about independently detached descendants.

Five new regression cases plus the full suite pass (124 total). Actual subprocess
checks cover 128 MiB across both streams, preserved tail markers and exit status,
Unicode/binary bytes, continuous-output timeout, output-closed timeout, and delivery of
a late failure message to the model. Existing descendant cleanup tests still pass.
Fresh parent-process measurements compared 1 MiB versus 128 MiB emitted output: peak
RSS was 32,997,376 versus 32,964,608 bytes (about 31.5 MiB each), with about 131 KiB of
retained text including markers. See evidence/bounded-output-memory-v1.json; these are
local stress measurements, not universal memory/performance guarantees.

The actual --profile winnow CLI/browser preference journey also passed through the new
executor in 7.323s, with separate readback and fixed outcome checks. Shared/default
configuration remained unchanged. Evidence: bounded-output-profile-journey-v1.json;
the harness now includes process.py in its source hashes. Existing model services were
preserved and the owned browser closed. Broader model context budgeting and remaining
native/clean-machine proof gaps are not resolved by this change.


## Checkpoint 29 — explicit local context rejection and bounded recovery

An actual oversized Winnow request returned HTTP 400, type exceed_context_size_error,
with 10,013 prompt tokens against its 8,192-token context. The generic http_json helper
previously swallowed this and _chat reported only an empty/request-failed answer.
Local inference now uses strict transport errors while metadata probes retain their
optional/quiet behavior. HTTP status/reason is reported without echoing the server body.
Recognized structured type/code values exceed_context_size_error and
context_length_exceeded become a distinct context exception. Other transport/status
failures are not retried and never imply permission to switch to cloud.

_chat retries only that explicit rejection, at most three times beyond the initial
request. It shortens marked OUTPUT observations with the existing head/tail omission
marker; the initial system/task, other instructions, fixed expectations and assistant
command history remain intact. Compaction persists in the task's messages. If there is
nothing eligible to shorten or the bounded retries still exceed capacity, Skycom fails
with a specific context-size explanation. No command is executed as part of a retry.
This is recovery for explicit rejection, not an exact tokenizer budget or a defense
against servers silently truncating prompts. Unrecognized context error formats still
fail instead of guessing or discarding the user's task.

Actual Winnow recovery: a 70,225-character synthetic observation conversation was
explicitly rejected; after observation-only shortening to 35,204 total characters, it
returned DONE: SKYCOM_CONTEXT_READY in 7.765s total. Original instruction/task/action
messages and the final observed code were preserved. This read-only probe executed no
tool commands. Evidence: context-recovery-winnow-v1.json with request sizes, outcomes
and the tested source hash. It demonstrates recovery, not arbitrary long-task quality.

Full suite passed with 129 tests. A final small hardening change also handles JSON-list
HTTP error bodies without losing the HTTP status; all six targeted context tests then
passed. The live probe's hash predates only that error-body hardening. Cases cover
anchor preservation, retained tail, bounded retries, oversized task refusal, no retry
on unrelated failures, both supported structured error labels and malformed body shape.
Normal successful requests still make one inference call. Shared config/model services
remain unchanged; broader native and clean-machine commissioning gaps remain open.

### Checkpoint 30 — second-Mac installed browser journey

A fresh wheel install on Bertha (Python 3.14.8, Playwright 1.63.0, fresh Chromium
1243 download, empty HOME, restricted PATH) completed the actual CLI/Winnow
preferences task in **6.871 s**. No source checkout or EXP31 helpers were on the
execution path. The name and both checkbox states matched; explicit readback and
the fixed DOM outcome contract passed. The owned browser server stopped afterward.
See `evidence/cross-machine-browser-v1.json` for transcript, installed module hashes,
wheel hash and versions; `bench/profile_journey.py --installed` reproduces the
installed-package path. Existing Winnow service was reused; this proves package
and browser portability to the second Mac, not cold model startup or a clean OS.
The fixture's save changes DOM state; HTTP persistence was covered separately by
checkpoint 24, not by this run.

### Checkpoint 31 — crashed Chromium is no longer reported healthy

A live fault injection killed the owned Chromium main process while leaving the
control socket/server alive. Before the fix, status returned ready while read failed.
After the fix, status returns an unavailable-session error (measured 1.2 ms after
fault); initial healthy status with the page protocol check took 6.9 ms in this probe.
Eleven browser integration tests passed, including explicit stop/start followed by
successful navigation, fill and read. These are single local measurements, not a
latency distribution. See `evidence/browser-crash-recovery-v1.json`.

### Checkpoint 32 — real process recovery, including a discovered restart defect

Stopped only the positively identified idle Winnow server and confirmed process exit
and endpoint loss. Initial relaunch failed because the helper's availability probe
interpreted TIME_WAIT as a live port conflict. SO_REUSEADDR fixes that check; six tests
confirm closed connections allow restart and live listeners remain protected.
The fixed helper revalidated the pinned runtime/T7 model and brought Winnow up in
7.109 s. A real CLI browser journey over the existing SSH tunnel passed in 7.133 s
with declared outcomes and unchanged shared config. See
`evidence/winnow-server-restart-v1.json` and the linked journey transcript.
These single-run timings include helper validation/model loading and a separate task,
respectively. The OS and filesystem cache were not reset; do not call this a reboot
or storage-cold benchmark. New owned remote server PID 2863 is retained on 18091.

### Checkpoint 33 — common-sense audit and usable checkout entry point

Reality check: browser/PDF journeys and process recovery have materially improved.
Repeated fixture checks alone would now be churn; the most immediate usability gap
was that the starter recipe still ran the old EXP31 executable.

#### Guidance Anchors

The active owner goal remains autonomous speed/reliability improvement, model research,
T7 storage and Playwright evaluation. [README](../../README.md),
[CONTEXT](../../CONTEXT.md), [SKILL](../../SKILL.md) and this research record are the
repo anchors; the owner goal governs scope. No separate canonical BDD plan exists.
NavCom is installed; intent was available directly, so no historical search was needed.
Coach: correct first-read instructions instead of hiding current behavior in appendices.

#### Main Journeys

Model selection/research, browser preferences, saved PDF fields, and owned model
restart have bounded end-to-end evidence. Native tasks have narrower prior evidence;
signed-in Chrome remains unproven. Good: ordinary browser tasks work through an
installed package on both Macs. Bad: broad real-app reliability is not proven by
one preferences form. Coach: use a new authorized workflow for the next expansion.

#### Autonomy

The work continued without launcher repointing, publishing or shared-config edits.
One initial doctor claim was premature: its output showed no running browser. The
claim was corrected, recipe reordered, and the actual successful preflight retained.
Coach: inspect each command's exit/result, not just the last command in a shell batch.

#### Intervention Record

Before: validations used Laya's environment; starter instructions invoked the old
bare skycom. Action: created checkout-owned .venv, installed all extras, corrected
README/SKILL/CONTEXT entry points and ran the actual profile journey there. Proof:
6.819-second successful task, explicit start/doctor/stop pass and 133-test suite pass.
Result: MOVING. The new environment's base interpreter is uv-managed, not Laya's venv.

#### Work-Time Balance

This audit turn was mostly onboarding/QA work, not feature development. No reliable
per-bucket timestamps were collected, so percentages would be invented. It falls
short of the skill's 50% feature-development target; the justified outcome is an
independently runnable checkout, not a claim of feature throughput. Coach: stop
repeating setup benchmarks and spend the next work on a missing user capability.

#### Testing Reality

Good: the chosen entry point works with its own installed dependencies. Bad: optional
library installation does not prove native permissions, Chrome access, or all tasks.
Evidence: one full suite, 133/133 in 12.013 s; one browser journey; failed then corrected
browser preflight. Files: `evidence/own-environment-v1.json`, linked doctor/journey JSON.
Coach: retain task-level outcome checks; never promote doctor green to task completion.

#### Real Product Progress

The checkout can now be used directly through `.venv/bin/skycom`, with current lane
and profile instructions. All nine packaged helpers and Playwright are accurately
introduced before historical breakout notes. The global launcher remains unchanged.
Coach: use this entry point for future local work; no more dependency on another repo's
venv for validation.

#### Common-Sense Conclusion

This closed a practical handoff gap, but is not proof of perfection. Further model
ranking and repeated preferences runs offer diminishing returns. Coach: prioritize a
missing real workflow, not more benchmark volume or speculative infrastructure.

#### Next-Run Contract

- A new user workflow owns the next work; use the checkout's own environment.
- Preserve fixed independent outcomes and failed traces.
- Do not add reboot/publishing requirements that the owner never requested.
- Keep Chrome/OS permission boundaries explicit; do independent work when unavailable.

### Checkpoint 34 — a new workflow: receipt in a popup tab

Implemented session-stable tab IDs with explicit listing/selection and no implicit
active-page change. One-name clicks now handle unique links as well as buttons;
ambiguous names fail. Uses the documented context page-event model:
https://playwright.dev/python/docs/pages .

Real CLI/Winnow evidence (same fixture/outcome, with a stated prompt change):

| Run | Outcome | Time | Finding |
|---|---|---:|---|
| v1 | failed, step budget | 119.039 s | repeated button-only shorthand for a link |
| v2 | failed, step budget | 25.742 s | invented example.com navigation despite general prompt instruction |
| v3 | passed | 4.581 s | explicit current-page/read-first task; read, click, list, select, read, fixed outcome |

The first failed run overlapped source edits; its end-collected hashes were removed
and the limitation recorded. The harness now captures hashes at entry. This evidence
supports a new bounded popup capability, not general model reliability or a controlled
speedup claim. All 134 regression tests passed (12.684 s); popup closure/ID reuse and
ambiguous button/link behavior use real Chromium. No executor substitution was used
in the model journey. Evidence files: `evidence/popup-winnow-v1.json`, `-v2.json`,
`-v3.json`; reusable runner: `bench/popup_journey.py`.

### Checkpoint 35 — observed starting state beats extra task wording in the popup case

Production now collects one bounded initial browser read when the owner declares a
browser outcome contract. This establishes intended browser scope without collecting
an unrelated page for native/PDF/no-contract tasks. The observation is user-role tool
data, explicitly untrusted, with the original task/contract preserved. A three-second
response timeout bounds waiting; errors are included, not hidden. Final action readback
and outcome verification are unchanged.

With the original implicit-start wording retained via `bench/popup_journey.py
--implicit-start`, the popup workflow passed in 4.097 s. The previous same-wording run
failed in 25.742 s after guessing URLs. The new trace has click/list/select/read and
fixed outcome success. Preferences also passed (5.392 s); 136/136 tests passed in
12.692 s. Evidence: `evidence/popup-grounded-winnow-v1.json` and
`evidence/grounded-preferences-winnow-v1.json`. This is bounded developmental evidence,
not a success-rate estimate, prompt-injection guarantee or enforced navigation policy.

### Checkpoint 36 — bounded repeated-command failure

The actual popup v1 trace repeated a failed button click until its 12-step budget.
Production now warns after two consecutive failures of an identical command and
stops before a third identical execution. The model can still inspect state, issue a
corrected command or report FAIL; one transient failure followed by a successful retry
continues. Timeouts/exceptions also count as failures.

A scripted model replay against real Chromium/production execution performed exactly
two failing ten-second clicks and stopped at the third decision in 20.120 s (task
exit 1 as intended). This is execution/control-flow proof, not live reasoning evidence
or a controlled model-speed comparison. The full suite passed 138/138 in 12.663 s.
Runner: `bench/repeated_failure_replay.py`; trace:
`evidence/repeated-browser-failure-replay-v1.json`. Equivalent strings, alternating
loops and successful-no-progress actions remain outside this guard's scope.

### Checkpoint 37 — transfer observed web values to a saved PDF

Actual CLI/Winnow, production command dispatcher, owned browser fixture and existing
blank AcroForm: **6.324 s**, passed. Task text supplied field mappings and file paths,
but no expected values. Model read the page, inspected fields, filled the observed
name/amount, and read saved fields. Independent pypdf inspection confirmed canonical
values, widget values, appearance presence and unchanged source. Poppler PNG was
visually checked for legibility/alignment/clipping. This tests information transfer
between lanes without leaking answer values through an outcome prompt.

Evidence: `evidence/browser-pdf-winnow-v1/`; runner: `bench/browser_pdf_journey.py`.
The ordered-action grader was strengthened after the live run and validated offline
on retained/reversed traces; the artifact records that distinction. No production
change or repeated suite run. Scope remains a synthetic page and two text fields,
not a general extraction success rate or proof for signed/complex PDF forms.

### Checkpoint 38 — read content beyond the former silent 16K cutoff

Production browser responses expose total/current/next character positions and allow
`read OFFSET`. Snapshots remain bounded per response. On an owned static page whose
accessibility snapshot measured 42,848 characters, real CLI/Winnow read 0 → 16000 →
32000 and reported the correct final code in **18.694 s**. Expected code was outside
the prompt and first chunk. Evidence: `evidence/long-page-winnow-v1.json`; runner:
`bench/long_page_journey.py`. All 139 tests passed in 13.125 s, including full chunk
reconstruction in real Chromium and invalid-offset failures. Offsets can shift on a
changing page; this is not snapshot isolation, infinite-scroll handling or a bound
on internal full-tree construction. It resolves the previously inaccessible tail.

### Checkpoint 39 — preserve prior PDF files on write failure

Shared atomic output handling now covers pdffill/pdfstamp/pdfclean. Real CLI hard-link
alias tests failed safely for each tool; unknown-field fill left an existing output
unchanged. Unit fault injection wrote partial temporary bytes then raised, proving
source/prior-output preservation and temporary cleanup; replace failure and successful
mode-0600 replacement are covered. Full suite: 142/142, 13.238 s.

Actual model web-to-PDF task: 5.625 s, correct canonical/widget values and appearances,
source unchanged. The original grader falsely rejected the new `read 0` syntax. Its
output is retained beside the corrected offline grade. Fill and stamp renders were
inspected; clean preserved fields. Artifacts: `evidence/pdf-atomic-output-v1/`.
No model rerun to conceal the harness issue. Atomic rename is not a directory-fsync
power-loss contract; abrupt kill may leave a temp file, and replacements receive fresh
private permissions rather than preserving old ACLs/modes.

### Checkpoint 40 — choices must actually be valid

Real baseline: invalid checkbox/dropdown inputs reported success, with checkbox Off
and dropdown Invalid. The tool now lists valid states/options, validates choices,
normalizes checkbox state slashes, and checks logical values before publishing output.
Actual CLI invalid-value checks preserved an existing output. 145/145 tests passed in
13.255 s, including checkbox appearance state, dropdown value, editable combo behavior,
export values, special-field rejection and preservation on failure.

Actual Winnow/CLI: 6.044 s; inspected fields, corrected a `-fill` typo, filled Yes/Express,
read saved fields, then DONE. Canonical/widget values and rendered appearances were
independently checked. Evidence: `evidence/pdf-choices-v1/`, including original bad PDF.
The installed pypdf 6.20.0 field/state structures and constants informed validation;
upstream form representation reference: https://pypdf.readthedocs.io/en/3.17.4/user/forms.html .
Simple checkbox/dropdown proof is not exhaustive radio/complex-form compatibility.

### Checkpoint 41 — attempted live model pixel workflow, correctly blocked by lock

A custom-drawn owned canvas with no named accessibility target was prepared for
Winnow → region-scoped axlocate → bounded axmouse click → visible OCR confirmation.
The fixture lost focus before execution; its wrapper refused both model commands,
recorded no clicks, and closed the window (4.117 s). An existing smoke fixture and an
explicit PID activation retry also failed to become key. Session inspection then
confirmed the desktop was locked. Do not count these as successful pixel journeys.

Production preflights now include console/lock state, beyond granted permissions.
OCR refuses capture and mouse actions refuse posting if the desktop session is
unavailable/locked. Live doctor and OCR checks returned nonzero with the lock reason;
fixture preflight stops before creating UI. 147/147 tests passed in 13.284 s, including
no click dispatch while locked. No unlock attempt or permission changes.
Evidence: `evidence/locked-pixel-preflight-v1.json`, `model-ocr-winnow-v1.json`, and
`model-ocr-winnow-locked.json`; harness: `bench/model_ocr_journey.py`. General pixel
model proof remains pending an available desktop; this turn fixed truthful readiness.

### Checkpoint 42 — second-host check rules out an immediate pixel workaround

At 20:00 UTC, this Mac's screen remained locked despite granted capture/event access.
Bertha was unlocked/on-console but its actual SSH-launched Python environment returned
false for both nonprompting permission preflights. Native PyObjC 12.2.2 dependencies
were installed only in an isolated existing temp venv to make this an actual backend
probe, not an assumption. No permissions/unlock changed. Evidence:
`evidence/pixel-host-prerequisites-v1.json`. A current wheel was built but no native
journey is claimed from that artifact. The next live pixel run requires an available,
authorized desktop; earlier synthetic/headless proofs do not close that boundary.

## H2O Lightning native Mac comparison (October 11)

Acquisition and archive completed successfully. The managed downloader verified all
18 selected upstream files at revision `0940cbd7f3d2c9ee618e5dfaa3c74bfb765b12de`;
9,101,697,099 bytes including source provenance were published on T7 and archived.
Evidence: `h2o-acquisition-v1.log` and `h2o-archive-v1.log`. No SDK model cache or
internal-SSD weights were created. The active T7 copy remains available for trials.

The leased offline MPS evaluation completed all 15 unchanged completion cases:
**13/15 exact labels, 4/4 valid completions accepted, zero false accepts**, median
**2.8486 seconds**. H2O chose uncertain for pending-save and quoted-completion cases
whose reference labels are incomplete. Winnow also scored 13/15 previously, but on
different errors. Matching case and Skycom source hashes are checked in
`evidence/h2o-completion-summary-v1.json`; raw probabilities and source/runtime
identity are in `h2o-completion-v1.jsonl` and its `.runtime.json` companion.

This used the published shim's prompt and .75 choice temperature, with space-prefixed
label tokens and a restricted softmax over last-position logits. It used Transformers
5.19.0/Torch 2.14.1, MPS bfloat16 and eager attention. The runtime used reference
PyTorch convolution/delta-rule kernels; CPU fallback was disabled. This is a text-only
Transformers adaptation, not a numerical parity proof against the documented vLLM
runtime. Timings are in-process on a shared host, with an archive transfer concurrently
running; they must not be presented as a controlled speed ranking. No prompt, threshold
or temperature was tuned on these outcomes. No image capability was tested.

The existing Winnow service remains healthy at local port 18092. H2O ties its small
panel accuracy but does not establish a reason to replace it; optimization and broader
held-out tasks remain necessary. No H2O daemon remains after the evaluation process.
Publisher/runtime reference: https://huggingface.co/h2oai/h2o-lightning-4b
