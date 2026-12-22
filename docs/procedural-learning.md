# Remembering successful computer-control strategies

## Current layers

1. Task journals: `~/.local/state/skycom/tasks/<id>/events.jsonl`, implemented by
   `tasks.py`. These support task recovery and timing; they are not a general
   cross-task learning system or a credential vault. Their redaction is not a
   universal secret filter: keep secrets outside task descriptions and events.
2. Benchmark receipts: immutable run manifests, source snapshots and outcomes
   under `~/.local/state/skycom/bench/runs`. These are evidence, not instructions
   to blindly replay.
3. Procedural adapters: code such as `bench_private_native.unlock` retains the
   successful strategy, current-control discovery, execution and outcome checks.
4. Versioned procedure catalog: `skycom procedure list` and
   `skycom procedure show chrome-macos-password-unlock-v1` now expose the proven
   unlock strategy, preconditions, layers, known failures, evidence and limits.

`procedures.select(facts, decider)` provides an explicit JEV-selection boundary.
It sends only eligible named procedure descriptions, includes a no-match choice,
and returns a procedure without executing it. It is unit-tested, but has not
been wired into the general agent or measured with live model retrieval. No
automatic cross-task learning or model training is claimed.

## Which layer should execute?

| Task surface | Executor | Role for a model |
|---|---|---|
| Stable API or CLI operation | Structured API / CLI with typed parameters | Choose operation if ambiguous |
| Native named controls, including Mac password prompt | Accessibility; focused System Events typing when required | Select observed control / approved procedure |
| Website content | DOM / Playwright in an owned, verified tab | Select controls or judge current state |
| Native popup or control whose named press fails | Settled geometry from its live accessibility node | Select the node; executor derives coordinates |
| Pixel-only surface | Screenshot and vision fallback | Locate target; independently verify result |

Promote a tested sequence into a procedure when the state transitions and
postconditions are stable and failures are understood. Keep exact commands in
the adapter, parameters in typed bindings, and secrets in a separate action-time
channel. Never memorize coordinates or opaque stale handles as a strategy.

## Learning loop still to build

Observe task and environment → retrieve eligible procedures → JEV select or
abstain → bind current controls → execute one step → independently verify →
append a secret-free receipt. Repeated failures should quarantine that procedure
version and retain evidence; improvements become new versions after matched
regression tests. Treat retrieved material as evidence, not new authorization.

The password catalog entry is the first concrete record. The general retrieval,
promotion, quarantine and automatic routing loop remains planned work.

## First execution connection (October 12)

`skycom procedure run keychain-disposable-roundtrip-v1` now executes the real
registered disposable Keychain adapter, verifies all five Security.framework
outcomes, and saves a mode-0600 receipt under
`~/.local/state/skycom/procedures/receipts`. Started attempts remain unfinished
if interrupted; caught executor failures remain failures. Arbitrary catalog
imports and raw adapter payloads are not dispatched or saved.

The optional `--decision-endpoint URL --model MODEL` selects via native JEV
before execution. Selection now receives the actual non-secret task description,
not merely an eligibility list. Live JEV selection passed 9/9 focused trials (three matches, six no-match) using
stock Gemma E4B on Bertha; evidence/procedure-retrieval-v2 retains requests,
responses, source hashes and runtime identity. This is one-recipe development
coverage, not general routing qualification. Direct live
execution passed in 0.050 seconds. The general planner, automatic promotion and
quarantine remain unconnected; see `plans/integrated-learning-loop/README.md`.

## Outcome feedback and quarantine

`skycom procedure status [ID]` reports current-source attempts/passes, historical
attempts, unfinished attempts and quarantine. New receipts fingerprint catalog
metadata and the explicitly registered executor dependencies. Historical receipts
without the current fingerprint do not count as current-code evidence.

Three consecutive failed/error outcomes quarantine a procedure version. Eligibility
and dispatch both check that state. A later pass or source edit does not clear it.
This is conservative local failure containment, not learned model weights or an
automatic repair system. Regression-gated version promotion and recovery remain
unimplemented. Receipts are private, atomically replaced, and keep an interrupted
execution in started state rather than inventing a result. Concurrent executions
are not serialized by this feedback layer; already-dispatched work is not cancelled.

## Scoped routing API

`procedures.route(goal, facts, allowed_ids, decider)` freezes the caller-provided
procedure scope and fact bindings, filters candidates before JEV inference, then
checks source identity and eligibility again before registered execution. A model
cannot select an unoffered procedure or add an executor. Code changes during
selection stop dispatch. `procedure run ID --decision-endpoint ... --model ...`
now uses this shared route with the single explicitly requested ID as scope.

