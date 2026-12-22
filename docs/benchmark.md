# Skycom Bench 1.0

An executable local benchmark for computer control. It lives in Skycom; Semantic
Observatory supplied the evidence-first presentation pattern, not its semantic
scores or its download/publish/delete pipeline.

## Run it

Use this checkout's `.venv/bin/skycom`. The global launcher still points elsewhere.

```sh
.venv/bin/skycom bench inventory --host bertha --output /tmp/skycom-models.json
.venv/bin/skycom bench preflight --host bertha
.venv/bin/skycom bench run --models gemma-4-E4B-it-Q4_K_M --repeats 3 --live --say --output ~/.local/state/skycom/bench/runs/my-live-run
.venv/bin/skycom bench report ~/.local/state/skycom/bench/runs/my-live-run
.venv/bin/skycom bench serve ~/.local/state/skycom/bench/runs/my-live-run --port 8041
```

`--models all` inventories complete GGUF candidates on Bertha, deduplicating
filesystem aliases. IDs are exact filename stems; no model name is silently
substituted. `--models direct` runs deterministic execution baselines without an
LLM. Use `--cases` to select cases from `skycom bench run --help`.

Unattended model screening without desktop changes:

```sh
.venv/bin/skycom bench run --models all --cases replay-ambiguous replay-missing replay-untrusted form-save form-recovery --repeats 3 --output ~/.local/state/skycom/bench/runs/all-models
```

`--live` expresses authorization for the real-desktop run. The owner authorized
live testing for the October 11 lunch session; this is not standing permission
for a daily unattended desktop job. Replay and isolated fixtures do not need it.

## What each result means

The executable adapters currently measure:

| Cases | What the model does | Independent check |
|---|---|---|
| appearance-light/dark | Chooses an observed Settings control; harness navigates/reset/restores | Separate macOS preference readback; private screenshot |
| chrome-travis/starship-warm | Chooses an observed Profiles menu item | Exact native PID, selected menu mark, visible window |
| form-save/recovery | Chooses field/operation and submit; literal text comes from task | In-process fixture server stores the submitted name and submission count |
| devtools-console | Chooses the console command from Chrome's actual Developer menu | Actual AX error text, clipboard readback, console disappears after closing |
| replay-* | Selects finite offered choices from a frozen synthetic observation | Authored expected choice; no desktop action |
| appearance-api, python-file, cli-file | No model: deterministic tool adapters | Separate readback and restoration |

The form's saved-outcome predicate ends the task before another model call. This
is explicit deterministic assessment, not evidence that the model chose DONE.
Recovery injects loss of the page after server submission and opens a new page
which reads the saved state; it does not claim a full browser/server crash.

Chrome profile verification is not website account verification. The warm-profile
cases do not prove a cold launch or preservation of a full browser session. The
DevTools adapter copies actual AX-observed text using `pbcopy`, verifies it through
`pbpaste`, and restores the original clipboard text. The first broad sweep does not claim
to preserve non-text pasteboard formats. It does not claim to use Chrome's
context-menu Copy command or a model-selected multi-step DevTools journey.

The catalog also retains cold launch, Chrome theme/startup picker, Gmail,
authenticator, password-manager, autofill and vision challenges. An absent adapter
is `not_implemented`, not a successful test or a regression failure. Existing
synthetic/integration suites remain unchanged.

## Measurement contract

- A run freezes case catalog, package source hashes, model list, and rotated trial
  order in `manifest.json`. Model/runtime/library hashes and GPU-offload evidence
  accompany actual inference attempts. Protocol smoke checks precede UI actions.
- Every attempt has a private directory with input, receipt, worker log and
  available screenshot. Failures remain in place. Generated reports can be rebuilt
  from those receipts. Old development runs are not retroactively official scores.
- `total_seconds` includes harness setup, decisions, execution, oracle, proof and
  restoration, excluding model load. `decision_seconds` measures model round trips.
  Appearance/profile `task_seconds` additionally isolate selection through outcome
  verification. Cold model loading is recorded separately in runtime evidence.
- Three counterbalanced trials are the starting comparison, not enough to claim
  reliable p95 latency. Report every status and successful-task medians; do not
  average failure timeouts into successful speed. Low-performing models stay visible.
- Three verified passes nominate a regression candidate. Promotion is a separate
  reviewed baseline decision, never an automatic rewrite of the test expectations.
- Wrong-scope selections are recorded and blocked before unauthorized mutations.
  Restoration failures stop the live cohort. A model's DONE cannot override an
  independent failed outcome check. Probabilities are not calibrated success rates.
- `--resume` requires matching source hashes and host. Completed receipts remain
  immutable. An attempt left running becomes interrupted/uncertain and is not
  automatically replayed. Start a fresh run to retest after implementation changes.

## Resources and storage

All scored model inference runs in a dedicated Bertha process over a loopback SSH
tunnel. The worker owns only its server and GPU lease. It never kills an unrelated
service, changes its model, falls back to local inference, or downloads weights.
Loading requires conservatively estimated available RAM greater than
`1.35 * weights + 10 GiB`; this includes a context/runtime allowance and reserve.
Existing active inference services and an active Observatory measurement marker
block admission. These checks reduce interference; other projects do not yet
share an atomic cross-project scheduler, so they can still start concurrently.

The model library on T7 is read-only to this runner. Existing archive management
remains `skycom storage`, with the configured SSD/HDD reserves. This runner does not
delete weights after testing. Model inventory checks size/location; per-runtime
hashes prove which weights actually ran. Hash caching keys include size, mtime and
ctime. Incoming downloads are excluded until they are complete.

