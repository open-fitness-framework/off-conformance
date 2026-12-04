# PROJ-13: Release: Version Tag, `release` Approval, GitHub Release with the Generated Archive

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-2 (CI, `.factory/setup.json` checks, SHA-pinned actions, `actionlint`), PROJ-3 to PROJ-5 (case format, `generate`, `check`, runner and its `VERSION` file, PROJ-5 AC-37), PROJ-12 and PROJ-15 (`coverage --fail-under 100`).
- `docs/operations.md` sections 1, 3, 6, 8, 10 and 11 (GitHub Releases, immutable releases, no secrets, runbook, one-time steps).

## Prerequisites (human)
The factory builds and tests everything in dry-run mode; only the real release needs these. It asks in its issue if one is needed and not ticked.
- [ ] GitHub environment `release`: required reviewer (the maintainer), deployments only from tags matching the version scheme below. It does not exist yet (the repository has `production` and `staging` only).
- [ ] Tag ruleset: release tags cannot be moved or deleted (the organisation ruleset "[tf] Prevent tag deletion" exists; moving must be blocked too).

## User Stories
- As an **implementer** I want to download one archive per release with every case already generated, so that I can run the suite, or read its cases with my own tooling, without generating anything.
- As an **implementer** I want the suite's version to follow the specification version, with several suite releases per specification version, so that I know which specification a release tests and which corrections it contains.
- As the **maintainer** I want a release to be one tag plus one approval, with every check automatic and nothing published without my approval, so that releases are safe and repeatable.
- As a **user of the suite** I want released cases never to change, and every archive to be reproducible and attested, so that results against a release stay comparable and I can verify what I downloaded.

## Out of Scope
- Creating the `release` environment or the tag ruleset (human, see Prerequisites).
- A package index (PyPI); container images.
- Automatic version bumps after a release, release trains, nightly builds.
- Signing with a release key (GPG, cosign): integrity comes from `SHA256SUMS`, the build provenance attestation and the reproducible build.
- Pinning `off-core`'s CI to a release (done in `off-core`).

## Version Scheme
- One version string is used everywhere: the git tag, `version` in `pyproject.toml` (so `off-conformance --version` and `runner.version`), the archive's `VERSION` file (`suite.version`) and the archive names. It is a valid PEP 440 version without a `v` prefix.
- While the tracked specification is `0.3-draft`, releases are `0.3.0.dev1`, `0.3.0.dev2`, … Once the specification publishes 0.3.0, the suite releases `0.3.0`, then `0.3.0.post1`, `0.3.0.post2`, … for corrections. Reports keep showing the exact `specVersion` (`0.3-draft`).
- The `0.3-draft.N` tags in `docs/PRD.md`, `docs/stack.md`, `docs/operations.md`, `CLAUDE.md` and `README.md` are replaced by this scheme.

## Release Archive
- Two archives with the same content: `off-conformance-<version>.tar.gz` and `off-conformance-<version>.zip`, each with one top-level folder `off-conformance-<version>/`.
- Content: the tagged tree without `features/`, `.factory/` and `.github/`; plus every file `off-conformance generate` writes (signed reports, TEST-ONLY private keys, fixture copies, generated indexes); plus a `VERSION` file holding the version (one line, no other content).
- Both archives are byte-reproducible from the tag: entries sorted by path, timestamps set to the tag commit's time, fixed permissions and owner, no platform-specific metadata. A script builds them, and the same script lets anyone rebuild them from a checkout of the tag.

## Release Flow
1. **Preparation (pull request):** a helper script sets `version` in `pyproject.toml` (and `uv.lock`) and checks that `CHANGELOG.md` (Keep a Changelog) has a section for that version; the change reaches `main` through a normal pull request.
2. **Tag:** the maintainer pushes the tag on a commit of `main`.
3. **Checks (no approval needed, nothing published):** tag format; tag commit reachable from `main`; tag equals `pyproject.toml`'s version; `CHANGELOG.md` section present; every check of `.factory/setup.json` (including `check` and `coverage --fail-under 100`); the immutability check against the previous release; building both archives twice gives identical bytes.
4. **Approval:** the publishing job runs in the GitHub environment `release` and waits for the required reviewer.
5. **Publish:** a GitHub Release for the tag with both archives, `SHA256SUMS` over both, and a build provenance attestation for both; the release notes are the version's `CHANGELOG.md` section followed by a generated summary.