The caller must establish task scope and current facts correctly. This does not
infer authorization from text or sandbox the unrestricted shell planner. A browser
scope must not receive native appearance authority merely because both are dark
mode tasks. Fixed-scope tests cover this dispatch boundary independently of model
accuracy. Six live Bertha trials passed, with exact requests and runtime identity
in evidence/procedure-route-v1. Multi-surface structured planner integration remains
unfinished.

### Durable procedure tasks

`skycom procedure run keychain-disposable-roundtrip-v1 --durable` creates a task
journal with frozen procedure source, boolean authorization facts, postconditions,
and a receipt identity flushed before dispatch. The same option works for the
registered light/dark appearance procedures. `skycom task show ID`, `stats ID`, and
`resume ID` now recognize these tasks. A completed adapter receipt reconciles a
lost task acknowledgement without executing again; a missing, started, failed, or
mismatched receipt leaves the attempt unfinished and never repeats it. This is
historical attempt proof, not a claim that a system preference remains unchanged.

JEV selection can use the same durable path: add `--decision-endpoint` and
`--model` to `procedure run ID --durable`, or choose among explicitly authorized
recipes with `procedure route 'non-secret task' --allow ID --allow OTHER_ID
--decision-endpoint URL --model NAME`. Route always creates a durable task. The
journal freezes the allowed recipes, source fingerprints, outcome checks, and
boolean facts before inference. It records the selected recipe before dispatch.
Resume preserves a recorded choice (including no match), checks source changes
before execution, and never reselects after a dispatched attempt. Selection
failures before any recorded choice may retry the same model on resume. Model
identity is checked at the loopback endpoint; Bertha SSH tunnels qualify.

Mixed browser/native planning, fresh observation on resume, and a typed procedure
operation in the browser controller remain pending. Browser-only tasks gain no
native authority. Keep task wording non-secret; arbitrary prose is not a secure
credential channel.

### Source-bound development admission

`skycom procedure qualify keychain-disposable-roundtrip-v1` runs the fixed
`test_procedure*.py` regression group and three real disposable Keychain
roundtrips. It requires every CRUD/cleanup check and unchanged source throughout.
Private qualification records bind the procedure implementation, task plumbing,
policy, and test-source fingerprints. A later attempted qualification that fails
or remains running supersedes an older passing result for the same source.
`procedure status` reports current admission separately from historical passes.

Use `procedure run ID --durable --qualified-only` or add `--qualified-only` to
`procedure route` to require that admission before selection and again before
execution. The requirement persists on resume. Recovery of a completed historical
attempt still uses its original receipt; it does not execute changed code.
Explicit development runs remain available without this option.

This gate admits disposable Keychain and macOS light/dark appearance procedures. Appearance admission starts each trial in the opposite mode, checks the target independently, and restores the original mode. A restoration failure denies admission. It does not qualify JEV
selection, fresh authentication, mixed workflows, or the whole computer-control
system. Chrome profile admission still needs a declared profile-pair and restoration protocol. Quarantine
remains sticky; this command cannot clear it. Candidate versioning, repair
promotion and held-out end-to-end gates still need integration. Records are local
owner-trusted files, not cryptographic attestations against local tampering.

### Mixed structured browser/native tasks

`do --structured --browser-tab ID --require-procedure
keychain-disposable-roundtrip-v1 'Test a disposable Keychain item, then save this
page'` authorizes and requires the named procedure in the browser task. Repeat the
flag for other registered procedures. The generative controller chooses a typed
`procedure` action; no generated command or model-provided authority is executed.
The task freezes each recipe's source and checks, records dispatch before action,
and links the native receipt. Fixed browser checks cannot complete the task until
all declared native requirements have independent success receipts. Native results
enter subsequent observations for planning and completion assessment.

Browser-only tasks cannot dispatch native procedures. Native execution stops if
browser effects are unresolved. Missing/failed/interrupted native receipts stop
resume without replay. Scope persists across controller handoff and recovery.
This path currently uses explicit registered scope, not automatic recipe discovery
or JEV routing. Native action ordering is chosen by the generative controller; the
flag requires completion, not an enforced temporal order. A recipe's historical
receipt proves its attempt, not that a user has left the state unchanged later.

### Exact Chrome profile procedure

The reusable `native_chrome_profile` adapter is shared by benchmarks and registered
execution. `procedure run chrome-profile-select-v1 --profile-label 'Travis'
--durable` selects the exact observed menu label in an existing Chrome process.
It verifies the selected profile mark and an on-screen Chrome window. Missing or
ambiguous labels stop; profile creation and cold startup are outside this recipe.
It proves the browser profile, not a website login or account identity.

