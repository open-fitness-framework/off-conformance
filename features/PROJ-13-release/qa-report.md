# QA Report: PROJ-13 Release: Version Tag, `release` Approval, GitHub Release with the Generated Archive (#61)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** `e91398e` (CI dry run on the PR merge commit `0c001f3`)

## Result
**Production-ready:** Yes (for the dry run; the first real release needs the two human prerequisites)
- Acceptance criteria: 17 of 19 passed in full; AC-10 and AC-11 are verified statically and in the dry run only (no tag pushed, the environment `release` does not exist yet)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `scripts/release.py set-version 0.3.0.dev1` set `pyproject.toml` and `uv.lock` (`uv sync --locked` and `uv lock --check --offline` accept the result); `0.3-draft.1` fails with "is not a version of the scheme … must be 0.3.0.devN", `0.3.0.dev2` without a section fails with "CHANGELOG.md has no section for 0.3.0.dev2"; nothing is changed on failure (unit tests).
- ✅ AC-2: `pyproject.toml` and `uv.lock` carry `0.3.0.dev1`; `CHANGELOG.md` (Keep a Changelog) has "Unreleased" and "0.3.0.dev1" (four core classes of `0.3-draft`, no extensions); `off-conformance --version` prints `off-conformance 0.3.0.dev1 (OFF 0.3-draft)`.
- ✅ AC-3: PRD, stack, operations, CLAUDE.md and README describe the scheme; no `0.3-draft.N` remains (test `test_no_document_names_the_old_tags`).
- ✅ AC-4: archives `off-conformance-0.3.0.dev1.tar.gz` / `.zip`, one top-level folder, committed tree without `features/`, `.factory/`, `.github/`, every generated file (signed `.jwt` reports, TEST-ONLY keys, fixture copies) and `VERSION` = `0.3.0.dev1`.
- ✅ AC-5: two builds byte-identical (locally and in CI with `--twice`); the CI builds on Linux and Windows have the same `SHA256SUMS` (job "Same bytes on Linux and Windows"), and a local rebuild of the same merge commit on another machine gives the same checksums.
- ✅ AC-6: in the unpacked archive `uv run --locked off-conformance check` exits 0 (351 cases, no findings); the fake-adapter run reports `suite.version` `0.3.0.dev1`, 347 passed, 0 failed, 0 harness failures, 0 skipped, 1 withdrawn, 3 disputed passed (locally and in CI via `.github/scripts/verify-archive`).
- ✅ AC-7: `LICENSE`, `LICENSE-DATA`, `vendor/off-specification/LICENSE`, `SOURCE.md`, `SHA256SUMS` present; no `.git`, `.venv`, caches, coverage files or reports (test `test_archive_of_the_suite`).
- ✅ AC-8: wrong format (`v0.3.0.dev1`, `0.3-draft.1`), tag not reachable from `origin/main`, tag ≠ version, `pyproject.toml` mismatch and missing `CHANGELOG.md` section each fail in the guard job with a clear message before any build (unit tests with a real git repository).
- ✅ AC-9: publish needs `guard`, `checks` (all `.factory/setup.json` checks via `run-checks` + immutability) and `reproducible` (needs both builds, Linux built twice); verified in the PR run (publish skipped as a dry run, all others green).
- ⚠️ AC-10: the publish job runs in `environment: release` with `needs` on all checks; waiting for approval depends on the environment's required reviewer (human prerequisite, not yet created). Verified statically only.
- ⚠️ AC-11: `gh release create` with both archives, `SHA256SUMS`, `--notes-file` (changelog section + summary), `--verify-tag`, and `actions/attest-build-provenance` for both archives. Verified statically and in the dry run (artifact contents); `gh attestation verify` can only be run after the first real release.
- ✅ AC-12: every action pinned to a commit SHA; top-level `permissions: {}`, read-only jobs, only the publish job has `contents: write`, `id-token: write`, `attestations: write`; only `GITHUB_TOKEN`; `actionlint` (with shellcheck) green; no `--clobber`, no tag push, no delete; an existing release fails the run.
- ✅ AC-13: a missing case, a changed expectation, changed/removed/added committed files, a reformatted `case.json` and disallowed transitions fail with `<case>: <file>: <member>: …`.
- ✅ AC-14: the three allowed transitions (with and without `replacedBy`), `statements` changes and new cases pass; without a lower version tag the check prints "first release, the check is skipped".
- ✅ AC-15: unit tests cover every transition, a changed expectation, a removed case, a changed source and the first release (`tests/test_release_immutability.py`, `tests/test_release_cli.py`).
- ✅ AC-16: the workflow runs on `workflow_dispatch` (dry run only; `dry-run: false` fails) and on pull requests that change the workflow or its scripts; this PR's run kept `release-0.3.0.dev1` (archives, `SHA256SUMS`, `release-notes.md`). A manual dispatch can only be tried after the merge (the workflow must be on `main`).
- ✅ AC-17: the summary names OFF `0.3-draft`, commit `8c3a7b8…`, protocol version 1, cases per class and status, the disputed cases with their issue, the gate `--fail-under 100` and the reached value, and the changes since the previous release (or "first release").
- ✅ AC-18: README section "Releases" (download, run, verify with `SHA256SUMS`, `gh attestation verify`, rebuild); operations section 10 (flow, dry run, immutability, bad release, failed reproduction) and section 11 (environment and tag ruleset with the pattern `[0-9]*.[0-9]*.[0-9]*`).
- ✅ AC-19: `generate`, `check`, `coverage --fail-under 100` exit 0; `factory-verify` green on `e91398e`; the release notes of the dry run are in the PR.

## Edge Cases
- ✅ EC-1: `v0.3.0.dev1` and `0.3-draft.1` fail the format check.
- ✅ EC-2: a tag on a feature-branch commit fails ("not reachable from origin/main").
- ✅ EC-3: rejection or timeout of the `release` environment publishes nothing (publishing is the only step after approval); documented in operations section 10.
- ✅ EC-4: an existing release fails the guard and again the publish job; `gh release create` never overwrites.
- ✅ EC-5: an edited released case fails, naming case, file and member.
- ✅ EC-6: disputed → active with a changed expectation fails (`expected: changed`).
- ✅ EC-7: changed `statements` pass.
- ✅ EC-8: differing builds fail naming the first differing entry (unit tests for tar and zip).

## Bugs
None.

## Security
- No secrets: only `GITHUB_TOKEN`, least permissions per job, `persist-credentials: false` on every checkout.
- Workflow inputs (`version`, tag name) reach shell commands only through environment variables, never through `${{ }}` inside `run:`; the guard validates the version against the scheme before anything is built.
- The archive contains generated JWS and TEST-ONLY private keys by design (spec); nothing of it is committed, and gitleaks is green.

## Automated Tests
- Unit: `tests/test_release_version.py`, `tests/test_release_immutability.py`, `tests/test_release_archive.py`, `tests/test_release_cli.py` (81 tests; `off_conformance.release` 94–100 % line coverage). The full suite passes (2323 tests).
- CI: workflow "Release" dry run on this PR: guard, checks and immutability, builds on Linux and Windows, same bytes, archive verification; publish skipped.

## Screenshots
None (no UI).