**Generated summary in the release notes:** the specification version and the vendored `off-specification` commit, the adapter protocol version, the number of cases per class and per status (active, disputed with their issues, withdrawn), the coverage gate value, and the cases added, withdrawn or changed in status since the previous release.

**Immutability check:** every case of the previous release tag still exists. Its `case.json` and committed sources are byte-identical, except that `status` may change active → withdrawn (with `withdrawnReason`, optional `replacedBy`), disputed → active (expectation unchanged) or disputed → withdrawn, the members those transitions require or drop (`withdrawnReason`, `replacedBy`, `issue`) change with them, and `statements` may change (the mapping follows the inventory, PROJ-12). Any other difference fails the release and names the case and the member. New cases are allowed. The check reads only the git history (no download); the first release has no previous tag and skips it.

**Dry run:** the workflow can be started manually with `dry-run: true` and a version; it runs steps 3 and the archive build without approval and without publishing, and keeps the archives, `SHA256SUMS` and the release notes as a workflow artifact. CI runs the dry run on pull requests that change the release workflow or its scripts.

## Acceptance Criteria

**Version and preparation**
- [ ] AC-1: Given the helper script with a version, when it runs, then `pyproject.toml` (and `uv.lock`) carry that version, and it fails with a clear message if the version is not of the scheme or `CHANGELOG.md` has no section for it.
- [ ] AC-2: Given the repository after this feature, then `pyproject.toml` carries `0.3.0.dev1`, `CHANGELOG.md` exists (Keep a Changelog) with a `0.3.0.dev1` section (the OFF core cases of `0.3-draft` in four classes, no extensions) and an "Unreleased" section, and `off-conformance --version` prints `0.3.0.dev1`.
- [ ] AC-3: Given `docs/PRD.md`, `docs/stack.md`, `docs/operations.md`, `CLAUDE.md` and `README.md`, then they describe the version scheme of this spec and no longer name `0.3-draft.N` tags.

**Archive**
- [ ] AC-4: Given the archive script and a checkout of a tag, then it writes `off-conformance-<version>.tar.gz` and `.zip` with one top-level folder, the tagged tree without `features/`, `.factory/`, `.github/`, every file `generate` writes, and `VERSION` with the version.
- [ ] AC-5: Given two runs of the archive script on the same commit (also on different machines or operating systems), then both produce byte-identical archives.
- [ ] AC-6: Given an unpacked archive, when `uv run off-conformance check` runs in it, then it exits `0`; and when `off-conformance run` runs with the PROJ-5 fake adapter, then `summary.json` has `suite.version` equal to the version and every case passes.
- [ ] AC-7: Given the archive, then it contains `LICENSE`, `LICENSE-DATA` and the vendored `off-specification` notices, and no file outside the listed content (no `.git`, caches, coverage files or reports).

**Release workflow**
- [ ] AC-8: Given a pushed tag that does not match the scheme, is not on a commit reachable from `main`, or differs from `pyproject.toml`'s version, or a `CHANGELOG.md` without its section, then the workflow fails before building, with a clear message.
- [ ] AC-9: Given a valid tag, then the workflow runs every check of `.factory/setup.json`, the immutability check and the double build (AC-5) before the publishing job, and fails on any of them.
- [ ] AC-10: Given the checks pass, then the publishing job runs in the environment `release` and waits for approval; without approval nothing is published.
- [ ] AC-11: Given approval, then a GitHub Release for the tag is created with both archives, `SHA256SUMS` covering both, and release notes made of the `CHANGELOG.md` section and the generated summary; `gh attestation verify <archive> --repo open-fitness-framework/off-conformance` succeeds for both archives.
- [ ] AC-12: Given the workflow, then actions are pinned to commit SHAs, it uses only `GITHUB_TOKEN` with the least permissions per job, `actionlint` passes, and it never moves, deletes or replaces a tag or a release.

