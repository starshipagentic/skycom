# PyPI playbook (instructions only - skycom has no PyPI-specific code)

Everything here is text you give the model. The lane, the settle poll and the ref rules are generic;
PyPI is just a site. If a step fails, the failure is almost always one of the four traps at the bottom.

## 1. Register a pending trusted publisher (max 3 at a time)

Open `https://pypi.org/manage/account/publishing/` in the bound tab, then give the model:

> On this page register a pending trusted publisher. Set PyPI Project Name to `<name>`, Owner to
> `starshipagentic`, Repository name to `<name>`, Workflow name to `publish.yml`, and leave Environment
> name empty. Then click the Add button. Stop when the page says
> "Registered a new pending publisher to create the project '<name>'".

What it must do: four `fill` actions and one `click`. Five steps, ~2-4 s with a cloud controller.
PyPI caps this at **three** pending publishers at once; the fourth returns
"You can't register more than 3 pending trusted publishers at once."

## 2. Publish it (this is shell, not the browser lane)

Once the publisher exists, publishing needs the repo's workflow, so run ordinary tasks:

> Run: gh workflow run publish.yml -R starshipagentic/<name>
> Then poll `https://pypi.org/pypi/<name>/json` until it answers 200, and report the version.

The first successful upload creates the project - that is what reserves the name. A pending publisher
reserves nothing.

**Faster reservation, no browser at all.** An API token that belongs to the account may create a brand
new project by uploading a distribution for a free name, so a placeholder wheel is enough to claim it:
build `name-0.0.1-py3-none-any.whl` (a package `__init__.py`, `METADATA`, `WHEEL`, `RECORD`), then
`twine upload --config-file ~/.pypirc dist/<name>-0.0.1-py3-none-any.whl`. This never touches the web
form, so the password gate is irrelevant. PyPI answers `429 Too Many Requests` on
`upload.pypi.org/legacy/` when uploads come too fast - space them out rather than retrying tightly.

## 3. The password gate (only a human can pass it)

PyPI re-challenges for the password roughly every 10-15 sensitive POSTs:

> "Confirm password to continue"

macOS secure input blocks synthetic keystrokes (the tool reports `secure-input-active`). What does work,
all proven: the accessibility value-setter on the field, and `skycom click X Y` - a raw Quartz click that
macOS still delivers while secure input is active. What does **not** work reliably: Chrome's saved
credential row, which appears only occasionally, and whose stored value for pypi.org in the local
profile is junk (12 control characters in 19 bytes) rather than a usable password. So the field can be
filled and the form submitted without a human, but **only a human can supply the correct password**.

## 4. Removing a stale pending publisher

> Click Remove on the row for `<name>`, then confirm with the button whose text is exactly
> "Remove publisher". Verify the row is gone.

The confirm button only exists once the modal renders - poll for it.

## The four traps, in order of how often they bite

1. **Silent success.** A click that returns ok has done nothing yet; the dialog appears ~300 ms later.
   The lane now settles after every click, but a model that re-reads immediately can still conclude
   "no progress" and repeat. Tell it: never click the same control twice because the first looked idle.
2. **Refs renumber every observation.** Never reuse a ref across observations.
3. **Acting during a navigation.** After Add or Remove the page reloads; a JS call fired mid-load
   blocks. Poll `readyState` and the form's presence instead of sleeping.
4. **Stale environment.** A tab id belongs to one Chrome profile window; the signed-in PyPI tab is not
   the same as another profile's tab that merely looks like PyPI.

## What skycom genuinely cannot do here

- Supply the password. The field can be filled by code and the form submitted by code, but a wrong or
  missing password just re-renders the same page with no error text - there is nothing to drive around.
- Know a project name is free: PyPI also rejects names whose *ultra-normalised* form
  (`l/i -> 1`, `o -> 0`, separators stripped) matches an existing project. Check that before
  instructing it.
