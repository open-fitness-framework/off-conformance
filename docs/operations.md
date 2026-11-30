# Operations: off-conformance

> Created by `/init` on 2026-11-30. Basis: the Software Factory operations conventions (`conventions/README.md` in the factory repo).
> **off-conformance is a test suite and is not deployed as a service.** It reaches its users as a Git checkout or a release archive (GitHub Release). The service parts of the convention (environments, tiers, state, backup, health, observability, watchdog, flags) do not apply. Every deviation is listed under "Deviations" below with a reason. The setup follows `off-core`, which is in the same situation.
> **Never put secret values here**, only their names.

## 1. Environments and placement

| Environment | Where | Trigger | Data |
|---|---|---|---|
| test | GitHub runner (CI only), Python 3.12 and the newest stable release | every PR, push to `main` | the suite itself: `cases/`, `fixtures/`, generated test keys and signatures |
| staging | – (none) | – | – |
| production | – (none). Releases are **GitHub Releases** | tag `0.3-draft.N` on `main`, with approval on the GitHub environment `release` (PROJ-13) | – |

Server provisioning: none. No domain.

## 2. Orchestration tier

- **Tier:** none (not deployed as a service)
- **Reason:** off-conformance is a set of files and a CLI that implementers run locally or in their own CI. Nothing runs permanently.
- **Target tier later:** none.

No environment runs on the factory server, so no capacity calculation is needed.

## 3. State, backup and restore

**State:** none. No database, no volumes, no files written at runtime that outlive a run. `state` is empty and backup is disabled.

Checked runtime behaviour:
- `off-conformance generate` writes only into the repository working tree (case directories), and only files that are fully determined by committed sources (deterministic signing, keys derived from names). Deleting them loses nothing; they are regenerated.
- `off-conformance run` writes reports only to the directory given with `--report-dir` and the adapter output to temporary files per case. It keeps nothing between runs.
- The adapter under test is a separate program owned by its implementer.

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
- **Security reports** come in through GitHub private vulnerability reporting (section 11).

## 6. Secrets

None. No Infisical project and no repository or environment secrets:
- no package index (Git tags only);
- the release workflow (PROJ-13) creates the GitHub Release with the built-in `GITHUB_TOKEN`;
- test keys are derived from their names and are never secrets. Generated private key files and JWS are git-ignored, so the secret scanner has nothing to flag.

## 7. Feature flags

- **OpenFeature + flagd:** not applicable. A test suite has no runtime flags. Unfinished cases are kept out of the active set with `status` (only `active` cases count).

## 8. Additional requirements

| Requirement | Decision |
|---|---|
| Independence from `off-core` | No code, data or expected results from `off-core`; different language and cryptographic libraries (`docs/stack.md`). Reviewers check that expected results cite the specification, not an implementation |
| Reproducible fixtures | Deterministic ECDSA (RFC 6979) and name-derived keys; `off-conformance check` fails if regeneration changes any byte (from PROJ-3/PROJ-4) |
| Immutable releases | Released cases never change. Corrections get new case ids and the old case gets `status: withdrawn`. Release tags cannot be moved or deleted (organisation ruleset, once Terraform covers this repository; section 11) |
| Licensing | Apache-2.0 for code and schemas, CC-BY-SA-4.0 for cases and fixtures. `LICENSE-DATA` contains the attribution line to copy. The release archive carries both license files |
| No network access | Neither the tooling nor the protocol needs the network. The adapter protocol forbids network access for adapters; JSON Schema validation runs with remote `$ref` loading off |
| Supply chain | Three runtime dependencies (`docs/stack.md`), locked in `uv.lock`; Dependabot for uv and Actions (PROJ-2); GitHub Actions pinned to commit SHAs (PROJ-2); `CODEOWNERS` requires owner review for `.github/`, `.factory/`, `pyproject.toml` and `uv.lock`; build provenance attestation for the release archive (PROJ-13) |
| Python versions | Minimum 3.12 (`requires-python`), tested on 3.12 and the newest stable release in CI (PROJ-2) |
| Quality gates | ruff (format, lint), mypy strict, pytest with ≥ 90 % line coverage, actionlint, `off-conformance check`. The same checks run in `factory-verify` (`.factory/setup.json`) and in CI (PROJ-2) |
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
- **An implementation disagrees with a case:** decide whether it is a bug in the implementation, a wrong case, or a spec ambiguity. Wrong case before release: fix it in a PR. Wrong case after release: new case id, old case `withdrawn`. Ambiguity: issue against the specification, case `disputed` with the link.
- **Release (PROJ-13):** tag `0.3-draft.N` on `main`, approve the run in the environment `release`, check the GitHub Release (archive, `SHA256SUMS`, attestation). Details come with PROJ-13.
- **Bad release:** tags and releases are not changed. Publish the next `0.3-draft.N+1` and mark the bad version in its release notes.
- **Vulnerability in a dependency:** merge the Dependabot PR (or upgrade by hand); release if the tooling in the archive is affected.
- **Spec change (new draft):** open a tracking issue, write specs for the changed and new cases, update the tracked spec version.

## 11. One-time steps (human)

- [ ] GitHub Actions allowed in the repo (Settings → Actions → General)
- [ ] Dependabot alerts and security updates on; private vulnerability reporting on (Settings → Code security)
- [ ] Branch protection on `main`: PR required, CI checks required (organisation rulesets once Terraform covers this repository; until then a repository ruleset)
- [ ] Tag protection: tags `0.3-draft.*` cannot be moved or deleted
- [ ] Before PROJ-13: GitHub environment `release` (required reviewer: you, tags only)
- [ ] Add `SECURITY.md` (supported versions, report through GitHub private vulnerability reporting)
