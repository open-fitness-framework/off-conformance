# off-conformance

off-conformance is the language-neutral conformance suite of the [Open Fitness Framework (OFF)](https://github.com/open-fitness-framework/off-specification). It tests whether an implementation, in any language, reaches the results the specification requires.

The suite consists of:

- **test cases as files:** profiles, policies, signed reports, requests and test keys, with expected results written by hand from the specification. Every case cites the section it tests;
- **four conformance classes:**
  - evaluator: fitness decisions;
  - verifier: report authentication, including adversarial signature cases;
  - validator: valid and invalid OFF objects;
  - issuer: signed report output;
- **an adapter protocol:** an implementation provides one command-line adapter (`evaluate`, `verify`, `validate`, `sign`, `info`) that works offline on a case directory;
- **a fixture generator and a runner:** the generator produces the frozen signed artifacts; the runner executes an adapter and writes JSON, JUnit and text reports;
- **traceability:** coverage of the specification's normative statements.

The suite is independent of the reference implementation: its expected results never come from [off-core](https://github.com/open-fitness-framework/off-core), and its tooling uses different libraries. If a case and the specification disagree, the outcome is an issue against the specification.

The first version covers the OFF core.

**Status:** the OFF core cases of `0.3-draft` in four classes, released as `0.3.0.devN` (see [`CHANGELOG.md`](CHANGELOG.md)). See the [briefing](docs/briefing.md) for the scope, the [PRD](docs/PRD.md) and the [feature map](features/INDEX.md).

## Releases

**Versions.** One version string is the release tag, `off-conformance --version`, the `VERSION` file of the archive (`suite.version` in reports) and the archive names. While the suite tracks the specification draft `0.3-draft`, releases are `0.3.0.dev1`, `0.3.0.dev2`, …; once the specification publishes 0.3.0, the suite releases `0.3.0`, then `0.3.0.post1`, `0.3.0.post2`, … for corrections. Released cases never change: a correction is a new case, and the old one is `withdrawn`. Each release's notes name the specification version, the vendored specification commit, the adapter protocol version, the cases per class and status and the changes since the previous release.

**Download.** Every [GitHub Release](https://github.com/open-fitness-framework/off-conformance/releases) has `off-conformance-<version>.tar.gz` and `off-conformance-<version>.zip` (same content), and `SHA256SUMS`. An archive holds one folder `off-conformance-<version>/` with the suite, its tooling and every generated file (signed reports, TEST-ONLY keys, fixture copies), so its cases can be read with your own tooling without generating anything.

**Run.** With [uv](https://docs.astral.sh/uv/):

```
tar -xzf off-conformance-<version>.tar.gz
cd off-conformance-<version>
uv run --locked off-conformance check
uv run --locked off-conformance run --adapter "<command>" --report-dir reports
```

**Verify.**

```
sha256sum --check SHA256SUMS            # both archives match the published checksums
gh attestation verify off-conformance-<version>.tar.gz --repo open-fitness-framework/off-conformance
gh attestation verify off-conformance-<version>.zip --repo open-fitness-framework/off-conformance
```

The archives are byte-reproducible from the tag. To rebuild them, check out the tag and run `uv sync --locked` and `uv run python scripts/release.py archive`; `dist/SHA256SUMS` then equals the published `SHA256SUMS`. How a release is made (version, `CHANGELOG.md`, tag, approval) is in [`docs/operations.md`](docs/operations.md), section 10.

## Development

The tooling is Python ≥ 3.12, managed with [uv](https://docs.astral.sh/uv/):

```
uv sync --locked
uv run off-conformance --version
uv run pytest
uv run off-conformance generate     # build every case under cases/ from its sources
uv run off-conformance check        # regenerate in a temporary directory and validate every case
uv run off-conformance generate --out <dir>   # a complete generated copy of the suite
uv run off-conformance run --adapter "<command>" --report-dir reports   # run the suite against an adapter
```

The case format (`case.json`, `artifacts.json`, the comparison rules and the rules of `off-conformance check`) is documented in [`docs/case-format.md`](docs/case-format.md), with JSON Schemas in [`schema/`](schema/). How cases are written as sources and generated (manifest, placeholders, test keys, deterministic signatures, adversarial JWS) is in [`docs/generator.md`](docs/generator.md). Signed reports and test keys are generated, never committed: run `off-conformance generate` after a fresh checkout before running cases from the working tree. The adapter protocol (version 1: commands, inputs, result formats, exit codes, timeout, reports of `off-conformance run`) is in [`docs/adapter-protocol.md`](docs/adapter-protocol.md); `run` generates its own copy of the suite, so it works on a fresh checkout.

All checks are listed in [`.factory/setup.json`](.factory/setup.json); conventions in [`docs/stack.md`](docs/stack.md). `.github/scripts/run-checks` runs all of them and prints a summary, exactly as CI (`.github/workflows/ci.yml`) does on Python 3.12 and the newest stable CPython release. The `workflows` check (`.github/scripts/actionlint`) downloads pinned, checksum-verified versions of actionlint and shellcheck on first use.

## License

- Code, schemas and tooling: [Apache License 2.0](LICENSE).
- Test cases and fixtures (`cases/`, `fixtures/` and everything generated from them): [CC BY-SA 4.0](LICENSE-DATA). See `LICENSE-DATA` for the attribution to use when you share them.
- The vendored worked examples of the OFF specification (`vendor/off-specification/`): unchanged copies under the [Apache License 2.0](vendor/off-specification/LICENSE); source and commit in [`SOURCE.md`](vendor/off-specification/SOURCE.md). The cases built from them are licensed like every case.
- The vendored specification text (`vendor/off-specification/open-fitness-framework-spec.md`): an unchanged copy under the specification's adapted W3C Document License (see [`SOURCE.md`](vendor/off-specification/SOURCE.md)).
