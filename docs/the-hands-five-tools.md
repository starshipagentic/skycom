# The hands — skycom's tool lanes

skycom's model does not click pixels when something has a name. These are the lanes it issues, in
cost order. The original helpers are binaries in `~/bin/`. The three PDF helpers now also ship
inside Skycom (`skycom tool TOOL` with the `pdf` extra). `realbrowse` also ships in the
core package; its deterministic commands need no Laya library. The native ax and Keychain websecret helpers also ship in core. axmouse and axlocate ship with the native extra. Only dlaya remains external.
Every helper supports `--help`.

Help text below is transcribed from the installed binaries on 2026-10-10, not invented.

## The doctrine

> **Named control → `ax`. Unnamed control → `dlaya`. Pixel-only surface → `axlocate` + `axmouse`.
> The browser is its own lane.**

`ax`'s own header states it: *"if a control is ADDRESSABLE BY NAME, use this, not a vision model.
Model-driven GUI control is for pixel-only surfaces."* Picking the wrong lane is the most common way
to make a task slow.

---

## `ax` — deterministic macOS UI control via AppleScript

```
ax menus   <app>                      list menu bar items
ax menu    <app> "<menu>"             list items in one menu
ax click   <app> "<menu>" "<item>"    click a menu item (toggles checkboxes)
ax mark    <app> "<menu>" "<item>"    show the checkmark state of an item
ax keys    <app> <text>               activate app, type text
ax key     <app> <keycode> [mods]     raw key code, e.g. ax key Calculator 53
ax copy    <app>                      send Cmd+C and print the clipboard
ax windows <app>                      list window names
ax front   <app>                      bring app forward (activate)
ax run     [file|-] [args…]           run ARBITRARY AppleScript (file, or stdin with '-')
```

No model in the loop at all. Cheapest and most reliable lane — prefer it.

## `dlaya` — Laya decides which unnamed control to click

```
dlaya "Clear the display" --app Calculator
dlaya "Click the digit 7" --app Calculator --criteria "the numeric keypad digit, NOT a bit toggle"
dlaya "Turn on Light appearance" --app "System Settings" --steps 6
dlaya "..." --dry            # decide only, DO NOT act (see what it would click)
dlaya "..." --json           # machine-readable trace
```

Pipeline: **AX tree (pyobjc, no signed helper) → element table → Laya decides (`:8020`) → AX acts →
verify.** ~0.3–0.7 s per decision.

Two things to internalise:

- **`--criteria` is how you win.** The hard cases are digit-vs-bit-toggle and "Force Quit" matching
  "clear". Author the criteria; don't hope.
- **`dlaya` supplies the decision, you supply the judgment.** Its own help says so: *"YOU author the
  criteria, set the guards, decide when to stop."*

## `realbrowse` — your real signed-in Chrome

```
realbrowse [--account A] [--url U] [--tab T] [--tab-id ID] [--steps N] [--allow-destructive]
           <goal> | find <text> | click <ref> | fill <ref> <text> | navigate <url>
```

Drives **real logged-in Chrome** through the Apple Events JS bridge — your actual profiles and
sessions, not a fresh automated browser. Per-step brain is Laya, local.

Note `--allow-destructive` is off by default, and the verbs (`find`/`click`/`fill`/`navigate`) are
deterministic — reach for those before handing it a freeform goal.

## `axlocate` + `axmouse` — the pixel-only lane

```
axlocate "Proof of ID"        # -> "x y" of the best match's centre (exit 1 if not found)
axlocate --all "Date"         # every match: x y text
axlocate --dump               # all recognized text with points (debug)
axlocate --left "Date"        # a point to the LEFT of the match (--right/--above/--below too)
```

Apple Vision OCR, on-device, ~0.3–0.5 s, no cloud. Turns *"the Proof-of-SSN checkbox"* into `(x, y)`
so the UI lanes aren't blind.

```
axmouse pos                       # print current cursor x y
axmouse move X Y
axmouse click X Y [--right] [--double]
axmouse doubleclick X Y
axmouse drag X1 Y1 X2 Y2 [--steps N] [--hold MS]
axmouse down X Y | axmouse up X Y     # manual press/release (advanced)
```

Real hardware-style mouse via CGEvent. **Screen coordinates, origin TOP-LEFT.** The drag /
double-click / coordinate-click primitive the AX and vision lanes were missing.

The `--left` / `--right` / `--above` / `--below` flags on `axlocate` exist because the thing you need
to click is usually *next to* the text you can read — a checkbox beside a label. Use them instead of
guessing offsets.

## `pdffill` · `pdfstamp` · `pdfclean` — forms

```
pdffill fields claim.pdf                         # list fields (empty = flat PDF -> use pdfstamp)
pdffill fill in.pdf out.pdf name="Travis" date="09/29/2026" agree=Yes
```

`pdffill` fills **real AcroForm fields by name**, deterministically. If `fields` comes back empty the
PDF is flat and you want `pdfstamp` instead; `pdfclean` removes annotations. `pdffill fields` is the
cheap way to find out which kind of PDF you are holding — do that first.

## `websecret` — Keychain passwords and 2FA

```
websecret get  <name>            print the password for <name>
websecret code <name>            print the current 6-digit TOTP (2FA) code for <name>
websecret user <name>            print the stored username/account for <name>
websecret has  <name>            exit 0 if a password exists, else 1
websecret list                   list names that have a stored password
websecret set  <name> --user U   store a password (prompts, hidden) — THE OWNER runs this, not the model
websecret set-totp <name>        store a TOTP secret (prompts for the base32 key) — owner only
```

This is what lets a login flow actually finish: `websecret user github` → safe to type into the email
field, `websecret get github` → fill the password, `websecret code github` → the live 2FA code.

**The `set` / `set-totp` halves are the owner's, not the model's.** The model reads secrets; it never
stores them.

---

## Not in this repo

The dlaya helper still lives outside this package.
The native ax, OCR, mouse, Keychain, PDF and Chrome helpers are now
packaged under `src/skycom/lanes/`, with original source hashes in
`docs/tool-source-provenance.json`. External lanes also assume these services:

- **Laya** — System-1 reflex model on `:8020/v1/systemone`
- **Ollama** — `:11434`, skycom's own System-2

`TOOLS` in `cli.py` lists only `["ax", "dlaya", "realbrowse", "pdffill", "websecret"]`; the STATUS
panel greys out whatever is missing, so skycom degrades instead of breaking. Whether these ship with
skycom, become their own package, or stay prerequisites is **undecided** — see `CONTEXT.md` §5.
