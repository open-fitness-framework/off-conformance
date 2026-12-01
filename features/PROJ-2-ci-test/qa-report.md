# QA Report: PROJ-2 CI (uv, Python 3.12 and newest) (#13)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-01 · **Commit:** `019c5ac` (CI run [46737443161](https://github.com/open-fitness-framework/off-conformance/actions/runs/46737443161) on PR #14)

## Result
**Production-ready:** Yes
- Acceptance criteria: 9 of 9 testable before the merge passed; AC-10 is checked after the merge
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `ci.yml` runs on `pull_request` and on `push` to `main`, installs with `uv sync --locked` and runs `.github/scripts/run-checks`, which reads every check from `.factory/setup.json`. Run on PR #14: "Checks (Python 3.12)" (CPython 3.12.16) and "Checks (Python 3.15)" (CPython 3.15.2, the newest stable release) both green.
- ✅ AC-2: the job summary holds a table with every check, its command and its result. Tested locally with four broken gates at once: all four rows were red, the fifth green, each with its own details block.
- ✅ AC-3: tested in a scratch worktree. Unformatted code → `format` red, "Formatting (ruff format)"; unused import → `lint` red, "Lint (ruff check)"; missing annotation → `typecheck` red, "Type check (mypy strict)"; an untested function (coverage 80.49 %) → `test` red, "Coverage (pytest-cov: off-conformance needs >= 90 %)"; a failing test → `test` red, "Tests"; an invalid workflow expression → `workflows` red, "Workflow lint (actionlint, shellcheck)". Exit code 1 in every case.
- ✅ AC-4: with a dependency added to `pyproject.toml` but not to `uv.lock`, `uv sync --locked` stops with "The lockfile at `uv.lock` needs to be updated, but `--locked` was provided" (exit 1) and leaves `uv.lock` unchanged. In CI this is the install step, before any check.
- ✅ AC-5: the run on PR #14 has the artifacts `coverage-python-3.12` and `coverage-python-3.15` (`coverage.xml`, kept 14 days). The upload step also runs when a check failed (`if: !cancelled()`).
- ✅ AC-6: `.github/dependabot.yml` has the ecosystems `uv` and `github-actions`, both `interval: weekly`; valid against the Dependabot schema (`check-jsonschema --builtin-schema vendor.dependabot`).
- ✅ AC-7: `actions/checkout`, `astral-sh/setup-uv` and `actions/upload-artifact` are pinned to full commit SHAs (looked up from the release tags) with the version as a comment; `permissions: contents: read` and nothing else; `persist-credentials: false`.
- ✅ AC-8: `.factory/setup.json` has `"workflows": ".github/scripts/actionlint"`. It passes locally, in `factory-verify` and in both CI jobs. The actionlint and shellcheck checksums in the script were compared with the release checksum file (actionlint) and with downloaded archives (shellcheck).
- ✅ AC-9: no secret, private key, PEM block or JWS in the repository (search for key headers and JWS-like strings found nothing); the workflow uses no `secrets.*`; gitleaks green in CI and in `factory-verify`.
- ⏳ AC-10 _(after merge)_: the workflow has no publish, release or deploy step and only read permission, so a push to `main` can only check and test. The first run on `main` after the merge shows it.

## Edge Cases
- ✅ EC-1: `fail-fast: false`; both versions green today, the matrix keeps both.
- ✅ EC-2: the newest version is written as `3.15` (not a moving alias), with a comment that a new CPython release moves it in a PR of its own.
- ✅ EC-3: no auto-merge anywhere; Dependabot PRs run the same CI.
- ✅ EC-4: `.github/scripts/actionlint` downloads actionlint 1.7.12 and shellcheck 0.11.0, verifies SHA-256 and caches them; it does not rely on a preinstalled actionlint (the CI runner has none in the PATH it uses).

## Bugs
- None.

## Security
- No findings. Read-only token, credentials not persisted in the checkout, all actions SHA-pinned, downloaded tools checksum-verified, no secrets used. The managed `tf-*.yml` workflows were not changed and are excluded from Dependabot.

## Automated Tests
- Unit: no new Python code; the existing tests stay green (coverage 96.97 % on 3.12 and 3.15).
- CI scripts: `run-checks` and `actionlint` are checked with shellcheck by the `workflows` check; the failure paths were tested by hand as described under AC-3.

## Screenshots
- None: no UI. The evidence is the CI run linked above.