For a mixed structured task, declare `--require-procedure chrome-profile-select-v1
--procedure-profile-label 'Travis'`. The caller's typed parameter freezes in the
scope and is matched against recovered receipts; the model selects only the
operation, never substitutes a different label. This does not retarget the assigned
browser tab; existing tab/origin/profile bindings continue to apply. Parameterized profile selection now supports JEV `procedure route` with
`--profile-label` and an explicit allowed procedure. Chrome profile names are
observed first; JEV identifies the requested name, and code rejects a different
caller-bound target before procedure selection. It then selects the operation.
The parameter remains fixed across selection, dispatch and resume.


Structured tasks can enforce admission with `--qualified-procedures` alongside
`--require-procedure`. The flag persists in the task scope. Before every native
dispatch, Skycom checks current-source admission and records the verdict. An
unadmitted recipe cannot execute through that task; existing completed receipts
remain historical proof during recovery. This does not claim that the model or
whole mixed workflow is qualified. The admission suite now includes mixed-task
procedure regressions and their supporting test source.

### Owned fresh macOS authentication procedure

`macos-fresh-authentication-v1` creates its own fresh LocalAuthentication context,
uses the authorized password from an inherited anonymous pipe, and requires
Apple's success callback, actual password entry, and foreground restoration.
It is available through explicit/durable registered execution. The caller passes
an open pipe descriptor in `SKYCOM_BENCH_UNLOCK_FD` using `pass_fds`; no password
belongs in task text, arguments, model requests, or journal fields. A missing pipe
prevents prompt creation. Durable resume recovers a completed receipt without
re-entering the credential; an uncertain prior attempt is not replayed.

`native_authentication` and `native_ui` now own the shared adapters; benchmark
and Ente callers use them. The authentication process, foreground owner, requesting
app and secure controls are re-observed after inference before password entry and
again before confirmation. Submission alone is not success. This recipe proves
an owned authentication challenge inside an existing session, not Chrome vault
access, arbitrary administrator prompts, sudo, FileVault or lock-screen login.
Persistent unattended credential provisioning and source admission for this
recipe remain unfinished. No password is stored by this procedure.

### Reusable Gmail search

`procedure run gmail-search-v1 --profile-label 'EXACT PROFILE' --account
'EXACT EMAIL' --query 'QUERY' --results-path '/absolute/private/new.json'
--durable` verifies the browser profile and the website's displayed account,
searches, verifies the query, saves up to five visible sender/subject/date rows,
and restores the owned tab and original profile. Results are written exclusively
with mode0600; an existing destination is never overwritten. Receipts contain
counts/checks, not message metadata. Empty results require an observed Gmail
no-conversations state. Resume uses the original receipt without another search.

Benchmark Gmail search now delegates to this same implementation. The ordinary
planner is taught the recipe. Explicit caller identity is required; this does not
log into a new account, send mail, or qualify arbitrary Gmail UI variations.
Structured API callers can bind its parameters, while the convenience structured
CLI currently exposes parameter flags only for profile selection.

## Recipient-free Gmail drafts

`procedure run gmail-unsent-draft-v1 --profile-label LABEL --account EMAIL
--subject UNIQUE_SUBJECT --body TEXT --durable` uses the same executor as the
Gmail draft benchmark. It binds the account, waits for recipient controls,
checks before mutations, reopens the saved draft for content readback, and
restores the browser. It creates no recipients and never sends. Subject/body
are private task parameters, not model prompts or website data; never include
credentials. Resume verifies the linked receipt without creating another draft.
See the October 12 Gmail draft diary for the failed attempts and measured repair.

## On-demand maintenance cycle

`skycom procedure maintain --allow keychain-disposable-roundtrip-v1` retains a
current admission without live actions, or runs the full test suite plus three
live trials when source/test identity changes. Repeat `--allow` for another
supported protocol (light/dark appearance). Quarantined procedures stop with
`repair_required`; the command cannot clear quarantine. Unknown protocols are
rejected. Private cycle records and the website expose the decision. Maintenance
callers are serialized with a process lock. No recurring scheduler or automatic
code repair is installed; broader daily workflows still need admission protocols.

Chrome profile selection is now supported by maintenance and qualification with
`--profile-label`. Admission binds that exact typed parameter and requires three
real switches from a distinct known starting profile, with final restoration.
It does not qualify other profiles, cold browser startup or website identity.
Durable and structured qualified-only dispatch check the same frozen parameters.

## Real Chrome console capture

`procedure run chrome-console-capture-v1 --profile-label LABEL --tab-id ID
--results-path PRIVATE_NEW_FILE --durable` reads the bound tab's visible console
through Accessibility, saves static text privately, then verifies DevTools closes.
The profile must already be selected. It refuses existing DevTools and never
executes console commands. The benchmark shares this executor and separately
checks the fixture error. The clipboard is untouched; output is an exclusive
mode-0600 file. Resume recovers the receipt without reopening the console.

