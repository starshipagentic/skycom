# Real owner-bound daily journeys

These are executable `skycom bench` cases, separate from synthetic web forms.
Use the checkout's `.venv/bin/skycom` until the owner chooses to repoint the
global launcher. Inference runs on Bertha's dedicated GPU runtime.

| Case | Action and completion evidence |
|---|---|
| `gmail-search` | Select Search mail, enter the bound query, submit, verify the search route and visible query, extract visible matching metadata |
| `gmail-draft` | Compose, type a unique benchmark subject and supplied body, save, reopen from Drafts, verify persisted content and empty recipient, close composer |
| `password-lookup` | Open the bound saved entry, handle a fresh Mac authentication prompt if present, reveal and read the password, record only masked proof, hide it and restore tabs |
| `password-manager` | Search saved entries, open Hugging Face details, select the native macOS password authentication method, enter owner-supplied machine password, confirm and verify details access |
| `saved-autofill` | Create a disposable Travis incognito window, select Chrome's saved-credential suggestion, submit Hugging Face Login once, verify the authenticated email through the site's same-origin identity endpoint |
| `authenticator` | Check the configured app's local Launch Services binding; absent apps are infrastructure blocks, not model failures. Entry search/code use still requires the actual app to be identified and implemented |

The harness authors the sequence, opens the bound website, supplies search/draft
text, checks the outcome and restores browser tabs. The JEV model chooses the
observed controls at each decision point. This is **not** an autonomous planning
or arbitrary website benchmark. In the login adapter, the model sees a small
bound control set; it does not generate credentials or discover a login strategy.

The Gmail draft is an intentional saved artifact. No recipient is added and
the executor never dispatches Send. Browser restoration does not mean deleting
the requested draft. Discard only explicitly identified benchmark drafts if
cleanup is requested. Gmail search does not open messages or mark them read.

The login test uses a fresh incognito session because the regular Hugging Face
session is already authenticated. It closes the owned incognito window after
verification and preserves the regular session. It does not establish two-factor
code retrieval or login across other websites.

## Private bindings and secret transport

Create `~/.config/skycom/bench-private.json` with mode `0600`. It contains only
non-secret owner bindings: `chrome_profile`, `gmail_account`, `gmail_query`,
`login_url`, and optionally `authenticator_app`. Current login implementation is
explicitly restricted to Hugging Face. Each new run snapshots this file privately
and hashes it into the manifest; changing bindings invalidates resume.

Run interactively to get a non-echoing machine-password prompt:

```sh
.venv/bin/skycom bench run \
  --models gemma-4-E4B-it-Q4_K_M gemma-4-E4B-jev-v1-Q4_K_M \
  --cases gmail-search gmail-draft password-manager saved-autofill authenticator \
  --repeats 1 --live --unlock-stdin \
  --output ~/.local/state/skycom/bench/runs/OWNER_CHOSEN_NEW_RUN
```

The unlock secret goes from parent memory through an inherited anonymous pipe
to the verified Apple authentication dialog. It is not an argument, environment
value, model input, JSON artifact or log entry. The environment contains only a
file-descriptor number. The secure field is never included in AX value
observations. Chrome fills the website password itself; the harness checks only
presence and account identity booleans.

Private mail metadata is stored separately in `private-mail-results.json` with
mode `0600`. The localhost dashboard serves only its public report and HTML,
not arbitrary files, private bindings, mail results or screenshots.

## Honest scoring

Retain failed and interrupted attempts. Wrong control selection is a model
failure; missing application/runtime access is an infrastructure block. Checks
must wait for asynchronous navigation, compose rendering, autofill suggestions
and tab closure. A model assertion that it is done cannot pass a case.

One matched trial establishes a demonstrated outcome, not a speed ranking or
regression guarantee. Require repeated trials with identical contracts and
starting states before promoting a challenge. Report wall time including setup,
decisions, action, verification and browser restoration; model loading is tracked
separately. The saved-login benchmark may generate ordinary website login-alert
emails, so large repeated sweeps should account for that side effect.

An `already_unlocked` result proves that the saved entry's details are accessible,
but does **not** count as a fresh-unlock pass. Chrome/macOS can retain recent
authentication. Do not force logout, restart the browser or weaken security
settings to manufacture the locked starting state. Link an actual locked-start
receipt separately. Similarly, a regular website session that is already signed
in cannot prove the saved-autofill login path; the disposable incognito case
provides a fresh website session while using the same profile's saved credentials.


## Saved-password retrieval (October 11 extension)

`password-lookup` defaults to Autodesk; override `password_lookup_site` in the
private binding file with the exact displayed site domain. It records lookup
success, whether a fresh unlock was exercised, and first two characters plus
`***` plus the last character. Secrets of three characters or fewer are fully
masked. Full values never enter decision requests or receipts. Reveal and hide
use observed native control geometry because AXPress did not reliably toggle
Chrome's reveal button in the live test.

Use `--cases password-manager password-lookup --unlock-stdin --live` with the
normal model/run arguments. `password-manager` is the fresh-unlock challenge;
`password-lookup` can pass with cached access but reports `unlock_exercised=false`.
This tests Chrome's macOS authentication prompt, not the login screen, FileVault,
sudo, or all permission dialogs. Unattended operation still needs the authorized
secret supplied when the run starts; no persistent secret provider is installed.