**Immutability check**
- [ ] AC-13: Given a previous release tag and a case of it that is missing, or whose `case.json` or committed sources differ other than by an allowed status transition (with its required members) or by `statements`, then the check fails and names the case and the member.
- [ ] AC-14: Given the allowed transitions active → withdrawn, disputed → active with unchanged expectation, and disputed → withdrawn, or new cases, then the check passes; given no previous release tag, then it is skipped with a message.
- [ ] AC-15: Given unit tests, then they cover every allowed transition, a changed expectation, a removed case, a changed source file and the first release.

**Dry run and summary**
- [ ] AC-16: Given the workflow started manually with `dry-run: true` and a version, then it runs the checks and the archive build without approval and without publishing, and keeps the archives, `SHA256SUMS` and the release notes as a workflow artifact; CI runs the dry run on pull requests that change the release workflow or its scripts.
- [ ] AC-17: Given the generated summary, then it contains the specification version, the vendored commit, the adapter protocol version, the cases per class and status (disputed with their issues), the coverage gate value, and the cases added, withdrawn or changed in status since the previous release.

**Documentation and suite**
- [ ] AC-18: Given `README.md`, then it explains where to download a release, how to run it, and how to verify it (`SHA256SUMS`, `gh attestation verify`, rebuilding with the archive script); `docs/operations.md` section 10 describes the release flow, the dry run and a bad release, and section 11 the prerequisites with the tag pattern.
- [ ] AC-19: Given the repository, when `generate`, `check` and `coverage --fail-under 100` run, then all exit `0`; every check of `.factory/setup.json` is green, and the factory's pull request contains the dry run's release notes.

## Edge Cases
- EC-1: A tag `v0.3.0.dev1` or `0.3-draft.1` → fails the format check (no `v`, PEP 440 scheme only).
- EC-2: A tag on a commit of a feature branch → fails before building.
- EC-3: The approval is rejected or times out → nothing is published; the tag stays, and the next attempt is a new run for the same tag (or a new version).
- EC-4: A release for the tag already exists → the workflow fails and never replaces it.
- EC-5: A released case was edited instead of withdrawn and replaced → the immutability check fails, naming the case.
- EC-6: A disputed case becomes active with a changed expectation (the specification decided otherwise) → the check fails; the case must be withdrawn and replaced by a new case id.
- EC-7: A spec sync renumbers statements and changes `statements` of released cases → allowed.
- EC-8: The archive build differs between the two builds → the release fails, naming the first differing entry.

## Technical Requirements (optional)
- No secrets: only `GITHUB_TOKEN`; no network during the build except GitHub and the locked dependencies (`uv sync --locked`).
- The vendored copy and the cases are never changed by the release.

## Open Questions
- [ ] _none_

## Product Decisions
- The archive is the tagged tree without the factory folders plus every generated file and a `VERSION` file, as `.tar.gz` and `.zip`, byte-reproducible from the tag (2026-12-04).
- One PEP 440 version string for tag, tooling and `VERSION`: `0.3.0.devN` while the specification is `0.3-draft`, then `0.3.0` and `0.3.0.postN`; this replaces the `0.3-draft.N` tags of the PRD (2026-12-04).
- The release enforces immutability against the previous release tag: only the status transitions active → withdrawn, disputed → active (unchanged expectation) and disputed → withdrawn, and changes of `statements`, are allowed; new cases are free (2026-12-04).
- Release preparation is a normal pull request (version and `CHANGELOG.md`); publishing needs the `release` approval; integrity comes from `SHA256SUMS`, the attestation and the reproducible build, not from a signing key (2026-12-04).