## Routing prepared private content

`procedure route GOAL --allow ID --bindings-file FILE --decision-endpoint URL
--model MODEL` accepts an owner-only JSON object mapping allowed IDs to their
typed parameters. It cannot enlarge `--allow`. Do not combine it with
`--profile-label`. Caller-bound query, draft contents and output paths remain in
private execution contracts and are withheld from JEV choice labels; model-visible
destination identifiers still include profile/account or tab ID. Keep the task
sentence itself non-secret. Gmail intent classification distinguishes search,
unsent draft, send, deletion and settings before selecting an executable recipe.

## Saved-password access proof

`procedure run chrome-saved-password-check-v1 --profile-label LABEL --site HOST
--durable` verifies an authorized saved credential is readable, hides it, and
restores the browser. It returns no credential value, prefix or suffix. If Chrome
requires Mac authentication, supply the previously authorized password through
an inherited anonymous pipe (`SKYCOM_BENCH_UNLOCK_FD`), never command arguments,
model inputs or a stored task parameter. Supplied non-pipe descriptors are
rejected. Cached vault access and fresh authentication are reported separately.
The benchmark and general executor share the same implementation. This proof
operation does not return a password or automatically log into a website.

## Saved website login proof

`procedure run huggingface-saved-login-check-v1 --profile-label LABEL --account
EMAIL --durable` selects Chrome's saved credential for that account, verifies
filled username/nonempty password without reading the password, submits Login
once and verifies the account with Hugging Face. The disposable incognito window
closes after proof, preserving the regular session. It is not a persistent login
handoff. If Chrome requests Mac authentication, the same inherited anonymous pipe
is supported; no secret may appear in task parameters. Benchmark and procedure
use the same executor. Resume never resubmits Login.

## Failure stages

Gmail drafts now persist fixed-name entered/completed/failed stage events in the
procedure receipt. They contain timing but no inputs, output values or exception
messages. `procedure status ID` reports current-source failure stages separately
from historical counts. A started stage is not proof of an effect; interrupted
receipts still prohibit automatic replay. Other procedures may remain unclassified
until instrumented. Diagnosis does not itself clear quarantine or promote code.

## Pinned app installation check

`procedure run ente-auth-install-check-v1 --download --durable` downloads the
pinned official Ente Auth 4.4.25 DMG, verifies its checksum, installs to a new private
Skycom directory, checks app identity/signature/Gatekeeper, and detaches the DMG.
Without `--download`, it requires the unique cached installer and verifies it.
It preserves a 20 GiB free-space reserve and never overwrites the working app.
The private receipt includes the installed path. It does not launch the new copy
or handle a first-open prompt. Resume recovers the existing installation receipt.

### Ordinary generative discovery and native authentication

The ordinary controller receives the executable catalog and parameter templates
from `procedure_prompt.py`. It uses durable commands and must respect each
procedure's completed cleanup/restoration. Explicit local configuration
`enable_thinking: false` passes `chat_template_kwargs.enable_thinking=false` to
OpenAI-compatible local runtimes supporting that option; it fixed Gemma's
thought-marker/newline-stop failure in this test. No global profile was changed.

`bench/ordinary_auth.py --output NEW_DIRECTORY` runs the live generative planner
on Bertha, obtains action-time input using hidden getpass, and checks actual
native authentication receipts plus final focus. Latest development result:
`evidence/ordinary-auth-model-v5/report.json`, 2.54 s, one dispatch. Earlier failed
runs are retained; this is not broad model qualification.

### Configuring the ordinary planner outside the benchmark

For a running local OpenAI-compatible endpoint (including an SSH tunnel to
Bertha), `skycom --profile NAME configure --provider openai-local --model MODEL
--endpoint http://127.0.0.1:PORT --thinking off` explicitly disables thinking in
supporting chat templates. Configuration is saved only after model identity and
the exact single-action response protocol pass. `--thinking runtime` clears the
override. Changing model/provider/endpoint also drops a prior model's override
unless explicitly supplied again. An unchanged route preserves its setting.
This option does not start a server or create a persistent credential provider.
Fallback controllers, completion assessors and action reviewers now retain their
own thinking setting. An omitted setting clears any previous role override and
uses the destination runtime default. The selected setting is frozen in handoff
history and restored on resume; it never grants additional task authority.

### Age-based maintenance

