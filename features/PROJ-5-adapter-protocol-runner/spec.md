# PROJ-5: Adapter Protocol and Runner

**Status:** Planned
**Created:** 2026-11-30

## Dependencies
- PROJ-3 (Case format and suite check): the runner reads cases in that format and compares results with `expected` as PROJ-3 defines it. This spec amends PROJ-3 with `requiresDomainSupport` (see Product Decisions).
- PROJ-4 (Fixture generator): the runner works on a freshly generated copy of the suite.
- Accepted proposal [#3](https://github.com/open-fitness-framework/off-conformance/issues/3): adapter commands, inputs and result formats (protocol version 0).

## User Stories
- As a **third-party implementer** I want a standalone, versioned protocol document, so that I can build an adapter for my implementation without reading the suite's code.
- As an **implementer** I want to run the whole suite against my adapter with one command and get a clear pass/fail per case, so that I can claim conformance for the classes I support.
- As an **implementer's CI** I want JUnit XML and a machine-readable summary, so that results show up in my CI system and can be archived.
- As a **specification editor** I want failures to name the case, the expectation and the spec section, and disputed cases to be reported apart, so that I can tell implementation bugs from specification ambiguities.
- As the **off-core maintainers** I want the current adapter (without `protocolVersion`) to keep working, so that adopting protocol version 1 is not a precondition for running the suite.

## Out of Scope
- Real cases (PROJ-6 onwards); the runner is tested with example cases and a fake adapter under `tests/`.
- Running `off-core`'s adapter in this repository's CI: the suite's CI must not depend on an implementation under test.
- Changes in `off-core` (adding `protocolVersion`): an issue on `off-core` once the protocol document is merged.
- The release archive and the `VERSION` file in it (PROJ-13).
- Enforcing the no-network rule (not possible portably; the protocol states it).
- A limit on the total duration of a run.
- Full validation of OFF objects returned by an adapter (that is what the validator class tests); the runner checks only what it compares.

## Protocol (`docs/adapter-protocol.md`, version 1)
- Content: the reading of #3 (commands `evaluate|verify|validate|sign --case <dir> --out <file>` and `info --out <file>`, inputs per command, result formats, exit codes `0` result written / any other value harness failure), definition support (`supportedDefinitions`, `genericSupport`), the no-network rule, timeouts, JCS results.
- Change from version 0: `info` contains `"protocolVersion": 1`.
- Versioning rule: a change an existing adapter or runner could misread (new required member, changed meaning, new command) raises the integer version; purely additive optional members in adapter results do not. Every version is listed with its changes in a "History" section.
- Unknown members in `verify`, `validate` and `info` results are allowed; the runner ignores them and lists them for information.

## Runner (`off-conformance run`)
- `off-conformance run --adapter "<command>" [<suite dir>] [--class …] [--case …] [--report-dir <dir>] [--timeout <s>] [--jobs <n>]`.
- `--adapter` is split into arguments by POSIX shell rules and not run through a shell.
- The runner generates a fresh copy of the suite in a temporary directory (PROJ-4) and applies the `check` rules; an invalid suite stops the run with exit `2` before the adapter is called.
- It calls `info` once, then the adapter once per selected case, each call with its own copy of the case directory, `--out` in a separate temporary directory, that directory as working directory, and the environment passed through unchanged.
- Timeout: per adapter process, from start to exit (default 60 s); on timeout the process tree is killed. The runner's own work and the total run are not limited.

### Case selection
- Classes: only the classes in `info.classes` run; other cases are skipped ("class not supported"). Unknown class names in `info` are ignored with a warning. `--class` and `--case` narrow the selection.
- Status: `active` runs and counts; `disputed` runs and is reported apart, never failing the run; `withdrawn` does not run and is listed with `replacedBy`.
- Definition support (evaluator): a case runs only if every definition in `requiresDomainSupport` is in `info.supportedDefinitions` (same `id` and digest) and every other definition in `inputs.supportedDefinitions` is either listed there too or the adapter reports `genericSupport: "case-declared"`. Otherwise it is skipped ("definition support"), naming the missing definitions.

### Comparison
- As defined in PROJ-3 (code sets, exact `acceptedTrace` set, must-appear `excludedTrace`, validator entries with optional pointer, issuer header and payload, fixed §8.1 issuer checks).
- Additional fixed checks for every evaluator result: `type` is `FitnessDecision`, `specVersion` is `0.3-draft`, and `request` equals the case's `inputs.request` (`id` and digest), because OFF §11 fixes them.

### Harness failures and warnings
- Harness failure (counts as a failure): exit code not 0, timeout, missing output file, a JSON result that is not strict JSON, a missing or mistyped protocol member, a decision that fails the minimal `FitnessDecision` schema.
- Failed issuer case, not a harness failure: a malformed JWS from `sign`.
- Protocol warning (no failure): a valid JSON result that is not in JCS form; output on the adapter's stdout.
- `info` missing, invalid or with a higher `protocolVersion` than the runner supports → the run stops with exit `2`. `info` without `protocolVersion` → treated as version 0, with a warning in every report.

### Reports
- `summary.json` (schema in `schema/`): `suite` (`version` from a `VERSION` file, `"dev"` without one; `specVersion`), `runner` (version, protocol version), `adapter` (`info` as returned, effective `protocolVersion`, warnings; no command line), `totals` and per class (passed, failed, harness failures, skipped, withdrawn, disputed passed / failed), `cases` sorted by id with `id`, `class`, case `status`, `outcome` (`passed`, `failed`, `harness-failure`, `skipped`, `withdrawn`), failure messages, additional codes, protocol warnings, skip reason.
- `junit.xml`: one `testsuite` per class, one `testcase` per case (`name` = id, `classname` = class); failed → `<failure>`, harness failure → `<error>`, skipped and withdrawn → `<skipped>`, disputed → `<skipped>` with "disputed: passed/failed, see <issue>". Durations only here (`time`).
- `report-<class>.txt`: header (adapter name, version, protocol version), `PASS <id>` / `FAIL <id> (§x.y): <message>` lines, sections Disputed, Skipped, Withdrawn.
- Diagnostics for every failed case or harness failure: the adapter's stdout and stderr (truncated to 64 KiB each) and the result file, under `<report-dir>/cases/<id>/`.
- stdout: one summary line per class and a total line; progress on stderr.
- Exit codes: `0` every selected active case passed; `1` at least one active case failed or had a harness failure; `2` usage error, invalid suite, unusable `info`, incompatible protocol, or nothing to run; `3` internal error.

## Acceptance Criteria

**Protocol document and schemas**
- [ ] AC-1: Given `docs/adapter-protocol.md`, then it is marked version 1, contains every command with its inputs and result format, the exit codes, the timeout rule, the no-network rule, definition support, the JCS rule, the versioning rule, and a "History" section listing version 0 (#3) and version 1 (`protocolVersion` in `info`).
- [ ] AC-2: Given `schema/`, then it contains JSON Schemas (2020-12) for the `verify`, `validate` and `info` results, a minimal `FitnessDecision` schema (required members and types of OFF §11) and the `summary.json` schema, all valid against the metaschema and without remote `$ref`.
- [ ] AC-3: Given the examples of results in `docs/adapter-protocol.md`, then each validates against its schema (as a test).

**Running**
- [ ] AC-4: Given the fake adapter configured to answer every case correctly, when `off-conformance run --adapter "<fake>" --report-dir <dir>` runs on the example cases, then every case passes, the three report files exist, and the exit code is `0`.
- [ ] AC-5: Given a fresh checkout without generated files, when `run` runs, then it generates the suite in a temporary directory and runs against it; the working tree is unchanged afterwards.
- [ ] AC-6: Given a suite with a `check` finding, when `run` runs, then it exits `2` before calling the adapter and names the finding.
- [ ] AC-7: Given `--adapter` with quoted arguments containing spaces, when `run` runs, then the adapter receives them as single arguments, and shell syntax (`|`, `$VAR`, `*`) is passed literally, not interpreted.
- [ ] AC-8: Given an adapter that writes into its case directory, when the next case runs, then that case's directory is unaffected (each call gets its own copy).
- [ ] AC-9: Given an adapter call that exceeds `--timeout`, when `run` runs, then the adapter process and its child processes are terminated, the case is a harness failure naming the timeout, and the run continues with the next case.
- [ ] AC-10: Given `--jobs 4` and `--jobs 1` on the same suite and adapter, then `summary.json` and the text reports are byte-identical.
- [ ] AC-11: Given the same adapter and suite, when `run` runs twice, then `summary.json` and the text reports are byte-identical; they contain no timestamps or durations.

**`info` and protocol versions**
- [ ] AC-12: Given an adapter whose `info` has `protocolVersion: 1`, when `run` runs, then no protocol-version warning appears.
- [ ] AC-13: Given an adapter whose `info` has no `protocolVersion` (like `off-core` today), when `run` runs, then it is treated as version 0, the cases run normally, and every report shows the warning "adapter does not declare protocolVersion; treated as 0".
- [ ] AC-14: Given an adapter whose `info` has `protocolVersion: 2`, when `run` runs, then it exits `2` before running any case, naming both versions.
- [ ] AC-15: Given an adapter whose `info` call fails, times out, or writes invalid JSON, when `run` runs, then it exits `2` with the reason.
- [ ] AC-16: Given an `info` with an unknown member or an unknown class name, when `run` runs, then the member is ignored and listed for information, and the unknown class is ignored with a warning.

**Selection**
- [ ] AC-17: Given an adapter that declares only `core-verifier`, when `run` runs, then only verifier cases run and all others are skipped with "class not supported".
- [ ] AC-18: Given `--class` or `--case`, when `run` runs, then only the selected cases run; an unknown class or case id exits `2`.
- [ ] AC-19: Given a `disputed` case that the adapter fails, when `run` runs, then it is reported in the Disputed section and as `<skipped>` in JUnit with the issue link, and it does not change the exit code.
- [ ] AC-20: Given a `withdrawn` case, when `run` runs, then the adapter is not called for it, and it is listed with its `replacedBy`.
- [ ] AC-21: Given an evaluator case with `requiresDomainSupport` naming a definition that `info.supportedDefinitions` lacks, when `run` runs, then the case is skipped with "definition support" and the missing definition; with the definition listed, it runs.
- [ ] AC-22: Given an evaluator case declaring a definition not in `info.supportedDefinitions` and not in `requiresDomainSupport`, when the adapter reports `genericSupport: "case-declared"` the case runs; when it reports `"none"` the case is skipped with "definition support".
- [ ] AC-23: Given a selection in which no active case can run (e.g. the adapter supports none of the selected classes), when `run` runs, then it exits `2` with "nothing to run".

**Comparison**
- [ ] AC-24: Given an evaluator result, when it is compared, then `evaluationStatus` and `result` are compared exactly, requirement results by `id` and `outcome`, code sets by `mustInclude` / `mustNotInclude`, `acceptedTrace` as an exact set of `{report, assertion, predicate}`, `excludedTrace` entries of the case as must-appear; decision `id`, `decidedAt`, `evaluator`, `limitations` and error messages are not compared (each rule shown by a passing and a failing example).
- [ ] AC-25: Given an evaluator result whose `type`, `specVersion` or `request` (`id` and digest) differs from `FitnessDecision`, `0.3-draft` and the case's `inputs.request`, when it is compared, then the case fails naming the member.
- [ ] AC-26: Given an evaluator case with `evaluationStatus: error` listing only some requirement results, when the adapter returns partial or no requirement results, then only the listed ones are compared.
- [ ] AC-27: Given a verifier case expecting `accepted: true`, when the adapter returns `accepted: false` or reasons, then the case fails; given `accepted: false` with `mustInclude`, a missing code fails, a further code is listed as additional.
- [ ] AC-28: Given a validator case, when compared, then an entry with `pointer` matches only an error with the same code and pointer, an entry without `pointer` matches any error with that code, and `detail` codes are ignored; `valid: true` with any error fails.
- [ ] AC-29: Given an issuer case, when compared, then the protected header must equal `expected.protectedHeader` as a JSON object, the payload must equal the expected credential after JCS, and the fixed §8.1 checks (three segments, strict unpadded base64url, 64-byte `R‖S`, verifies with the public key of `inputs.privateKey`, no `vc` wrapper) each fail the case with a message naming the check.
- [ ] AC-30: Given any failure, then its message has the form `FAIL <id> (§x.y): <expectation>; got <actual>` from `docs/design-system.md`.

**Harness failures and warnings**
- [ ] AC-31: Given an adapter call that exits with a code other than 0, writes no output file, writes non-strict JSON (duplicate member, `NaN`), or omits or mistypes a protocol member, when `run` runs, then the case is a harness failure naming the reason, it counts as a failure, and the exit code is `1`.
- [ ] AC-32: Given an evaluator result that fails the minimal `FitnessDecision` schema, when `run` runs, then the case is a harness failure.
- [ ] AC-33: Given an issuer adapter that writes a malformed JWS, when `run` runs, then the case is `failed` (not a harness failure).
- [ ] AC-34: Given a valid JSON result that is not in JCS form, or adapter output on stdout, when `run` runs, then the case is compared normally and a protocol warning is listed for it.
- [ ] AC-35: Given a result with members the protocol does not define, when `run` runs, then they are ignored and listed for information.

**Reports**
- [ ] AC-36: Given a run, then `summary.json` validates against its schema and contains `suite`, `runner`, `adapter` (without the command line), `totals`, per-class counts and every selected case sorted by id with its `outcome`.
- [ ] AC-37: Given a run without a `VERSION` file in the suite, then `suite.version` is `"dev"`; with a `VERSION` file, its content.
- [ ] AC-38: Given a run, then `junit.xml` has one `testsuite` per class and one `testcase` per case, with `<failure>`, `<error>` and `<skipped>` as specified, and is accepted by a JUnit XML schema check in the tests.
- [ ] AC-39: Given a failed case or harness failure, then `<report-dir>/cases/<id>/` contains the result file and the adapter's stdout and stderr, each truncated to 64 KiB.
- [ ] AC-40: Given a run, then stdout shows one line per class and a total line, and nothing else; progress and diagnostics go to stderr.
- [ ] AC-41: Given `.factory/setup.json`, then every check is green, and the test suite covers every runner path with the fake adapter.

## Edge Cases
- EC-1: The adapter command does not exist or is not executable → exit `2` before any case runs ("adapter cannot be started").
- EC-2: An adapter writes a result over 16 MiB → harness failure ("result too large"); the runner does not read beyond the limit.
- EC-3: `--out` is a symbolic link created by the adapter pointing elsewhere → harness failure; the runner never follows it.
- EC-4: The run is interrupted (Ctrl-C) → running adapter processes are terminated, no partial report is presented as complete, exit `3`.
- EC-5: `--report-dir` already contains reports → they are replaced; other files in it are left alone.
- EC-6: Without `--report-dir` → only the stdout summary; no files are written.
- EC-7: Two cases referencing the same `replacedBy` or a disputed case's issue is closed → reported as they are; the runner does not query GitHub.
- EC-8: An adapter's `info.supportedDefinitions` lists a definition with the right `id` but another digest → it does not count as supported (exact pin).
- EC-9: An evaluator result with `requirementResults` containing a requirement the profile does not define → listed as additional; for `completed` cases every expected requirement must still match.
- EC-10: The adapter exits 0 but also writes to stderr → normal; stderr is kept only for failed cases.

## Technical Requirements (optional)
- No network access by the runner.
- Strict JSON reading of adapter results as in `docs/stack.md`.
- Output and exit codes follow `docs/design-system.md`.

## Open Questions
- [ ] _none_

## Product Decisions
- Protocol version 1 = #3 plus `protocolVersion` in `info`; adapters without it count as version 0 and keep working, with a warning (2026-11-30).
- Unknown members in protocol results are ignored and listed; the `FitnessDecision` is checked against a minimal schema only (2026-11-30).
- Cases run only for the classes the adapter declares; disputed cases run but never fail a run; withdrawn cases do not run (2026-11-30).
- New optional case member `requiresDomainSupport` (evaluator), added to the PROJ-3 spec in the same change, because OFF §7.1 gives no way to tell from a definition whether it needs a domain plug-in (2026-11-30).
- The runner always uses a freshly generated suite copy and gives every adapter call its own copy of the case directory (2026-11-30).
- `--adapter` is split by POSIX shell rules and never run through a shell (2026-11-30).
- Timeout per adapter process (default 60 s), no total limit (2026-11-30).
- Non-JCS but valid JSON results and output on stdout are protocol warnings, not failures; a malformed JWS from `sign` fails the issuer case (2026-11-30).
- Fixed checks on every decision: `type`, `specVersion`, `request` equal to the case's request, because OFF §11 fixes them (2026-11-30).
- Reports without timestamps or durations except JUnit `time`; disputed cases as `<skipped>` in JUnit; no adapter command line in `summary.json` (2026-11-30).
- A run in which no active case can run exits `2`, so "passed" never means "nothing was tested" (2026-11-30).
- `off-core`'s adapter is not run in this repository's CI (2026-11-30).
