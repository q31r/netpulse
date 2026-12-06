# Contributing

Thanks for your interest in NETPULSE! Bug reports, ideas and pull requests are all welcome.

## Getting started

```bash
git clone https://github.com/q31r/netpulse.git
cd netpulse
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest
ruff check .
python netpulse.py
```

Set `NETPULSE_HOME=/some/temp/folder` while developing so your experiments do not touch your real history.

## Ground rules

1. **Keep it light.** No busy loops, no per-frame heavy work, throttle anything that spawns a process or touches the
   network, and make new background work respect ECO mode (`Monitor._iv`). Please mention the CPU impact in your PR.
2. **Single file.** The application stays in `netpulse.py`.
3. **English only.** All user-visible text, comments, docs and file contents are in English.
4. **Never crash the dashboard.** Failures in a worker or widget must degrade gracefully (see `Monitor._guard` and `Fit`).
5. **No real data in the repo.** Use documentation IP ranges (RFC 5737 / RFC 3849) in examples and screenshots.
6. **No network in tests.** Test probes against local sockets.
7. **Don't break users' files.** Data formats must stay backward compatible; add migrations instead of breaking changes.

## Making a change

* Add or update tests in `tests/` (`python -m pytest` must pass on Windows and Linux; CI checks both).
* Try your change in a real terminal too.
* UI changes: include a screenshot in the pull request.
* Add a line to the **Unreleased** section of `CHANGELOG.md`.
* Keep pull requests focused; unrelated cleanups belong in their own PR.

## Adding a theme

Add an entry to `THEMES` in `netpulse.py` (see the existing ones for the keys). `tests/test_ui.py` validates that every colour parses and
that every page renders with the theme.

## Release process (maintainers)

1. Update `VERSION` in `netpulse.py`, `version` in `pyproject.toml` and `CHANGELOG.md`.
2. Commit, then `git tag vX.Y.Z && git push --tags`.
3. The *Release* workflow checks that tag, code and `pyproject.toml` agree, runs the tests, builds the package and
   creates the GitHub release.

By contributing you agree that your work is licensed under the project's [MIT license](LICENSE).