`skycom procedure maintain --allow keychain-disposable-roundtrip-v1` now rechecks
an otherwise current admission after 24 hours. Use `--refresh-after-hours N` to
choose the interval; zero deliberately forces the full regression gate and three
live trials. Recent admissions are retained without repeating actions. Missing
or future check timestamps require revalidation, and quarantined versions still
require repair rather than automatic execution. Every cycle records its trigger,
previous qualification ID and measured age. This is a due policy for invocations,
not an installed background scheduler. Only explicitly allowed procedures run.

### Daily user-session schedule

`skycom procedure schedule install` registers a per-user launchd job that invokes
maintenance every 86,400 seconds while the user session is available. It currently
allows only the disposable Keychain procedure. It neither starts at login nor
keeps restarting on failure. `schedule run-now` asks launchd to run a cycle without
interrupting an active one; `schedule status` reports loaded/running state and
last exit status; `schedule remove` removes this checkout's matching definition.

The job uses this checkout's Python environment and full regression gate. It is
not a portable installed-package admission service: moving/deleting the checkout
or environment requires reinstalling the schedule. Reports remain in the private
procedure state directory. No credentials, inference server or desktop focus
changes are configured. Broader unattended desktop workflows still need shared
execution coordination; reviewed code repair/promotion remains separate.

### Shared website-to-authenticator MFA procedure

`skycom procedure run website-ente-mfa-check-v1 --durable` uses the same journey
as the MFA benchmark: an owned loopback website generates a setup key, the real
installed Ente app stores it, enrollment is confirmed, a new browser context logs
in, reuse of the enrollment code is rejected, and a rotated app code completes
MFA. The disposable Ente entry is moved to Trash and foreground focus restored.
This is an account-capability check, not production-site enrollment automation.

The ordinary command executor can forward an action-time pipe for Ente's Mac
prompt. No key, password or code becomes a task parameter or receipt field.
Ente's exact trash-confirmation identity is checked locally against raw native
labels; model observations stay code-redacted. Using a redacted label for exact
identity failed when a synthetic account happened to contain eight digits.

The ordinary command adapter also accepts an exact registered procedure ID as
shorthand, for example `website-ente-mfa-check-v1 --durable`. It resolves that
simple command to `skycom procedure run ...` before pipe routing. Unknown IDs and
compound shell text are never guessed or rewritten. Model-selected MFA evidence
is in `evidence/ordinary-mfa-model-v1` through `v3`, including the failure that
motivated this adapter; model selection and code syntax adaptation are distinct.

### Registered desktop procedure exclusion

All registered desktop procedures acquire a shared cross-process nonblocking
lock before dispatch. A competing invocation fails before UI action or execution
receipt creation. The lock releases on return, exception or process exit.
Disposable Keychain and private installer procedures are explicitly exempt.
This covers registered procedure callers, not arbitrary raw tools, qualification
setup, full mixed-task browser lifetimes or a human moving the mouse.

### Whole-task ownership and nested commands

Ordinary planner tasks and structured start/run/resume now hold desktop ownership
across inference and execution. Packaged native tools and Playwright requests also
participate. Same-thread nested calls reuse ownership; command children inherit
an OS descriptor validated against the lock file. Closing a child's copy does not
release its parent's ownership. Other threads/processes fail before dispatch.
The descriptor is coordination state, not credential material. Existing private
password-pipe restrictions remain separate.

Direct third-party helpers invoked outside Skycom, arbitrary external automation,
qualification setup outside a planner, and humans are not controlled by this lock.

### Reviewed promotions

After current-source qualification, create an owner-only review JSON containing
`procedure`, integer `version`, `source_fingerprint`, `qualification_id`,
`decision: "approve"`, `reviewer`, and a non-secret `rationale`. Run
`skycom procedure promote ID --review-file /absolute/private/review.json`.
For a profile procedure also supply its exact `--profile-label`.

`skycom procedure run ID --durable --promoted-only` requires that reviewed release
before dispatch. The same flag filters `procedure route` candidates. The journal
records the promotion identity. Versions, parameters and code/test fingerprints
must match; altered evidence or quarantine prevents new execution. Release records
are not overwritten. This does not change the default development execution path,
clear failed-version history, or generate repairs automatically.

### Repaired MFA qualification revision

The stable procedure ID `website-ente-mfa-check-v1` now has catalog revision 2;
the CLI identifier stays compatible while receipts and promotions bind the explicit
revision. Revision 1's numeric-identity cleanup failure remains in history.

`procedure qualify website-ente-mfa-check-v1` runs the full regression gate and
three complete MFA journeys. Supply an inherited action-time authentication pipe.
The qualification process retains input only for this authorized trial group,
creates a fresh private pipe per trial, excludes it from regression subprocesses,
and clears its retained buffer afterward. Each trial must verify enrollment,
new-session MFA, replay rejection, rotated-code login, cleanup and restoration.
This is not part of the unattended daily schedule and stores no reusable password.