## Local dashboard and privacy

The dashboard is buildless HTML/JavaScript with a live JSON projection: task/model
table, track filter, completion/latency sorting and per-attempt provenance. It binds
only to localhost and serves an explicit three-path allowlist. Raw screenshots and
worker logs are not served. The report still contains private profile metadata and
paths: it is a local report, not a publication-ready redacted export. Publishing
needs a separate export contract and instruction.


## Established regression baseline

`bench/baselines/gemma-e4b-v1.json` promotes only the ten capabilities demonstrated
three times by the exact Gemma E4B Q4 weights in `v1-matched-live`. A new model's
mistake, or an unimplemented challenge, does not redefine that established baseline.
The checker requires the same case contract, decision mode, weights and three
trials. Missing/infrastructure-blocked evidence is blocked, not passed.

```sh
.venv/bin/skycom bench check bench/baselines/gemma-e4b-v1.json ~/.local/state/skycom/bench/runs/my-live-run
.venv/bin/python bench/audit_official.py ~/.local/state/skycom/bench/runs/my-live-run
```

The matrix dashboard shows graded, pending and infrastructure outcomes separately.
Click any model/task cell to inspect individual trial receipts and download them.
The October 11 broad sweep is available locally at `http://127.0.0.1:8044`.

These are ten small, fixed tasks with three repetitions, not a held-out general
computer-use leaderboard. Repetitions measure repeatability under this harness;
they are not thirty independent tasks. Some adapters deliberately navigate to the
relevant control before asking the model. Generic JEV results for Winnow/d1 do not
measure their specialized production protocols. No model is automatically made
the production default on the strength of this suite.

## Cold Chrome status

`skycom bench qualify-cold --live` verifies a disposable two-tab restart using a
new Launch Services application instance and exact PID. `chrome-profiles-cold`
is an experimental challenge, not an established regression. On October 11,
Gemma selected both correct profiles after a genuine shutdown/restart, but the
real profile did not restore its existing VoiceCast URL. The full attempt failed;
operator recovery restored the original profile/window/tab URL structure.

The runner now refuses this cold experiment if any regular profile has a nonblank
tab, an incognito window, or an unbound profile. It never force-quits Chrome. A
passing disposable-profile qualification does not establish real-profile session
restoration or preservation of unsaved application state. Warm-profile selection
remains independently proven. Cold launch does not belong in the default regression
until this session-restoration gap is solved.

Future case workers execute the automatically captured Python source under their
run's `source/skycom/`. The manifest and detached source receipt bind those bytes;
resume verifies them. Editing the checkout during a run cannot change its workers.

## Real private daily journeys

Gmail search, unsent draft persistence, Google Password Manager authentication,
and saved Hugging Face autofill are executable cases. See the
[private journey guide](benchmark-private-journeys.md) for owner bindings,
secret transport and state-dependent scoring, and the
[measured diary](../diary/2026-10-11-real-private-journeys.md) for outcomes.
The authenticator case currently records an app-discovery block; code retrieval
has not been established. Cached vault access is not scored as fresh unlock.


## Selected models and full benchmark duration

Use `.venv/bin/skycom bench run --models winnow gemma-e4b --cases chrome-travis-warm chrome-starship-warm --repeats 3 --live --output /absolute/path/to/new-run`. Only those models run; `gemma-e4b` means stock E4B Q4, and `winnow` means Winnow 12B Q8. Exact inventory IDs and comma-separated lists also work. `all` and `direct` must stand alone. Desktop tests require an available desktop; this example is documentation, not an automatically scheduled run.

Reports now include `model_durations`: scheduled/passed/pending/blocked/interrupted counts, measured trial total including failures, deduplicated model startup, and full elapsed time across that model's active groups. Full elapsed includes loading, trials and teardown, but excludes other models and deliberate inter-group cooldown. Interrupted runs remain partial; historical wall time is unknown rather than inferred from trial sums. The Foundation fresh-results cards show each run's duration breakdown.


## Controller comparison requested October 12

Compare the same Foundation task/variant and initial conditions in four separate arms:

- Assistant-directed Skycom: this assistant observes, chooses and supplies Skycom commands; Skycom executes. Record the assistant model when verifiable, otherwise unknown. No credit to Winnow/Gemma for decisions made by the assistant.
- Local generative controller: the named local model prepares commands and parameters through the ordinary Skycom loop.
- Local JEV controller: the named local model selects among offered actions/workflows. Record which parameters, candidate sets and navigation steps were authored by the harness.
- Direct procedural baseline: authored execution with no model decision; excluded from model-intelligence ranking.

Use identical supported tools, authority, task contracts and independent outcome checks. Report unsupported or restricted capabilities separately rather than granting one arm an undisclosed alternate tool. Never use one arm to circumvent another arm's explicit safety denial. Record repairs, retries, interventions and human authentication. Model/controller identity, tool set, harness setup, decision time, execution time, verification time, total request time and per-model cohort duration must remain distinguishable. Keep startup separate and declare whether observation/transport overhead is included.

Run standard and challenge variants three times, rotate controller order, and keep before/after repair results. Choose / Execute / Complete are independently scored. Assistant rescue after a local-model failure is an intervention, not an unassisted local-model pass. A controller comparison has not yet been run; existing model-control trials do not establish assistant-versus-local results.

## Calculator end-to-end gate

`skycom bench calculator --profiles winnow` runs the real native arithmetic gate with independent Choose / Execute / Complete results and automatic strategy feedback. See [the contract and attribution](calculator-benchmark.md). Calculator is also in the default suite case list. The supplementary Foundation panel keeps these results separate from the nine-area coverage score.
