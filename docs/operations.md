# Operations: off-conformance

> Created by `/init` on 2026-11-30. Basis: the Software Factory operations conventions (`conventions/README.md` in the factory repo).
> **off-conformance is a test suite and is not deployed as a service.** It reaches its users as a Git checkout or a release archive (GitHub Release). The service parts of the convention (environments, tiers, state, backup, health, observability, watchdog, flags) do not apply. Every deviation is listed under "Deviations" below with a reason. The setup follows `off-core`, which is in the same situation.
> **Never put secret values here**, only their names.

## 1. Environments and placement

| Environment | Where | Trigger | Data |
|---|---|---|---|
| test | GitHub runner (CI only), Python 3.12 and the newest stable release | every PR, push to `main` | the suite itself: `cases/`, `fixtures/`, generated test keys and signatures |
| staging | – (none) | – | – |
| production | – (none). Releases are **GitHub Releases** | a version tag (`0.3.0.devN`, later `0.3.0`, `0.3.0.postN`) on `main`, with approval on the GitHub environment `release` (PROJ-13, section 10) | – |

Server provisioning: none. No domain.

## 2. Orchestration tier

- **Tier:** none (not deployed as a service)
- **Reason:** off-conformance is a set of files and a CLI that implementers run locally or in their own CI. Nothing runs permanently.
- **Target tier later:** none.

No environment runs on the factory server, so no capacity calculation is needed.

## 3. State, backup and restore

**State:** none. No database, no volumes, no files written at runtime that outlive a run. `state` is empty and backup is disabled.

Checked runtime behaviour (from `docs/stack.md` and the specs PROJ-3 to PROJ-5):
- `off-conformance generate` writes only into the repository working tree, inside the case directories (`case.json`, `artifacts.json`, signed reports, `keys/TEST-ONLY-<name>.private.jwk.json`, copies of shared fixtures), and only files that are fully determined by committed sources (deterministic signing, keys derived from names). Deleting the git-ignored outputs loses nothing; they are regenerated.
- `off-conformance check` regenerates the suite in a temporary directory, which it removes, and writes nothing to the working tree (PROJ-4).
- `off-conformance run` generates a fresh copy of the suite in a temporary directory, gives every adapter call its own copy of the case directory and its own temporary output directory, and writes reports (including per-case diagnostics under `cases/<id>/`) only to the directory given with `--report-dir`. Without `--report-dir` it writes no files. It keeps nothing between runs (PROJ-5).
- `off-conformance coverage` (PROJ-12, no spec yet) is planned to read the suite and print or write a report and to keep nothing between runs; its spec must say so or add the state here.
- The adapter under test is a separate program owned by its implementer.
- Not state either: local caches (`.venv/`, the uv cache, `.mypy_cache/`, `.ruff_cache/`, `.pytest_cache/`, coverage files), the CI coverage report kept as a workflow artifact with GitHub's retention (PROJ-2), and the files of a GitHub Release, which are rebuilt from the tag (PROJ-13).

- **Source of truth:** the GitHub repository. Released versions are immutable: a tag is never moved, and its GitHub Release archive is never replaced.
- **Offline key copies:** none needed. There is no signing key for releases, and test keys are derived from their names (`docs/stack.md`).
- **Staging data:** not applicable.

## 4. Health

None. A test suite has no endpoints. `/livez`, `/readyz` and `/health` do not apply, and `health.components` is empty.

The equivalent of a health check is the CI run on `main` (all checks green, including `off-conformance check`: every case valid and regeneration byte-identical) and the Dependabot alerts.

## 5. Observability and watchdog

- **Logs and host metrics:** off (no host)
- **App metrics (`/metrics`):** off (no process)
- **Watchdog:** none (no heartbeat, no backup, no restore test)
- **GitHub Actions probe:** off
- **External HTTP check:** none

Instead:
- **Dependabot alerts and security updates:** vulnerable dependencies appear as alerts and PRs; version update PRs come from `.github/dependabot.yml` (PROJ-2).
- **CI failures on `main`** notify the maintainers through GitHub.
- **Secret scanning:** the organisation's managed workflow `tf-scan-for-secrets.yml` (gitleaks) runs on every push.
- **Commit messages:** the organisation's managed workflow `tf-conventional-commits.yml` checks the commits of every pull request; `tf-autosquash.yml` squashes fixup commits on the comment `/autosquash`. Both are managed by the organisation and not changed in this repository.
- **Security reports** come in through GitHub private vulnerability reporting (section 11).