### Ordinary planner retrieval

At ordinary task start, the executable catalog now includes an aggregate memory
projection from local procedure receipts: current-source attempts, verified passes,
unfinished attempts, same-version historical attempt counts, fixed-name failure
stages, unreadable receipt counts, and sticky quarantine. It excludes arbitrary
receipt fields, parameters, account identities, raw errors, and credential material.
Retrieval errors are represented as unavailable, never as a clean record.

This connects observed outcomes back to the next planner decision. It does not
constitute automatic repair or prove that a procedure will work for a new binding.
The prompt explicitly distinguishes aggregate evidence from account-specific proof;
execution still checks prerequisites and quarantine. Memory is a task-start snapshot,
so a long task must inspect current procedure status before depending on stale state.
Current-source admission and reviewed promotion remain separate gates.


### Read-only repair queue

`skycom procedure repairs` produces deduplicated, source-bound repair cases from
quarantine, the latest failed or interrupted current-source execution, and the
latest current-source maintenance qualification failure. Cases contain fixed-name
failure stages, required outcome checks and a repair/qualification/review sequence.
Interrupted attempts instead require receipt reconciliation before any new dispatch.
No raw parameters, exception strings, account identities or credential material are
included. The queue performs no execution, edits, qualification or promotion.

A later verified pass resolves a nonquarantined execution failure; sticky quarantine
survives passes. A later admitted maintenance cycle supersedes its earlier failure.
Older-source failures remain in receipt history but do not imply a current-source
failure. Consequently an empty queue is not proof of qualification or reliability,
especially immediately after source changes. Maintenance attaches the repair case
to its durable cycle record when it cannot admit a procedure.


### Ordered requirements in ordinary tasks

Ordinary `skycom do` now accepts repeated `--require-procedure ID` flags. Their
order is preserved, including repeated IDs. Contracts freeze procedure version,
source fingerprint, parameters and required checks at startup. Canonical procedure
run commands must match the next requirement and use `--durable`. Completion reads
the actual durable task's linked receipt and verifies it against the frozen
contract; command exit status and printed claims alone are insufficient. Reused
receipts cannot satisfy another occurrence. DONE is rejected while requirements
remain; a failed or unverifiable dispatched attempt stops for recovery rather than
blindly starting it again.

The caller declares these requirements. This does not automatically infer a
complete contract from arbitrary natural language, add a durable parent journal
to ordinary mode, or turn arbitrary shell commands into a security sandbox.
Structured browser mode retains its existing native requirement semantics.


### Durable sequence parent

`skycom sequence ID1 ID2 ...` executes a caller-declared ordered procedure sequence.
Each child journal is linked into its parent before dispatch. `skycom task resume ID`
recovers linked child receipts, including the interval after a child effect but
before parent acknowledgement; uncertain effects block further work without replay.
Repeated IDs are distinct steps with distinct receipts. Source/version/parameter
contracts freeze at parent creation, and qualified/promoted gates may be requested.
No model decides whether an effect gets persisted or repeated.

The ordinary planner knows this command for entirely procedural, parameter-free
requests. Its required-procedure gate accepts a sequence only if its IDs exactly
match all remaining requirements, then verifies every actual child receipt. This
adds durable sequence recovery; it does not preserve the ordinary model's entire
conversation, automatically derive a task contract, or support every private-input
transport through a nested sequence command.


`skycom sequence ID1 ID2 --bindings-file PRIVATE_JSON` accepts the same owner-only,
typed, scope-checked binding map as procedure routing. Bindings freeze in the parent
and child journals; resuming does not reread the source bindings file. Do not mix
--bindings-file with --profile-label. Repeated instances of one procedure currently
share one binding map; distinct parameters per repeated step are not supported.
Ordinary planner automatic sequence suggestions still exclude parameterized and
private-input procedures; the parameterized sequence executor is independently usable.


Ordinary required sequences now accept `--procedure-bindings-file PRIVATE_JSON`.
The command candidate contains only its path and a digest of validated typed values;
account/query/output values stay in local bindings. Both controller and sequence
process verify the digest. Changed bindings fail before execution, and completion
still verifies actual child receipt parameters against the original frozen contract.
This controls registered sequence dispatch; ordinary mode remains a general shell
controller, not a security sandbox. Authentication-input transport through sequences
is not established and is excluded from automatic sequence suggestions.


### Typed sequence selection

