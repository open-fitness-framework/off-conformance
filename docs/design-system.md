# Design System: Format and Output Guide

> Decided with `/init` on 2026-11-30. off-conformance has no UI. Its "design" is the case format that implementers and reviewers read, the adapter protocol implementers build against, and the output of the runner. The factory follows this guide for every case, schema and CLI change. It is aligned with `off-core`'s design system and the accepted proposals [#2](https://github.com/open-fitness-framework/off-conformance/issues/2) and [#3](https://github.com/open-fitness-framework/off-conformance/issues/3).

## Principles

1. **Data first.** A case is readable and reviewable without running any code. The runner is a convenience; another harness can execute the same cases.
2. **The specification is the vocabulary.** Type, member and code names are the specification's names. No synonyms, no abbreviations of our own.
3. **Deterministic.** Same sources, same bytes: generated artifacts, indexes and reports do not depend on order, clock, locale or platform.
4. **Strict and explicit.** Every expectation names what must hold and why (spec reference). Nothing is matched loosely without saying so.

## Cases

- **Layout:** `cases/<class>/<id>/case.json`, plus the case's inputs. `<class>` is `core-evaluator`, `core-verifier`, `core-validator` or `core-issuer`.
- **Ids:** `<class without "core-">-<topic>-<nnn>`, lower case with hyphens, e.g. `verifier-alg-none-001`, `evaluator-15-1-row-07-001`. Ids are immutable once released. A correction gets a new id; the old case gets `status: withdrawn`.
- **Status:** `active`, `disputed` (links the specification issue) or `withdrawn` (names the replacing case).
- **`specRefs`:** every case cites at least one section (`{"section": "8.1"}`) and, where one exists, the Section 15.1 row (`{"section": "15.1", "row": "<Case and scope text>"}`). The exact format is in `docs/case-format.md`.
- **`title`:** one sentence that says what is tested, not how ("Rejects a report whose protected header has `alg` `none`").
- **Inputs:** as accepted in #3: `inputs` per command, every `ArtifactRef` (`id` + `digest`) refers to an entry of the case's `artifacts.json` (#2). Cases are self-contained: index paths never leave the case directory.

### Expectations

- **Codes:** `mustInclude` lists codes that have to appear; a missing one fails the case. `mustNotInclude` (optional) lists codes that must not appear. Any other code is allowed and reported as "additional codes" for information. This applies to requirement reason codes, evaluation error codes, verifier reasons and validator error codes alike.
- **Accept and valid outcomes:** for verifier and validator cases that expect `accepted: true` / `valid: true`, any reported rejection reason or error code fails the case.
- **Evaluator cases** compare what the specification fixes: `evaluationStatus`, `result`, per requirement `outcome`, reason codes, accepted trace entries as a set, excluded trace entries with their codes. There is no expectation for the accounting of input reports, because the `FitnessDecision` has no place for it (open question of PROJ-3). They never compare decision `id`, `decidedAt`, the evaluator identity or free-text `limitations`.
- **Validator cases** compare `code` and, where the case says so, `pointer`. Implementation `detail` / `details` codes are never compared (#3).

## Committed files

- JSON written by humans or the generator: UTF-8 without BOM, 2-space indentation, `\n` line endings, trailing newline, members in a fixed order (the order of the schema). The generator's output is stable, so diffs show only real changes.
- Files pinned by a digest are hashed exactly as they are on disk. A file that tests byte-level details (duplicate members, odd whitespace, non-canonical numbers) is committed as raw bytes and marked binary in `.gitattributes`, so Git never normalises it.
- Every file under `cases/` and `fixtures/` is CC-BY-SA-4.0 (`LICENSE-DATA`); no per-file headers inside JSON, the license applies by directory.

## Adapter protocol

- As in the briefing §4.4 and #3: `evaluate|verify|validate|sign --case <dir> --out <file>` and `info --out <file>`.
- The protocol is a versioned document: [`docs/adapter-protocol.md`](adapter-protocol.md), version 1 (version 0 = the reading of #3). A change an existing adapter or runner could misread (a new required member, a changed meaning, a new command) raises the version; purely additive optional members in adapter results do not. `info` reports `protocolVersion` from version 1 on; an adapter without it counts as version 0, with a warning.
- Results are RFC 8785 JCS JSON; `sign` writes the JWS bytes. Exit 0 means a result was written; any other exit code is a harness failure, never a test outcome.

## Runner CLI

- `off-conformance run --adapter "<command>" [<suite dir>] [--class …] [--case …] [--report-dir <dir>] [--timeout <seconds>] [--jobs <n>]` (details in [`docs/adapter-protocol.md`](adapter-protocol.md), sections 8 and 9).
- **stdout:** a short human summary per class: passed, failed, disputed, withdrawn, skipped (class not supported by the adapter), harness failures. **stderr:** progress and diagnostics.
- **`--report-dir`:** `summary.json` (machine-readable, schema in `schema/`), `junit.xml` (one test suite per class, one test case per case id), `report-<class>.txt` (human-readable).
- **Exit codes:**
  - `0`: every active case of the selected classes passed;
  - `1`: at least one active case failed or was a harness failure;
  - `2`: usage error, invalid suite, unusable `info`, incompatible protocol version, or nothing to run (no active case of the selection can run);
  - `3`: internal error of the runner or interruption.
- Disputed and withdrawn cases are listed separately and never fail a run.
- **Failure messages** name the case id, the expectation that failed, expected versus actual, and the spec section. Example:
  ```
  FAIL verifier-alg-none-001 (§8.1): reasons must include UNSUPPORTED_ALGORITHM; got [] (accepted: true)
  ```

## Other commands

- `off-conformance coverage [<suite dir>] [--report-dir <dir>] [--fail-under <p>]`: the normative-statement coverage report (PROJ-12, [`docs/coverage.md`](coverage.md)); text report to stdout, with `--report-dir` also `coverage.json` (schema in `schema/`) and `coverage.txt`.
- `generate`, `check` and `coverage` follow the same rules: results to files or stdout as documented per command, diagnostics to stderr, exit `0` success, `1` the suite has findings (`check`, `coverage` with `--fail-under`), `2` usage error, `3` internal error.

## Python code

- snake_case modules and functions, PascalCase classes, full type hints (`mypy --strict`), frozen dataclasses for data, no global mutable state.
- Public functions have docstrings that state their contract and the spec section they implement.
- Messages and documentation in English.