## 6. Secrets

None. No Infisical project and no repository or environment secrets:
- no package index (Git tags only);
- the release workflow (PROJ-13) creates the GitHub Release with the built-in `GITHUB_TOKEN`;
- test keys are derived from their names and are never secrets. Generated private key files and JWS are git-ignored, so the secret scanner has nothing to flag. The published TEST-ONLY keys of the vendored specification examples (PROJ-11) are committed but are not secrets either, and gitleaks with default rules does not flag them.

## 7. Feature flags

- **OpenFeature + flagd:** not applicable. A test suite has no runtime flags. Unfinished cases are kept out of the active set with `status` (only `active` cases count).

## 8. Additional requirements

| Requirement | Decision |
|---|---|
| Independence from `off-core` | No code, data or expected results from `off-core`; different language and cryptographic libraries (`docs/stack.md`). Reviewers check that expected results cite the specification, not an implementation |
| Reproducible fixtures | Deterministic ECDSA (RFC 6979) and name-derived keys; `off-conformance check` fails if regeneration changes any byte (from PROJ-3/PROJ-4) |
| Immutable releases | Released cases never change. Corrections get new case ids and the old case gets `status: withdrawn`. The release workflow enforces this against the previous release tag (immutability check, section 10). Release tags cannot be moved or deleted (tag ruleset, section 11) |
| Licensing | Apache-2.0 for code and schemas, CC-BY-SA-4.0 for cases and fixtures. `LICENSE-DATA` contains the attribution line to copy. The release archive carries both license files |
| Material taken from the specification | The README of `off-specification` licenses examples, JSON Schemas and test vectors under Apache-2.0 and the specification text under the OFF variant of the W3C Document License, which allows using and adapting portions in software and its documentation. Cases that reuse examples (Appendix A, guides, PROJ-11) and the normative-statement inventory that quotes the text (PROJ-12) name the source and keep its attribution. The license files the README links (`LICENSE.md`, `LICENSE-CODE`) are not yet in `off-specification`; that is tracked there, not here |
| No network access | Neither the tooling nor the protocol needs the network. The adapter protocol forbids network access for adapters; JSON Schema validation runs with remote `$ref` loading off. Artifact URIs in cases (`https://…`) are identifiers only and are resolved through `artifacts.json`, never fetched. The only command that downloads is `scripts/sync_examples.py`, which a person runs to update the vendored specification examples and text (PROJ-11, PROJ-12) |
| External services | None at runtime. Only for development, CI and release: GitHub (repository, Actions, Dependabot, Releases), PyPI for the locked dependencies (`uv sync --locked`, hashes in `uv.lock`) and the Python builds uv installs. Specification links (`specRefs`, `issue`) are references for humans and are not fetched |
| Self-contained cases | A case directory holds everything an adapter needs; `artifacts.json` paths never leave it, and shared fixtures are copied in by `generate` (#2) |
| Test keys and signed fixtures | Test keys are derived from their names and labelled `TEST-ONLY`; private key files and JWS are generated and git-ignored, never committed. The only committed private keys are the published TEST-ONLY keys of the vendored specification examples (PROJ-11), which `check` allows only there. No real key ever enters the repository. No scanner exceptions are needed |
| Adapter protocol compatibility | The protocol is a versioned document (version 0 is the reading of #3; PROJ-5 publishes version 1 with `protocolVersion` in `info`). A breaking change gets a new protocol version and a "History" entry |
| Case lifecycle | Only `active` cases count. `disputed` cases link a specification issue and are reported separately without counting as failures; `withdrawn` cases stay in the suite with a reason |
| Independent use | A second implementation must be able to run the suite using only this repository's documentation (case format, adapter protocol, README) |
| Distribution | Git tags and GitHub Releases only; no package index (PyPI is a non-goal in the PRD) |
| Supply chain | Three runtime dependencies (`docs/stack.md`), locked in `uv.lock`; Dependabot for uv and Actions (PROJ-2); GitHub Actions pinned to commit SHAs (PROJ-2); `CODEOWNERS` requires owner review for `.github/`, `.factory/`, `pyproject.toml` and `uv.lock`; build provenance attestation for the release archive (PROJ-13) |
| Python versions | Minimum 3.12 (`requires-python`), tested on 3.12 and the newest stable release in CI (PROJ-2) |
| Quality gates | ruff (format, lint), mypy strict, pytest with ≥ 90 % line coverage, actionlint with shellcheck (from PROJ-2, pinned and checksum-verified in `.github/scripts/actionlint`), `off-conformance check` (from PROJ-3). The same checks run in `factory-verify` (`.factory/setup.json`) and in CI (PROJ-2, `.github/scripts/run-checks` reads `.factory/setup.json`); each check enters `.factory/setup.json` with the feature that adds it |
| Data protection | No personal data. All fixtures are synthetic |
| Availability target, retention, data location | None: no service, no data |
| Spec tracking | The suite tracks `0.3-draft`. Ambiguities go as issues to `open-fitness-framework/off-specification`; the affected case is marked `disputed` and links the issue |

## 9. Deviations from the convention

| What | Instead of the convention | Reason | Date |
|---|---|---|---|
| Deployment | No staging and production, no tier, no hosts | off-conformance is a test suite, not a service | 2026-11-30 |
| Pipelines | Project-owned `.github/workflows/ci.yml` (PROJ-2) and `release.yml` (PROJ-13) instead of the `factory-pipelines` caller workflow `delivery.yml` | `factory-pipelines` v0.1 always builds a container image and deploys with Compose, which does not fit a test suite | 2026-11-30 |
| `.factory/delivery.json` | Not created; platform check `delivery-config` not added | No delivery pipeline, so no configuration for it | 2026-11-30 |
| Platform check `workflows` | Added by PROJ-2 together with `ci.yml`, not by `/init` | Without `delivery.yml` there is no project workflow to check before PROJ-2 (the organisation's managed `tf-*` workflows are not ours to change) | 2026-11-30 |
| Platform specs | Only PROJ-1 (conventions check) and PROJ-2 (CI, adapted to uv); PROJ-3 to PROJ-7 of the templates not generated | No health endpoints, deploys, state or runtime to observe | 2026-11-30 |
| Secrets | None, no Infisical project | No hosts, no package index; the release uses `GITHUB_TOKEN` | 2026-11-30 |
| Feature flags | Not applicable | No runtime | 2026-11-30 |

## 10. Runbooks

- **CI red on `main`:** read the failing check in the Actions summary and fix it in a PR. Nothing is deployed, so there is nothing to roll back.
- **`off-conformance check` reports changed bytes after regeneration:** a source, the generator or a dependency changed signing or canonicalisation. Never update digests just to get green: find the cause. If the change is intended (a new case or a corrected source), the PR updates the sources and every digest that pins them together.
- **A dependency update makes `check` fail on every signed output:** a new `cryptography` or `rfc8785` version changed RFC 6979 signing or JCS output (it should not: both are fixed by their RFCs). Do not regenerate to get green: pin the previous version in `uv.lock`, reproduce with the RFC 6979 A.2.5 tests (`tests/test_keys_and_signing.py`) and the golden digests (`tests/examples/golden.sha256`), and report the regression upstream. Regenerating would change the bytes of every released signed fixture.
- **An implementation disagrees with a case:** decide whether it is a bug in the implementation, a wrong case, or a spec ambiguity. Wrong case before release: fix it in a PR. Wrong case after release: new case id, old case `withdrawn`. Ambiguity: issue against the specification, case `disputed` with the link.
- **Release (PROJ-13):** the workflow is `.github/workflows/release.yml`, the script `scripts/release.py`.
  - **Version scheme:** one PEP 440 string for the tag, `pyproject.toml`, the archive's `VERSION` and the archive names, without a `v` prefix: `0.3.0.dev1`, `0.3.0.dev2`, … while the tracked specification is `0.3-draft`; once the specification publishes 0.3.0, `0.3.0`, then `0.3.0.post1`, `0.3.0.post2`, … for corrections.
  1. **Prepare (pull request):** move the entries of `## [Unreleased]` in `CHANGELOG.md` into a new section `## [<version>] - <date>`, run `uv run python scripts/release.py set-version <version>` (sets `pyproject.toml` and `uv.lock`; fails for a version outside the scheme or without its section), then `uv sync --locked`, and merge the pull request into `main`.
  2. **Tag:** `git tag <version> <commit of main>` and `git push origin <version>`.
  3. **Checks (automatic, nothing published):** the job *Guard* checks the tag format, that the tag commit is reachable from `main`, that the tag equals the `pyproject.toml` version, that `CHANGELOG.md` has its section and that no release exists for the version. *Checks and immutability* runs every check of `.factory/setup.json` and the immutability check against the previous release (the highest version tag lower than the version; none for the first release). *Build archives* builds both archives twice on Linux (byte comparison) and once on Windows, runs the suite from the unpacked archive (`check` and a fake-adapter run, `suite.version`), and writes `SHA256SUMS` and the release notes; *Same bytes on Linux and Windows* compares the checksums.
  4. **Approve:** the job *Publish the GitHub Release* waits in the environment `release`. Review the summary of the run (release notes and `SHA256SUMS`) and approve. Rejecting it or letting it time out publishes nothing; the tag stays, and the next attempt is a new run for the same tag (re-run the workflow) or a new version.
  5. **Publish (automatic after approval):** a GitHub Release for the tag with `off-conformance-<version>.tar.gz`, `.zip`, `SHA256SUMS` and the release notes (the `CHANGELOG.md` section and the generated summary), and a build provenance attestation for both archives. `.devN` versions are marked as pre-release. Check it with `gh attestation verify off-conformance-<version>.tar.gz --repo open-fitness-framework/off-conformance` (and the `.zip`).
  - **Immutability check:** every case of the previous release still exists; its `case.json` and committed files are byte-identical except for `statements` and the status transitions active → withdrawn (`withdrawnReason`, optional `replacedBy`), disputed → active (`issue` dropped, expectation unchanged) and disputed → withdrawn. A failure names the case, the file and the member: withdraw the edited case (restore its released content, set `status: withdrawn`) and add the corrected one under a new id. Run it locally with `uv run python scripts/release.py immutability --version <version>`.
  - **Dry run:** Actions → Release → *Run workflow* with `dry-run: true` and the version (it must already be in `pyproject.toml` and `CHANGELOG.md`). Everything of steps 3 runs without approval and without publishing; the main-branch check is skipped (no tag). The archives, `SHA256SUMS` and `release-notes.md` are kept as the workflow artifact `release-<version>` (30 days). Pull requests that change the release workflow, `.github/scripts/verify-archive`, `scripts/release.py` or `src/off_conformance/release/` run the same dry run with the version of `pyproject.toml`. Starting the workflow manually with `dry-run: false` fails: a release is published only from a pushed tag.
  - **Archive failed to reproduce** (*the two builds differ*, naming the first differing entry, or Linux and Windows differ): do not publish. Find the source of the difference (a generator or dependency change, a new Python or zlib in the pinned Python 3.12), fix it in a pull request and release a new version.
  - **Rebuild a release yourself:** check out the tag, `uv sync --locked`, `uv run python scripts/release.py archive` and compare `dist/SHA256SUMS` with the release's `SHA256SUMS`.
- **Bad release:** tags and releases are never moved, deleted or replaced (the workflow fails if a release for the version exists). Publish the next version (`0.3.0.devN+1`, or `0.3.0.postN+1` after 0.3.0) with the fix, and name the bad version and the problem in its `CHANGELOG.md` section. If a case of the bad release is wrong, withdraw it and add a replacement under a new id.
- **Vulnerability in a dependency:** merge the Dependabot PR (or upgrade by hand); release if the tooling in the archive is affected.
- **Update the vendored specification examples and text (PROJ-11, PROJ-12):** run `uv run python scripts/sync_examples.py <commit>` with the `off-specification` commit to track. It is the only command that downloads; it replaces `vendor/off-specification/examples/` and `vendor/off-specification/open-fitness-framework-spec.md` and rewrites `SOURCE.md` and `SHA256SUMS`, so the whole folder is at one commit. Then run `off-conformance generate` and `off-conformance check`: `generate` fails if a rebuilt example report does not have the digest the example pins (the example and report are named). Review the changed cases in the PR; if an example now contradicts the specification text, raise it on `off-specification` and mark the affected case `disputed` instead of editing the vendored copy. A changed spec text turns into `check` findings about `inventory/statements.json` (a statement whose text is gone, a keyword outside every statement, a case naming a removed id): update the inventory by hand (unchanged statements keep their ids, new ones get the next free number of their section, `docs/coverage.md`), map the cases, then run `off-conformance coverage`.
- **Spec change (new draft):** open a tracking issue, write specs for the changed and new cases, update the tracked spec version.

## 11. One-time steps (human)

- [ ] GitHub Actions allowed in the repo (Settings → Actions → General)
- [ ] Dependabot alerts and security updates on; private vulnerability reporting on (Settings → Code security)
- [ ] Branch protection on `main`: PR required, CI checks required (organisation rulesets once Terraform covers this repository; until then a repository ruleset)
- [ ] Tag ruleset for the release tags (pattern `[0-9]*.[0-9]*.[0-9]*`, which matches `0.3.0.dev1`, `0.3.0`, `0.3.0.post1`): tags cannot be moved (no non-fast-forward updates) or deleted. The organisation ruleset "[tf] Prevent tag deletion" covers deletion; moving must be blocked too (PROJ-13)
- [ ] Before the first release (PROJ-13): GitHub environment `release` with the maintainer as required reviewer and deployments only from tags matching `[0-9]*.[0-9]*.[0-9]*` (Settings → Environments → `release` → Deployment branches and tags → Selected branches and tags → add a tag rule). No secrets in the environment: the workflow uses only `GITHUB_TOKEN`
- [ ] Optional: immutable releases on (Settings → General → Releases), so a published release cannot be edited
- [ ] Add `SECURITY.md` (supported versions, report through GitHub private vulnerability reporting)

## 12. Check by the factory

- **Date:** 2026-12-01 (PROJ-1, issue #9)
- **Result:** no contradiction to "not deployed as a service" and no new deviation. Gaps closed in this document: runtime behaviour of `check`, `run` and `coverage` in section 3, the managed commit workflows in section 5, and eight operational requirements that had no row in section 8. No question for the project owner was needed.
- **Basis:** briefing, PRD, accepted proposals #2 and #3, `docs/stack.md`, `docs/design-system.md`, the specs PROJ-2 to PROJ-5, `.factory/setup.json`, `.gitignore`, `.github/`, `pyproject.toml` and the code, against the factory's operations conventions and the deviations in section 9.
- **Code:** only the skeleton exists (`off_conformance` with the `--version` entry point, no subcommands). The check of runtime behaviour therefore relies on `docs/stack.md` and the specs PROJ-3 to PROJ-5.

| Checked item | Finding |
|---|---|
| State | None. `generate` writes reproducible files into case directories; `check` and `run` work in temporary directories; reports go only to `--report-dir`. Caches, CI artifacts and release files are not state (section 3) |
| External dependencies | No network code in the tooling (only `argparse` and the standard library so far; no runtime dependency yet). GitHub, PyPI and uv's Python builds are used only for development, CI and release (section 8, "External services") |
| Operational requirements | Independence from `off-core`, reproducible fixtures, immutable releases, licensing, supply chain and spec tracking were already mapped. Added: material taken from the specification, external services, self-contained cases, test keys and signed fixtures, adapter protocol compatibility, case lifecycle, independent use, distribution (section 8) |
| Briefing against #2, #3 and the PRD | The briefing's committed JWS and committed test-only private keys (principle 4, section 4.5), its JOSE library option (`joserfc`), its open license question and its extra-codes question are superseded by #2, #3, the PRD and `docs/stack.md`. No open contradiction |
| Deviations | The seven deviations in section 9 still hold. `actionlint` passes today on the managed `tf-*.yml` workflows, so the check `workflows` from PROJ-2 does not need to touch them |
| Secrets | None needed. No secret value, private key, PEM block, JWK with `d` or JWS in the repository; `.gitignore` reserves the generated outputs for PROJ-4 |
| `docs/stack.md` against `.factory/setup.json` | Consistent: install `uv sync --locked`; checks ruff format, ruff check, mypy strict, pytest with coverage. `actionlint` (PROJ-2) and `off-conformance check` (PROJ-3) come with the features that add them |
| Specification license | `off-specification` licenses examples and test vectors under Apache-2.0 and its text under an adapted W3C Document License (its README), which answers the briefing's open point. Its README links `LICENSE.md` and `LICENSE-CODE`, which are not yet in that repository |
