# PROJ-2: CI (uv, Python 3.12 and newest)

**Status:** Planned
**Type:** Platform
**Created:** 2026-11-30

## Dependencies
- PROJ-1 (Conventions check)

## Prerequisites (human)
- [x] GitHub Actions is allowed in the repo (Settings → Actions → General)
- [x] Dependabot alerts and security updates are on (Settings → Code security)

## User Stories
- As the project owner I want every pull request to run all quality gates on Python 3.12 and the newest stable release automatically so that I only merge tested changes.
- As the factory I want CI to run the same checks as `factory-verify` so that green locally and green in CI mean the same.
- As a maintainer I want dependency updates as pull requests so that vulnerable libraries are replaced quickly.

## Out of Scope
- Releases, the `release` environment, the release archive (PROJ-13)
- Docker image, test environment, health endpoints, deploys: off-conformance is a test suite (see `docs/operations.md`)
- The case format, generator, runner and cases themselves (PROJ-3 onwards)
- Changing the organisation's managed workflows `tf-*.yml`

## Acceptance Criteria
- [ ] AC-1: Given a pull request is opened or updated, or a push to `main` happens, when GitHub starts the workflows, then `.github/workflows/ci.yml` installs with `uv sync --locked` and runs every check from `.factory/setup.json` on Python 3.12 and on the newest stable CPython release, and the run on this spec's PR is green on both.
- [ ] AC-2: Given the workflow runs, then it shows every check with its result in the job summary, not just the first red one.
- [ ] AC-3: Given a change that breaks formatting, introduces a ruff or mypy finding, or drops coverage below 90 % lines, when CI runs, then it fails and the summary names the failing check.
- [ ] AC-4: Given `uv.lock` does not match `pyproject.toml`, when CI runs, then it fails at install instead of updating the lock file.
- [ ] AC-5: Given the coverage report is produced, when the run finishes, then the report is attached as a workflow artifact.
- [ ] AC-6: Given `.github/dependabot.yml`, then Dependabot opens weekly update PRs for uv and GitHub Actions.
- [ ] AC-7: Given the workflow file, then every third-party action is pinned to a full commit SHA (with the version as a comment), and the workflow has `permissions: contents: read` and nothing more.
- [ ] AC-8: Given `factory-verify` runs, then `.factory/setup.json` contains the platform check `workflows` (`actionlint`), added by this spec together with `ci.yml`, and all checks are green.
- [ ] AC-9: Given the repo, then neither the workflow nor any file in the repo contains secrets, private key material or JWS.
- [ ] AC-10: Given a push to `main`, when the workflow runs, then it checks and tests and publishes nothing. _(after merge)_

## Edge Cases
- EC-1: A check fails only on the newest Python → fix it so that both versions are green; never drop a version from the matrix to get green.
- EC-2: A new CPython release appears → the matrix entry "newest stable" moves to it in a PR of its own (Dependabot does not do this); the minimum stays 3.12 until a decision says otherwise.
- EC-3: A Dependabot PR breaks the build → CI is red on that PR, and it is not merged automatically.
- EC-4: `actionlint` is not installed on the runner or in the job image → the check installs a pinned, checksum-verified version (as `off-core` does in `.github/scripts/actionlint`).

## Technical Requirements (optional)
- `astral-sh/setup-uv` with caching; Python versions installed by uv; a matrix over `python: ["3.12", <newest stable>]`.
- One script runs every check from `.factory/setup.json` and writes the job summary, so CI and `factory-verify` cannot drift apart.
- Concurrency group per branch with `cancel-in-progress: true` for PRs.
- The workflow is project-owned. The `factory-pipelines` caller workflow is intentionally not used (deviation in `docs/operations.md`).

## Open Questions
- [ ] _none_

## Product Decisions
- Adapted from the platform template to a test suite: uv/Python matrix instead of image build and test environment (2026-11-30).
- Dependabot instead of Renovate: no GitHub App needed, same as `off-core` (2026-11-30).
