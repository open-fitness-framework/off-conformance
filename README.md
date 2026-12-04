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

**Status:** not yet implemented. See the [briefing](docs/briefing.md) for the planned scope, the [PRD](docs/PRD.md) and the [feature map](features/INDEX.md).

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
