# Private website password input

`skycom private-fill --help` describes the new input command. It fills a password field and never submits the form.

Discover the exact Chrome profile, tab and field first. Then an operator can run:

```sh
skycom private-fill --profile-label 'EXACT OBSERVED PROFILE' --tab-id OBSERVED_ID --origin https://example.test --ref r3
```

The command requests the password without echo. Do not put a password in the task or shell arguments. `--input-fd` accepts an inherited read-only pipe above descriptor 2, containing exact UTF-8 bytes terminated by EOF. Ordinary model commands do not yet receive such a pipe automatically.

The active profile and tab must match. The page origin must match exactly and the reference must identify one visible, writable password field. Input/change events are dispatched; other form values are checked immediately afterward. A later page event can still change fields, so a whole-login workflow must check preservation again before submission and independently verify the signed-in account afterward.

Code-driven isolated Chromium and HTTPS-server tests cover successful filling, unchanged username/company, wrong origin/reference, rejected credentials and authenticated redirect. Native Chrome supplied-password login remains unverified; isolated model-driven login is measured separately. No Paylocity account was used in these tests.

## Model-driven structured Chrome use

The structured controller can request private input with an action containing only the observed field reference. The operator explicitly binds the profile/tab and enables the one-use channel:

```sh
skycom do --structured --chrome-tab OBSERVED_ID --chrome-profile 'EXACT OBSERVED PROFILE' --password-prompt 'Log in using private input; preserve the existing username and company; verify the account page'
```

For an unattended caller that already owns a credential pipe, `--password-input-fd FD` replaces the hidden prompt. Do not place the password in the command. Input is consumed at the password action and cannot be replayed automatically. Resuming requires fresh input; it is not retained in task storage.

This connection has an isolated real-model/browser/server test: Qwen completed the fixture in two actions; Gemma did not. Current isolated comparisons also cover rejected credentials, corrected-password recovery, reordered fields and redirect/account verification. Qwen completed three recovery trials; the Gemma instruction experiment improved redirect development completion from 0/3 to 2/3, without qualifying for production promotion. These are development/transfer results, not sealed held-out evidence. Native Chrome live verification remains pending. See the current experiment page at `/terminal`.

## Production isolated-browser CLI

Private input also works with an already bound Skycom Playwright tab:

```sh
skycom do --browser-tab 1 --password-prompt \
  'Log in using private input; preserve the existing username and company; verify the account page'
```

An explicit `--browser-tab` selects structured execution automatically; `--structured` remains accepted for compatibility. Start/navigate the owned browser session first, and use its observed tab ID. The assigned origin must be HTTPS for private filling. `--password-input-fd FD` accepts an inherited read-only pipe instead of the hidden prompt. This is an isolated browser session, not a Chrome profile or saved-password store.

The CLI consumes input once. A separate owner-only Unix-socket message body carries the value; it is not part of command arguments, model action JSON or task journals. The server rechecks session, tab, origin, observation and password-field identity before filling. It returns fixed status only and suppresses private-operation exception details. Other form fields are checked by the existing private-fill implementation. Independent login completion still requires page/account verification.

October14: three real CLI/subprocess/socket runs with Qwen completed a synthetic HTTPS redirect/account journey in16.82,12.01,12.26seconds, three decisions each. The third run additionally rejected wrong origin, stale observation and non-password targeting, leaving the password empty. Artifact scans found no synthetic secret. The owned test server alone trusted its ephemeral self-signed certificate; ordinary browser-server TLS behavior is unchanged. No native Chrome, saved-autofill or arbitrary-site reliability claim follows from these tests.

Rejected-password production CLI tests use a random invalid private input, require exactly one rejected submission with unchanged username/company and no authenticated session, and require rejection in the final user-visible result. These runs omit fixed outcome checks so an early verifier cannot skip the requested report. Successful handling of a rejection is not a successful login. Observed completion messages now include short, deduplicated, supported quotes from the latest page; stale or unsupported quotes are excluded.

## Fill-only isolated-browser handoff

For a validated fill-only command, inspect the tab and use its exact HTTPS origin:

```sh
skycom private-fill --browser-tab 1 --origin https://example.test --prepare
```

Preparation consumes no password. It reads the current tab, requires a unique password field, validates the target, and prints `next_command`. Run that command yourself for a hidden prompt, or supply an inherited read-only `--input-fd`. Multiple password fields require `--field-label` with the exact observed label. Filling revalidates the target, checks other field values, and issues no submit action. The page can still react to input events; this is not a guarantee against arbitrary website event handlers.

When the ordinary controller suggests a private-input command for an isolated browser, code now prepares this bounded handoff from its actual successful browser read. A model-written task such as “click Login” is not forwarded. The final status is `INPUT REQUIRED` (exit 2), not successful authentication. Missing/changed/ambiguous targets produce an explicit handoff error. Native Chrome binding and full-login execution remain separate paths.
