# QA Report: PROJ-5 Adapter Protocol and Runner (#19)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-01 · **Commit:** `a65ece7` (plus this report)

## Result
**Production-ready:** Yes
- Acceptance criteria: 41 of 41 passed
- Edge cases: 10 of 10 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

All runner tests use the fake adapter `tests/fake_adapter.py`: without configuration it answers every case correctly (derived from the case's `expected`); a JSON configuration per test makes it misbehave in one chosen way per case (exit code, sleep with a grandchild process, no output, symbolic link, 16 MiB result, raw bytes, changed or removed members, non-JCS output, stdout/stderr, writing into the case directory, recording its arguments). No `off-core` is involved.

## Acceptance Criteria
**Protocol document and schemas**
- ✅ AC-1: `docs/adapter-protocol.md` is marked "Protocol version 1" and has every command with inputs and result format, exit codes, timeout, no-network rule, definition support, JCS, the versioning rule and a History table with version 0 (#3) and version 1 (`protocolVersion` in `info`) (`test_document_is_version_1_and_covers_every_topic`).
- ✅ AC-2: `schema/info.schema.json`, `verify-result.schema.json`, `validate-result.schema.json`, `fitness-decision.schema.json` (required members and types of OFF §11) and `summary.schema.json` pass the 2020-12 metaschema and use only `#/` references.
- ✅ AC-3: the five result examples of the document are extracted by a test, validate against their schemas and are in JCS form.

**Running**
- ✅ AC-4: with the fake adapter answering correctly, all four example cases pass, `summary.json`, `junit.xml` and `report-<class>.txt` exist, exit `0`.
- ✅ AC-5: with JWS and private keys deleted (fresh checkout), the run passes; a hash snapshot of the suite is identical before and after.
- ✅ AC-6: a hand-edited `case.json` gives the `generated-differs` finding on stderr, exit `2`, and the adapter log stays empty.
- ✅ AC-7: `'two words' "double quoted" '|' '$HOME' '*' it\'s` arrive as six literal arguments before `info`.
- ✅ AC-8: an adapter that writes into its case directory: the next case's copy does not contain the file; the working tree is unchanged.
- ✅ AC-9: an adapter sleeping 30 s with a grandchild, `--timeout 1.5`: harness failure "must finish within 1.5 s; got a timeout (the process tree was killed)", the grandchild is gone, the remaining cases pass.
- ✅ AC-10: a varied suite (passed, failed, harness failure, warnings, disputed) with `--jobs 1` and `--jobs 4`: `summary.json`, all text reports and the diagnostics are byte-identical; also checked by hand on the 26-case generator example suite with `--jobs 8` vs `--jobs 1`.
- ✅ AC-11: two runs give byte-identical `summary.json` and text reports; neither contains a timestamp, duration, temporary path, suite path or the adapter command.

**`info` and protocol versions**
- ✅ AC-12: `protocolVersion: 1` → no warning in any report.
- ✅ AC-13: without `protocolVersion` → version 0, the cases run, "adapter does not declare protocolVersion; treated as 0" in `summary.json`, every text report and as a `junit.xml` property.
- ✅ AC-14: `protocolVersion: 2` → exit `2` before any case ("adapter declares protocolVersion 2; this runner supports protocol versions 0 to 1").
- ✅ AC-15: `info` exiting 1, timing out, invalid JSON, `NaN`, no output, missing member, mistyped member, `protocolVersion` `"1"`, `1.5`, `1.0` or `-1`, unknown `genericSupport` → exit `2` with the reason (and the adapter's stderr).
- ✅ AC-16: an unknown `info` member (also nested in `supportedDefinitions`) is listed under `adapter.unknownMembers`; an unknown class is ignored with a warning.

**Selection**
- ✅ AC-17: `classes: ["core-verifier"]` → only `verify` is called; the other three cases are skipped with "class not supported".
- ✅ AC-18: `--class` (repeatable) and `--case` narrow the selection; an unknown class or case id exits `2` without calling the adapter.
- ✅ AC-19: a disputed case the adapter fails (and one with a harness failure) appears in the Disputed section with its issue, as `<skipped message="disputed: failed, see …">` in JUnit, counts as "disputed failed", and the exit code stays `0`. A passing disputed case gives "disputed: passed".
- ✅ AC-20: withdrawn cases are never passed to the adapter and are listed as `WITHDRAWN <id>: replaced by <id>` (or "no replacement") and `<skipped>`.
- ✅ AC-21: the evaluator example with `requiresDomainSupport` is skipped ("definition support: missing <id> (sha-256:…)") unless `info.supportedDefinitions` lists it; then it runs and passes.
- ✅ AC-22: without `requiresDomainSupport`, the case runs with `genericSupport: "case-declared"`, is skipped with `"none"`, and runs again with `"none"` plus the definition listed.
- ✅ AC-23: an adapter supporting none of the selected classes, a selection of only disputed cases and an empty suite exit `2` with "nothing to run".

**Comparison** (`tests/test_runner_compare.py`, each rule with a passing and a failing example)
- ✅ AC-24: status and result exact; outcome exact; reason and error code sets (missing → fail, forbidden → fail, others additional); `acceptedTrace` as exact set (missing and extra entries fail, order free); `excludedTrace` must-appear with codes, further exclusions as notes; decision `id`, `decidedAt`, `evaluator`, `limitations` and error messages changed without effect.
- ✅ AC-25: wrong `type`, `specVersion`, request `id` or request digest each fail naming the member.
- ✅ AC-26: an error case compares only listed requirement results; missing listed ones fail, extra ones are notes.
- ✅ AC-27: expected accepted: `accepted: false` or any reason fails; expected rejected: a missing `mustInclude` code fails, a further code is listed as additional, `mustNotInclude` fails.
- ✅ AC-28: an entry with `pointer` matches only the same code and pointer; without pointer any pointer; `detail` ignored; `valid: true` with errors fails.
- ✅ AC-29: header compared as an object (member order free, other `typ` fails, duplicate member fails), payload after JCS (pretty-printed payload passes, changed member fails naming it), `vc` wrapper, three segments, strict base64url (padding, `+`, newline), DER and 70-byte signatures, another key, zero signature: each fails with a message naming the check.
- ✅ AC-30: every message is `FAIL <id> (§<first specRefs section>): <expectation>; got <actual>`, e.g. `FAIL verifier-expired-report-002 (§8.1): reasons must include EXPIRED; got [INVALID_SIGNATURE, NOT_YET_VALID] (accepted: false)`.

**Harness failures and warnings**
- ✅ AC-31: exit code ≠ 0, termination by a signal, no output file, duplicate member, `NaN`, byte order mark, lone surrogate (no JCS form), missing `accepted`/`reasons`/`code`, mistyped `accepted`, an array instead of an object → harness failure naming the reason, exit `1`.
- ✅ AC-32: a decision without `limitations`, with a numeric `result`, an incomplete requirement result, a request without digest or an error without message → harness failure naming `fitness-decision.schema.json` and the member.
- ✅ AC-33: `sign` writing `not a jws` → `failed` ("the JWS must have three segments"), the bytes are kept as `result.jws`.
- ✅ AC-34: an indented JSON result and output on stdout → passed, with protocol warnings in `summary.json` and the text report.
- ✅ AC-35: undefined members in a `validate` result (top level and inside `errors`) and in a decision (top level and inside `evaluator`) are listed as JSON Pointers; the case passes.

**Reports**
- ✅ AC-36: `summary.json` validates against its schema; members `suite`, `runner`, `adapter` (`info`, `protocolVersion`, `warnings`, `unknownMembers`, no command line), `totals`, `classes`, `cases` sorted by id with outcome, messages, additional codes, notes, warnings, undefined members, skip reason, issue, `replacedBy`.
- ✅ AC-37: without `VERSION` → `"dev"`; with `0.3-draft.1` → that value (also in the text report); an empty file → `"dev"`.
- ✅ AC-38: `junit.xml` validates against `tests/junit.xsd` (xmlschema); one `testsuite` per class, one `testcase` per case with `name`/`classname`/`time`; `<failure>`, `<error>`, `<skipped>` for skipped, withdrawn and disputed; control characters from an adapter are escaped.
- ✅ AC-39: `cases/<id>/` holds `result.json`, `stdout.txt`, `stderr.txt` (70 KiB of stderr truncated to exactly 64 KiB) for failed cases and harness failures; nothing for passed cases.
- ✅ AC-40: stdout is exactly one line per selected class and a total line; `[n/N] <id>: <outcome>` progress is on stderr.
- ✅ AC-41: ruff format, ruff check, mypy strict, pytest (658 tests, coverage 98.95 %; the new runner modules 99–100 %), actionlint and `off-conformance check` are green; every runner path runs with the fake adapter.

## Edge Cases
- ✅ EC-1: a missing and a non-executable adapter → exit `2` "adapter cannot be started"; an adapter that disappears after `info` → harness failure for the cases.
- ✅ EC-2: a 16 MiB + 2 byte result → harness failure "result too large"; at most 16 MiB + 1 byte is read and nothing is copied to the diagnostics.
- ✅ EC-3: `--out` as a symbolic link → harness failure "got a symbolic link"; `lstat` plus `O_NOFOLLOW` (the race case is tested with a simulated `ELOOP`); a directory instead of a file is also a harness failure.
- ✅ EC-4: SIGINT to a real `off-conformance run` process while adapters sleep → exit `3`, "interrupted", the adapter's grandchild is gone, no report directory; no new process starts after the interruption.
- ✅ EC-5: a second run replaces `summary.json`, `junit.xml`, `report-*.txt` and old diagnostics directories; `notes.txt` and a foreign directory under `cases/` stay. `--report-dir` equal to the suite or inside its `cases/`, `fixtures/` or `schema/` is a usage error, so the suite's own `cases/` can never be touched.
- ✅ EC-6: without `--report-dir` the working directory stays empty; only the stdout lines.
- ✅ EC-7: two withdrawn cases with the same `replacedBy` and disputed cases sharing an issue are reported as they are; the runner has no network code.
- ✅ EC-8: the right definition `id` with another digest does not count as supported.
- ✅ EC-9: an additional requirement result (also a duplicate) is listed as a note; the expected ones must still match.
- ✅ EC-10: a passing adapter that writes to stderr → passed, no warning, no diagnostics.

## Bugs
None open. Found and fixed during the build: the progress stream was bound at import time (tests could not capture it); the fake adapter shared list objects with the expectation (test tooling only).

## Security
- The adapter is started without a shell (`shlex.split`, `subprocess` with an argument list); nothing in `--adapter` is interpreted.
- Result files are never followed through symbolic links and never read beyond 16 MiB; FIFOs and directories are rejected before opening.
- stdout/stderr go to files (not pipes) and only 64 KiB of each are read, so a chatty or hanging child cannot block or exhaust the runner.
- Report files are written atomically with `os.replace` (a planted symbolic link at a report path is replaced, not followed). Old diagnostics are removed only if a directory contains nothing but the runner's own file names.
- Adapter-provided text is escaped (control characters, lone surrogates) before it goes into text reports and XML.
- Limitation (documented in the design): an adapter that deliberately starts a new session for a child escapes the process-group kill; this cannot be prevented portably.
- No secrets, no network access, no keys or JWS committed (the issuer tests sign at test time with the name-derived key).

## Automated Tests
- Unit: `test_runner_compare.py` (43), `test_runner_units.py` (13), `test_runner_protocol_doc.py` (14).
- Integration with the fake adapter: `test_runner_run.py` (22), `test_runner_selection.py` (28), `test_runner_harness.py` (24), `test_runner_reports.py` (10).

## Screenshots
None: CLI without UI.
