# Design: PROJ-13 Release: Version Tag, `release` Approval, GitHub Release with the Generated Archive

**Spec:** [spec.md](spec.md)

## A) Components
```
pyproject.toml, uv.lock                     version 0.3.0.dev1 (was 0.0.0)
CHANGELOG.md                                NEW: Keep a Changelog, sections "Unreleased" and "0.3.0.dev1"

src/off_conformance/release/                NEW: the release logic, tested like the rest of the tooling
+-- version.py                              the version scheme (parse, order, check against the spec version),
|                                           set the version in pyproject.toml and uv.lock, CHANGELOG sections
+-- archive.py                              the reproducible .tar.gz and .zip from a git commit
+-- immutability.py                         compare the cases of the previous release tag with the new tree
+-- notes.py                                release notes: CHANGELOG section + generated summary
+-- gitio.py                                the few read-only git calls (tags, trees, blobs, ancestry)
+-- cli.py                                  subcommands of the release script

scripts/release.py                          NEW: the one release script (set-version, guard, immutability,
                                            archive, notes); a thin wrapper around off_conformance.release

.github/workflows/release.yml               NEW: tag push → guard → checks → builds → publish (environment
                                            "release"); manual dry run; dry run on PRs that change it
tests/test_release_*.py                     NEW: unit tests (version, archive, immutability, notes, script)

README.md, CLAUDE.md, docs/PRD.md,          the new version scheme; download, run, verify; operations
docs/stack.md, docs/operations.md           sections 10 (release, dry run, bad release) and 11 (prerequisites)
```

## B) Data Model
**Version.** One PEP 440 string. While the tracked specification version is `A.B-draft` (today `0.3-draft`)
the only valid versions are `A.B.0.devN`; once it is `A.B.C`, the valid versions are `A.B.C` and `A.B.C.postN`
(N ≥ 1, no leading zeros, no `v`). Order: `.devN` < final < `.postN`. The previous release is the highest
tag of this scheme that is lower than the version being released.

**Archive.** `off-conformance-<version>/` holding: every file of the commit (bytes and executable bit from
git, so the result does not depend on the checkout or its line endings) except `features/`, `.factory/`,
`.github/`; every file `off-conformance generate` writes; `VERSION` (the version and a newline). Entries
are sorted by path, directories are explicit entries, every timestamp is the commit time, owner and group
are `0`/empty, files are `0644` (`0755` when executable in git), directories `0755`. The gzip header has no
file name and the commit time; zip entries use the commit time in UTC and no extra fields.

**Immutability.** For every case directory of the previous tag (`cases/<class>/<id>/`), all committed
files are compared with the new commit. Files other than `case.json` and `src/case.json` must be
byte-identical and still present, and no committed file may be added to a released case. In the two
`case.json` files, only `statements` may change, plus the members of an allowed status transition:
active → withdrawn (`withdrawnReason`, optional `replacedBy`), disputed → active (`issue` dropped),
disputed → withdrawn (`issue` dropped, `withdrawnReason`, optional `replacedBy`). Because `expected` is
never an allowed member, "disputed → active with unchanged expectation" follows automatically. Each
difference is reported as `<case id>: <file>: <member>: <what>`.

**Release notes.** The version's `CHANGELOG.md` section, then a generated summary: specification
version, vendored `off-specification` commit (from `vendor/off-specification/SOURCE.md`), adapter
protocol version, cases per class and status (disputed cases with their issues), the coverage gate value
from `.factory/setup.json` and the value reached, and the cases added, withdrawn or changed in status
since the previous release (or "first release").

Stored in: files in the repository; the archives, `SHA256SUMS` and notes only as workflow artifacts and
on the GitHub Release.

## C) Technical Decisions
- **Logic in the package, a thin script outside:** the spec asks for "a script"; `scripts/release.py`
  is it. The logic lives in `off_conformance.release` so that the existing gates (mypy strict, pytest
  with the coverage gate) cover it. It is not a subcommand of `off-conformance`, because implementers
  never need it.
- **Archive from git, not from the working tree:** the files are read from the commit with git
  (`ls-tree`, `cat-file`), written to a temporary directory, generated there with the suite's own
  generator, then packed. A checkout with CRLF line endings or stray local files builds the same bytes.
- **Standard library only:** `tarfile`, `zipfile`, `gzip`, `hashlib`. No new dependency.
- **Cross-OS proof in the workflow:** the build runs twice on Linux (byte comparison, first differing
  entry named) and once on Windows; a final step compares the SHA-256 of both. All use the same pinned
  Python (3.12) because the deflate output belongs to the zlib it ships.
- **The unpacked archive is tested:** the workflow unpacks the Linux archive and runs
  `uv run --locked off-conformance check` and a run with the fake adapter, and checks `suite.version`.
- **Tag guards before building:** format, tag commit reachable from `origin/main`, tag = pyproject
  version, CHANGELOG section, no release for the tag yet (EC-4). A manual dry run without a tag skips
  only the "on `main`" check, with a message; on PRs the version is the one in `pyproject.toml`.
- **Publishing only from a tag push**, only in the environment `release`, with `contents: write`,
  `id-token: write` and `attestations: write` on that one job; every other job reads only.
  `gh release create --verify-tag` never overwrites (no `--clobber`); the job never pushes tags.
- **Setting the version without the network:** the script edits the version line of `pyproject.toml`
  and the `off-conformance` entry of `uv.lock` directly, then the normal `uv sync --locked` accepts it.

## D) Dependencies
- No new packages. One new pinned action: `actions/attest-build-provenance` (attestation) and
  `actions/download-artifact` (hand the built files to the publishing job).

## E) Backend Needed?
No. A script, a workflow and documentation.

## F) Operations
- **New dependencies → health check:** none (not a service).
- **New state → `state`:** none; releases are rebuilt from the tag.
- **New secrets (names only):** none, only `GITHUB_TOKEN`.
- **Feature flag:** none.
- New environment `release` and the tag ruleset are the human prerequisites of the spec (operations
  section 11).

## Decision Log
- **Read files from git for the archive** | **Alternative:** `git archive` | **Trade-off:** `git archive`
  applies `export-ignore` and its own metadata; reading blobs ourselves keeps every byte of the archive under
  the script's control (2026-12-04).
- **Compare every committed file of a released case** | **Alternative:** only `case.json` and `src/` |
  **Trade-off:** stricter, but `artifacts.json`, inputs and `.gitignore` pin the bytes an adapter sees; an
  added file in a released case is also a change (2026-12-04).
- **Dry run checks the version against `pyproject.toml` too** | **Alternative:** accept any version |
  **Trade-off:** a dry run fails exactly like the real run would, so the version must be prepared first
  (2026-12-04).
- **Windows build in every run** | **Alternative:** Linux only | **Trade-off:** a few minutes more, but AC-5
  ("also across operating systems") is checked on every release, not assumed (2026-12-04).