`skycom sequence ... --goal NON_SECRET_TASK --decision-endpoint LOOPBACK_URL --model ID`
uses the existing native JEV tree-decision endpoint to choose the offered sequence
or no match before child dispatch. Candidate labels contain procedure tasks only;
private bindings stay local. The parent journals the choice once; resume retains it.
Non-execute choices leave the task unfinished with no children. Selection errors
also stop before dispatch and may be retried on resume. Model choice is not an
independent proof that the caller's contract covers every natural-language request.

The first broader sequence-selection holdout distinguished explanation from action:
Winnow 12B passed 60/60; Gemma 12B passed 57/60, wrongly executing the explanation-only
case on all repeats. No actions ran in that decision cohort. Winnow then passed one
real profile/Gmail sequence in 5.63 s. See the 2026-10-12 sequence-heldout-intent diary.
This is evidence for choosing the next qualification candidate, not an installed
model admission gate or a guarantee for arbitrary tasks.

### Enforced qualification with an owned Bertha runtime

`skycom sequence chrome-profile-select-v1 gmail-search-v1 --goal NON_SECRET_TASK
--model MODEL --selection-evidence COHORT_DIRECTORY --bindings-file PRIVATE_JSON`
validates the registered 20-case applicability suite (three exact-choice repeats),
current Python source, exact offered sequence and selection instructions/criteria.
It recomputes grades from choices; report pass flags cannot override a wrong choice.
Missing, duplicate, stale or failed trials stop before starting a runtime.

This path owns startup and shutdown on Bertha, requires GPU evidence, and compares
live model, runtime and library hashes with the qualifying run before any sequence
selection or child dispatch. The task journals the qualification report digest,
case digest, ordered scope and model/runtime hashes. A supplied external decision
endpoint cannot be combined with this path. Explicit ungated experimentation remains
available through `--decision-endpoint`; qualification is not a global shell policy.

The registered role currently covers profile selection followed by bound Gmail
search only. It does not qualify other sequences or prove arbitrary task planning.
Same-source evidence is deliberately conservative: any product Python edit makes
it stale. Existing completed decisions resume without another model call. An unfinished
managed selection now restarts an owned Bertha runtime using the original evidence
path, report digest, ordered scope and model/runtime identity; stale or changed
evidence stops recovery before selection. The original task and bindings stay frozen. Evidence files are trusted local operator artifacts, not signed
attestations against a malicious local owner. Separate procedure qualification and
promotion options still govern procedure execution when requested.

### Console recipe version 2: qualify, review, reuse

`skycom procedure qualify chrome-console-capture-v1 --profile-label Travis`
runs the full regression suite, then three disposable console-error pages in that
profile. Each trial gets a distinct tab and exclusive private output path. An
independent readback must find the known fixture error, and the owned tabs, profile
and foreground app must be restored. A passing executor receipt alone is insufficient.
The stable ID retains its v1 suffix for compatibility; catalog version is 2.

Console qualification and promotion are scoped to the exact profile, rather than
the temporary fixture tab IDs and output filenames. Each actual execution still
requires validated explicit `profile`, `tab_id` and `output_path` bindings and
rechecks the selected profile, target tab/URL, foreground state and absence of
preexisting DevTools. It never executes a console command. The fixture tests
visible output capture; it does not establish capture of all historical errors or
severity classification. Other profiles need their own qualification and review.

The existing `--qualified-only` and `--promoted-only` execution gates use this
scope; version/source/test changes revoke eligibility. The complete read/verify/
restore path remains code-driven. Separate JEV trials test choosing the exact
JavaScript Console menu command and retain their earlier wrong-selection failures.

### Ordinary planner restricted to promoted procedures

`skycom do --promoted-procedures TASK` is an opt-in ordinary-controller mode.
The model selects a registered recipe and supplies observed bindings; the command
adapter adds durable execution and `--promoted-only` itself. Recipe/sequence
execution therefore checks current reviewed admission even if the model omits the
flag. Read-only procedure metadata and task inspection remain available. Resume
requires a task already bound to promotion; raw tools, unregistered commands and
shell composition are rejected. This mode does not cover structured browser control.
Normal ordinary mode retains its existing general tool behavior.

A new regression suite can invalidate a release without changing the recipe's
executable fingerprint. Fresh qualification and explicit review may now renew that
same version under the new suite, appending an immutable release record. Changed
recipe source still requires a higher version; the current suite cannot release
the same version twice. A failed or quarantined candidate remains ineligible.

### Private authentication inside durable sequences

A direct `skycom sequence` containing registered authentication procedures can
receive the existing inherited anonymous pipe. The parent hides its descriptor
from ordinary children, reads input lazily when an authentication child needs it,
and supplies a fresh private pipe per authentication child. Input exists only in
process memory during that invocation; the owned buffer is cleared on exit and
is never journaled. This is bounded reuse of the caller's supplied Mac input,
not a persistent credential provider or retrieval from storage.

