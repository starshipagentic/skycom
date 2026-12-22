# Terminal control regression

Required user journey: `skycom "in a new cmux terminal tab, cd to my ~/clients/syra folder"`.

This is a separate computer-control area; Calculator results do not establish it.
The current fast path is `cmux-new-terminal-directory-v1`, called before model
availability checks. Exact supported requests use no model inference. Natural
language outside the bounded grammar still uses the ordinary controller.

Supported forms:

- `in a new cmux terminal tab, cd to my ~/clients/syra folder`
- `open a new cmux tab in ~/clients/syra`
- `create a new cmux workspace at /absolute/path`

The adapter uses cmux's native RPC commands, binds the source workspace, creates
an independently identified destination terminal, quotes the path, sends input
only to the destination, and checks a fresh nonce plus shell PWD from that
terminal. An echoed input command is not proof. Failure stops the recipe; it
never falls back to foreground keystrokes. Missing directories fail before UI
changes. Receipts are saved under `~/.local/state/skycom/bench/terminal/`.

Record Choose (recipe admission), Execute (destination input accepted), Complete
(fresh directory proof), origin (procedural vs model), timing and API calls.
Five unit tests cover the exact request, nonmatching scope, shell quoting, target
binding, socket failure and rejection of an echoed command as completion. These
are synthetic contract tests, not live app passes.

## Live result, October 14

The real CLI request selected the recipe without invoking Gemma or another model.
It stopped in 0.031 seconds: `cmux control unavailable: ... Broken pipe`.
No terminal input was sent. Live completion is NOT established.

The installed cmux executable is in the app bundle, absent from this process's
PATH. The adapter discovers the bundle and the last socket path. Both cmux sockets
rejected read-only identity requests from this process. The official API documents
cmux-process-only access as a default; this is a possible cause, not a verified
configuration diagnosis. Test the same command from a cmux shell to distinguish
process ancestry from socket/service failure. No access settings were weakened.

Reference: https://cmux.com/docs/api

## Required next variants

| Task | Acceptance | Status |
|---|---|---|
| New tab, same workspace | New ID; same workspace; verified cwd; no input to original | Implemented; live socket prerequisite blocked |
| New workspace | New workspace and surface IDs; verified cwd | Implemented; not live verified |
| Directory containing spaces | Correct quoting and verified exact directory | Contract tested; not live verified |
| Missing directory | No UI mutation; explicit missing prerequisite | Implemented |
| Existing/current tab | Explicit ID and idle shell; cannot type into running Skycom | Not implemented |
| Standalone Ghostty | Discover app-specific control and verification | Not implemented |
| General shell command | Exact destination, exit status and output verification | Not established by directory recipe |

Current-shell `cd` needs particular care: a child Skycom process cannot change its
parent shell's working directory. It requires shell integration or a separately
identified idle terminal. Never reinterpret it as permission to create a new tab.

## Compound requests, v2

A follow-up action is parsed separately from the directory. Supported follow-ups
are `ls` (including ordinary flags/path operands) and `pwd`, with `and`, `then`,
or `and then`, and optional `run`. Quoted directory names keep literal `and` text.
Unsupported follow-ups produce an explicit unsupported-action result, not a bogus
missing directory. They are not silently executed as arbitrary shell code.

Verification requires the fresh destination-shell PWD plus command exit status 0.
Tests execute the generated commands in real Bash and Zsh; a failing ls cannot
pass. These transport tests do not impersonate live cmux tests.

Owner's original live receipt `1791990477518554000.json` verified new-tab/cwd success
in 0.492302 seconds. The v2 compound attempt from this external process was
blocked by the same socket disconnect, before input, in 0.033 seconds. Retry the
compound command from the owner's cmux shell for a live end-to-end result.

### Structured terminal workflow (current ordinary CLI route)

Ordinary terminal requests now use `terminal_intent.py` to produce an app,
scope, cwd, argv, completion mode, titles and post-launch interaction. Commands
are no longer limited to `ls` and `pwd`. Only repeatedly verified exact requests
can bypass a model call, and cached plans must match the current schema.

`terminal_engine.py` binds new destinations and verifies actual job cwd/TTY and
exit/process status. For cmux it can request workspace/tab titles and verify
their readback. `terminal_interaction.py` implements the NavCom Recent Sessions
view with screen preconditions and postconditions. Other post-launch requests
are explicitly unsupported rather than silently ignored. A running process
alone does not prove an interactive task is complete.

The named workspace/NavCom acceptance case is in
`bench/fixtures/terminal-workspace-navcom.json`. The full Qwen workflow passed
on October 14 in 12.57 seconds; evidence is recorded in the portability/NavCom
diary and `terminal-learning/navcom-acceptance-latest.json`. This one acceptance
run is not proof of repeated reliability or an autonomous learning gain.
# Optional cmux connection recovery

For a requested cmux operation, Skycom first probes the control socket. If cmux
explicitly rejects external process ancestry, Skycom can configure its supported
owner-only `automation` mode, back up the JSONC configuration, reload it, and
restart only the CLI listener when the installed version needs that step.
It verifies connectivity before dispatching the requested operation and never
automatically replays a mutation whose result is uncertain.

This runs on demand, not during installation or import. Without cmux, Ghostty,
Apple Terminal, and other Skycom operations do not invoke this setup. Explicit
Off/password modes are preserved. Set `SKYCOM_CMUX_AUTO_SETUP=0` to disable
automatic setup. The listener-restart fallback needs native accessibility
support and macOS Accessibility permission; it reports that prerequisite if
unavailable rather than quitting the user's cmux sessions. Automatic setup is
version-gated to cmux 0.64.17 or newer; unknown older versions are left unchanged.

## Current terminal and parent shell directory

Enable in the shell where you want current-tab requests:

```sh
eval "$(skycom shell-init zsh)"
# For Bash, use: eval "$(skycom shell-init bash)"
skycom "in this current Apple Terminal tab, cd to ~/clients/syra and run pwd"
```

This prints and installs a shell function for that session; Skycom does not
edit your startup files. The generated code is fixed integration code, not
model-generated code. It calls the normal Skycom executable. Finite current-tab
commands run as foreground child processes on the existing TTY. The wrapper
then reads a directory as data, changes the parent shell directory, and records
an acknowledgement. The receipt stays incomplete until this acknowledgement.

The terminal application must match the launching environment. This does not
type into another busy terminal. Current-tab interactive programs, title changes,
and post-launch interactions remain unsupported; new destinations retain their
existing interactive support. An assistant without an attached foreground TTY
cannot use this integration to control an arbitrary existing tab.

