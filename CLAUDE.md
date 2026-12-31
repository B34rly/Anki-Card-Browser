# Card Browser (Anki add-on)

The goal of this codebase is clean, maintainable code. A change that works but
leaves the code harder to read or extend is not finished.

Read before changing anything non-trivial:

- `docs/CONTRIBUTING.md`: package tour, "where to make changes", conventions.
- `docs/ARCHITECTURE.md`: module responsibilities, refresh strategy, bridge.
- The module docstring of the file you are editing. `tray/tray.py` documents
  the state contract shared across the `tray/` package.

## Commands

```
python -m pytest tests/ -q                       # full suite, from the repo root
python -m pyflakes .                             # lint (CI fails on any output)
for f in web/js/*.js; do node --check "$f"; done # JS syntax
make dist                                        # build the .ankiaddon
```

The interpreter needs `anki`, `aqt[qt6]` and `pytest`. The suite and both lint
steps must pass before a change is called done; CI runs the same three.

## Workflow

- Work on a branch and open a PR. Do not commit to `main` directly.
- One concern per PR. A refactor and a behaviour change go in separate PRs, or
  at least separate commits, so each can be reviewed on its own.
- Do not add features, options or abstractions that were not asked for.

## Design rules

These add to the conventions in `docs/CONTRIBUTING.md`; those still apply.

- **Respect the layers.** `core/` has no Qt and no HTML. `rendering/` is pure:
  plain data in, HTML string out. Collection access belongs in `core/`,
  `tray/builder.py` and `tray/details.py`. If a change needs to break a layer,
  stop and say so instead of working around it.
- **Extend what exists.** Before writing a helper, look for one. Card menus go
  through `build_card_menu`, card actions through `cardAction` /
  `selectionAction` and `CARD_ACTIONS`, bridge commands through the `_BRIDGE`
  table. A second code path for something that already has one is a defect.
- **Fix causes, not symptoms.** No special-case branch, flag, retry or timer
  added to hide a bug whose cause is not understood. Find the cause first.
- **Delete what a change makes dead.** No leftover parameters, unused
  functions, commented-out code or compatibility shims.
- **One responsibility per module.** Every module does one thing that its
  docstring states in a sentence, and no module is the default home for new
  behaviour. When a change brings a second concern into a file (a feature's
  state, handlers and persistence, for example), that concern goes in a focused
  module or mixin and the original only wires it in. A file that keeps growing
  is the sign this was skipped: split it by responsibility, not by line count.
- **Comments say why.** Explain a constraint or a non-obvious decision. Do not
  narrate the code or describe the change being made.
- **Update the docs in the same change** when a module's responsibility, the
  bridge protocol or the refresh strategy changes.

## Tests

The suite has three levels (see `tests/conftest.py`):

1. Pure logic against a real temporary `anki.Collection`.
2. Real Qt widgets offscreen, with `FakeWebView` capturing `stdHtml` / `eval`.
3. Real DOM in an offscreen `QWebEngineView` via `tests/webview_harness.py`
   (`test_dom_*.py`), including full Python-to-JS round trips.

Rules:

- **A bug fix starts with a failing test.** Write the test, run it, see it fail
  for the right reason, then fix. Say in the PR that it was seen failing.
- **A feature starts with one acceptance test at the level the user sees.** For
  anything involving the webview that is level 3. Lower-level tests are added
  only where they pin down logic the acceptance test cannot reach.
- **Test behaviour, not implementation.** Assert on what the user or the next
  layer observes: rendered structure, bridge messages, collection state. Do not
  assert on private attributes or call order unless that is the contract.
- **Every assertion must be able to fail.** No `a or b` where one side is
  always true, no bare `assert html`. Prefer a specific element or attribute
  over a loose substring that would also match unrelated markup.
- **Check a new test by breaking the code.** Revert or sabotage the change and
  confirm the test fails. A test that still passes is not testing it.
- **Do not weaken, skip or delete an existing test to get green.** If a test is
  wrong, say why in the PR and change it as its own visible step.
- **No mocks of Anki's data layer.** Use the real collection fixtures.
  `monkeypatch` is for boundaries that cannot run in a test (dialogs, `mw`).
- **No coverage targets and no padding.** Do not add tests for trivial getters
  or cases already covered. A new test must name a behaviour that could break.
- Put a test in the file for the behaviour it covers. Do not create catch-all
  files such as `test_release_fixes.py`.

## Reviewing a PR

Report in this order, and skip style nits that a linter would catch:

1. **Correctness**: bugs, unescaped user text reaching HTML, 64-bit ids passed
   as `int` through Qt signals, full re-renders where a targeted update is
   expected, per-card collection calls inside loops.
2. **Tests**: missing test for a bug fix or feature; assertions that cannot
   fail; tests rewritten to match new behaviour without explanation; any test
   weakened, skipped or deleted; tests only at level 1 for a change whose risk
   is in the DOM or the bridge.
3. **Maintainability**: layer violations, duplicated logic that an existing
   helper covers, dead code left behind, unrequested features or options, a
   module given a second responsibility or used as a catch-all, docs not
   updated for a changed contract.

For each finding give the file and line, what goes wrong, and the smallest
change that fixes it. If a design problem is bigger than the PR, say so once
instead of listing every instance.