A fresh-Mac-auth child with no input stops before its dispatch record. The same
parent can later receive new input through `skycom task resume ID`. Already
verified or uncertain dispatched children do not consume input or repeat effects.
A verified parent resumes without any secret. Optional saved-login/password
procedures retain their existing behavior when no input was supplied; a cached
session can still work, and an actual prompt without input remains a blocker.
Model context and journal bindings never contain the input. Shell-composed and
unrelated commands do not receive the pipe. Automatic planner suggestions for
credential-dependent sequences remain excluded until their role is qualified.

### Console maintenance

`skycom procedure maintain --allow chrome-console-capture-v1 --profile-label Travis`
now uses the registered console qualification protocol. Its durable maintenance
record is scoped to the profile; qualification allocates a fresh owned tab and
private output for each trial. A stale or missing admission runs full regression
and three real console trials. A fresh admission is retained without UI actions.
Quarantine still requests repair without dispatch. The existing scheduled job
remains scoped to disposable Keychain; this command does not change its scope.

### Scheduled workflow scope

The existing launchd job reads an owner-only `scope.json` on each tick. Configure
its next tick explicitly with:

```sh
.venv/bin/python -m skycom.procedure_schedule configure \
  --allow keychain-disposable-roundtrip-v1 \
  --allow chrome-console-capture-v1 --profile-label Travis
```

Only registered maintenance protocols are accepted; profile-dependent protocols
require a profile. Invalid configuration leaves the previous scope intact; a
malformed, exposed, or symlinked file stops execution. A missing configuration
retains the original Keychain-only default. Configuration changes do not interrupt
an active tick; each tick snapshots scope before executing. The job still runs at
a 24-hour interval, without RunAtLoad or KeepAlive. `run-now` asks launchd to run it
without killing an active cycle. Desktop trials use the shared execution lease;
this coordinates Skycom tasks, not human input or unrelated automation.

Scheduled Chrome profile/console ticks now preflight Accessibility in the actual
job process before invoking maintenance. Missing permission creates an owner-only
`last-tick.json` with `status: prerequisite_missing`, the exact executable, and no
cycle ID; exit code is 2. No regression suite or desktop operation starts. This
check does not establish Apple Events permission, Chrome JavaScript settings, or
session readiness. Those still require live protocol verification after access is
granted. Keychain-only ticks do not require Accessibility.

### Verify the installed app actually launches

The Ente installer recipe revision 2 accepts `--launch` on `procedure run`.
It requires Ente to be closed already; it does not quit a user's running app.
The verified private copy must expose a window at its exact process/path, then
quit normally. Focus is restored and launch participates in desktop ownership.
Without `--launch`, the original install-only behavior remains. A launch failure
cannot pass the `requested_launch_verified` check. This does not test fresh-user
onboarding or model-driven installation selection; the copied app shares the
existing Ente user profile. Failed launch/readback/cleanup remains a failed task.

Installer qualification now accepts the same explicit download/launch flags as
execution: `skycom procedure qualify ente-auth-install-check-v1 --launch` qualifies
the cached-installer launch mode. Existing Ente must be closed before qualification.
Each of three trials receives independent copied-bundle/process readback and bounded
cleanup. Full regression is required. Status and promotion use those same flags;
admission for launch=true does not authorize another parameter mode. A reviewed
promotion can then gate `procedure run ... --launch --durable --promoted-only`.
Qualification and proof harness restoration are distinct from general app onboarding.

### Memory for prepared task bindings

JEV recipe candidates now include aggregate evidence for the exact prepared
parameters, separated into current-source and historical counts. Parameters are
compared locally; query/draft content, paths and arbitrary error text are never
included in the memory projection. Only fixed failure-stage names can leave it.
Missing parameter receipts do not establish a match. Exact equality is intentionally
strict: a different output path is a different binding, so these counts do not
claim generalized account-level reliability. Ordinary planner memory still supplies
broader procedure history. Whole-version quarantine remains authoritative and cannot
be cleared by changing parameters. Memory is not authorization or qualification.

### Learned browser guidance and compatibility

The structured browser controller now has a task-scoped registry hook in
`learned_browser.py`. It selects from enabled, model-qualified recipe descriptions
using the current request and observed page; unrelated tasks keep the default.
The selected artifact and hash are journaled for resume. Tool schemas, origin
binding and outcome verification remain authoritative. An unavailable/invalid
registry falls back to the original controller. Guidance is not reused after a
switch to an unqualified model. A registry entry must pass separate production
controller acceptance before being enabled; a LABS/4 success alone is insufficient.
