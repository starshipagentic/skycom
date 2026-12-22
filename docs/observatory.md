# Skycom Observatory

Local website: **http://127.0.0.1:8046**.

Restart from this checkout:

```sh
.venv/bin/skycom bench observatory --port 8046
```

The site presents everyday task cards, complete attempt counts, successful
medians, model search and sorting, selectable experiments, per-trial verification
flags, methodology, and a downloadable safe evidence projection. It refreshes
every five seconds. Desktop and mobile layouts are checked with real Chromium.

The design takes inspiration from the local Semantic Observatory: clear research
hierarchy, inspectable results, model comparison, and explicit limitations. It
does not modify that project or publish anything. A possible merge is future
work, not performed here.

## Evidence boundary

The three featured experiments are `v3-overnight-daily`,
`v2-everyday-state-aware`, and `v1-all-models`, under
`~/.local/state/skycom/bench/runs`. Each remains a separate experiment. The
featured names are explicit in `src/skycom/observatory.py`; new experiments must
be added deliberately. Failed attempts are never filtered from these reports.

Only an allowlisted projection is served: model/case/trial/status, timings,
verification flags, and manifest hash. No raw events, errors, mail content,
credentials, password masks, runtime tokens, machine paths or screenshots are
served. The HTTP server binds loopback, checks Host, disallows arbitrary file
paths, and uses a restrictive content security policy. No external assets,
analytics, hosted models, build toolchain or npm dependencies are required.

The site reads receipts; it cannot start a run or operate the desktop. The older
single-run dashboard remains available separately through `skycom bench serve`.

## Validation and known limits

The October 11 overnight run completed 36 scheduled attempts: 25 passed, five
were already unlocked, and six required the owner's phone. Audit verified 105
native JEV decisions. No failed model decisions were observed in this run.
Both models passed three trials each for Gmail search, draft persistence,
saved-password website login, and saved-password retrieval. Fresh Mac unlock
was observed once for stock Gemma; JEV Gemma only encountered cached access.

The suite does not establish general autonomous planning, arbitrary websites,
phone authentication, FileVault, lock-screen access or every admin dialog.
Intentional drafts remain unsent and have no recipients. The secret must be
supplied when a run starts; a persistent overnight credential provider is not
implemented. Three repeats support repeatability evidence, not a broad success
guarantee or p95 latency claim.

Final validation: 432 automated tests passed in 19.959 seconds. The wheel built
and includes all three website assets. All six benchmark-owned Bertha runtimes
were verified stopped. The local site was opened in Travis Chrome.


October 12 phone revision: dark palette, all 29 model configurations selected
by default, Model Lab before daily-task cards, and compact 65-pixel phone rows
inspired by Semantic Observatory's mobile grid layout. Tap a model for its trials.
Fresh-unlock results display fresh passes and cached access explicitly. Added
separate fresh-JEV and spaced-unlock experiments; they are not merged into the
previous daily-task results.

The LAN server is explicitly bound with
`.venv/bin/python -m skycom.observatory --host 192.168.1.64 --port 8046`.
It serves the same safe projection and exact Host allowlist. The default remains
loopback-only. The address may change if the Wi-Fi lease changes.
