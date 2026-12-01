# Design: PROJ-2 CI (uv, Python 3.12 and newest)

**Spec:** [spec.md](spec.md)

## A) Components
```
.github/
+-- workflows/
|   +-- ci.yml              project-owned CI: one job "Checks (Python X)" per matrix entry
|   +-- tf-*.yml            managed by the organisation, not touched
+-- scripts/
|   +-- run-checks          runs every check from .factory/setup.json, writes the job summary
|   +-- actionlint          pinned, checksum-verified actionlint + shellcheck, then lints
+-- dependabot.yml          weekly update PRs for uv and GitHub Actions
.factory/setup.json         gains the platform check "workflows"
docs/operations.md          one-time steps and quality gates updated for CI
```

How one CI run works, per Python version (3.12 and 3.15, the newest stable CPython today):
1. Check out the code (without keeping the token in the checkout).
2. Install a pinned uv with its cache; uv installs the Python version of the matrix entry.
3. Install with `uv sync --locked`. If `uv.lock` does not match `pyproject.toml`, the run stops here (AC-4).
4. `run-checks` runs every check from `.factory/setup.json` one after the other, keeps going after a red one, and writes a table with every check and its result to the job summary. For each red check it names the failing quality gate (formatting, lint, type check, tests, coverage below 90 %, workflow lint) and adds the relevant log lines (AC-2, AC-3).
5. The coverage report (`coverage.xml`) is uploaded as a workflow artifact per Python version, also when a check failed (AC-5).

## B) Data Model
No stored data. The only output that outlives a run is the coverage artifact, kept with a fixed retention of 14 days on GitHub (not state, see `docs/operations.md` section 3).

## C) Technical Decisions
- **One script for CI and the factory:** `run-checks` reads the check list from `.factory/setup.json`, the same file `factory-verify` reads. A check added there runs in CI automatically, so the two cannot drift apart.
- **The check name is the quality gate:** the checks are already split by gate (`format`, `lint`, `typecheck`, `test`, `workflows`). The script names the gate from the check name; for `test` it tells "coverage below 90 %" apart from failing tests by pytest-cov's message.
- **Pinned tools with checksums:** actionlint and shellcheck are downloaded at fixed versions from their GitHub releases and checked against SHA-256 values before use (EC-4), the same approach and versions as `off-core`. Locally, in the factory and in CI the same versions run.
- **"Newest stable" is explicit:** the matrix names `3.15` instead of a moving alias, so a new CPython release is a visible PR of its own (EC-2). `fail-fast: false` so a red newest version never hides the result of 3.12 (EC-1).
- **Least privilege:** `permissions: contents: read` for the whole workflow, `persist-credentials: false` on checkout, all actions pinned to full commit SHAs with the version as a comment (AC-7). Nothing is published: no release, no package, no deploy (AC-10).
- **Concurrency:** one group per PR or branch; a newer push to a PR cancels the running check, runs on `main` always finish.
- **Dependabot:** weekly for `uv` and `github-actions`, each grouped into one PR; the managed `tf-*.yml` workflows are excluded. No auto-merge (EC-3).

## D) Dependencies
- No new Python packages.
- GitHub Actions: `actions/checkout`, `astral-sh/setup-uv`, `actions/upload-artifact` (SHA-pinned).
- Tools fetched by the `workflows` check: actionlint 1.7.12, shellcheck 0.11.0 (checksum-verified, cached in the user cache directory).

## E) Backend Needed?
No. Test suite, no service.

## F) Operations
- **New dependencies → health check:** none (no service)
- **New state → `state`:** none (no `.factory/delivery.json`, deviation in `docs/operations.md`)
- **New secrets (names only):** none; the workflow uses no secrets
- **Feature flag:** none

## Decision Log
- **Decision:** project-owned `ci.yml` | **Alternative:** `factory-pipelines` caller workflow | **Trade-off:** factory-pipelines v0.1 always builds an image and deploys, which a test suite does not need (deviation already recorded in `docs/operations.md`) (2026-12-01)
- **Decision:** Bash script `run-checks` like `off-core` | **Alternative:** a Python script under `src/` | **Trade-off:** keeps CI tooling out of the shipped package and its coverage; it is linted by shellcheck through the `workflows` check (2026-12-01)
- **Decision:** matrix `["3.12", "3.15"]` | **Alternative:** a moving alias for the newest Python | **Trade-off:** needs a small PR per CPython release, but a new release can never turn `main` red unnoticed (2026-12-01)
- **Decision:** the existing pytest gate (`--cov-fail-under=90` with branch coverage) stays the 90 % gate | **Alternative:** a separate line-only coverage check | **Trade-off:** one gate and no duplicate tooling; the total counts lines and branches together, so it is not a pure line figure (assumption stated in the check of issue #13) (2026-12-01)
