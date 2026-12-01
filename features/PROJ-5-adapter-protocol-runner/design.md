# Design: PROJ-5 Adapter Protocol and Runner

**Spec:** [spec.md](spec.md)

## A) Components
```
docs/adapter-protocol.md     the protocol, version 1, for implementers (AC-1, AC-3)
schema/
+-- info.schema.json               result of "info"
+-- verify-result.schema.json      result of "verify"
+-- validate-result.schema.json    result of "validate"
+-- fitness-decision.schema.json   minimal FitnessDecision (required members and types of OFF §11)
+-- summary.schema.json            summary.json of a run
src/off_conformance/
+-- protocol.py      protocol version, reading a result file (size limit, no symbolic links,
|                    strict JSON, JCS form), schema check, unknown members, the info document
+-- adapter.py       starting the adapter: POSIX splitting, own process group, timeout that kills
|                    the whole group, stdout/stderr to files, truncation to 64 KiB
+-- compare.py       comparison per class (evaluator, verifier, validator, issuer incl. the
|                    fixed §8.1 checks on the JWS); returns failure messages, additional codes
|                    and notes
+-- selection.py     which cases run: status, class support, --class/--case, definition support
+-- reports.py       summary.json, junit.xml, report-<class>.txt, the stdout lines, diagnostics
+-- runner.py        the run: check, generate into a temporary directory, info, selection,
|                    parallel calls, result per case, exit code
+-- cli.py           new subcommand "run"
tests/
+-- fake_adapter.py  configurable fake adapter (answers correctly from case.json, or misbehaves
|                    in a chosen way per case: exit code, timeout, symlink, NaN, non-JCS, …)
+-- junit.xsd        small JUnit XML schema for the report check (AC-38)
+-- test_runner_*.py tests of every runner path with the fake adapter
```

How one run works:
1. Parse the options; `--adapter` is split with POSIX shell rules (no shell is ever started).
2. `check` on the suite (it already regenerates every case in a temporary directory). Any finding → exit `2`, the findings on stderr, the adapter is never started.
3. `generate --out` into a fresh temporary directory: the cases the runner works on. The working tree is not touched.
4. `info` once. The adapter cannot be started, fails, times out, writes invalid JSON or a result that breaks the `info` schema, or declares a higher `protocolVersion` than 1 → exit `2` with the reason. No `protocolVersion` → version 0 and the warning "adapter does not declare protocolVersion; treated as 0".
5. Selection: `--class` / `--case` (unknown values → exit `2`), then per case: `withdrawn` → listed, not run; class not in `info.classes` → skipped "class not supported"; missing definition support → skipped "definition support: …". If no `active` case remains to run → exit `2` "nothing to run".
6. Every remaining case runs (up to `--jobs` at a time): fresh copy of the case directory, separate output directory as working directory, `<adapter> <command> --case <copy> --out <dir>/result.json|result.jws`, the environment unchanged, the timeout per process.
7. The result is read (never through a symbolic link, at most 16 MiB, strict JSON), checked against its schema (harness failure if not) and compared. Protocol warnings (non-JCS result, output on stdout) and undefined members are recorded per case.
8. Results are sorted by case id; the reports are built in memory and written at the very end. stdout gets one line per class and a total line; progress goes to stderr.

## B) Data Model
Nothing is stored except the report files.

**Case result:** id, class, case status, outcome (`passed`, `failed`, `harness-failure`, `skipped`, `withdrawn`), failure messages, additional codes, notes (additional requirement results and exclusions), protocol warnings, undefined members (JSON Pointers), skip reason, `issue` (disputed), `replacedBy` (withdrawn), duration (only for JUnit), and for failures the diagnostics (stdout, stderr, result bytes).

**Counts** per class and in total: passed, failed, harness failures, skipped, withdrawn, disputed passed, disputed failed. Active cases count in the first three; a disputed case counts only as disputed passed or failed (a harness failure of a disputed case is "disputed failed").

**Reports in `--report-dir`:**
- `summary.json`: `suite` (`version` from `VERSION` in the suite directory, else `"dev"`; `specVersion`), `runner` (`version`, `protocolVersion`), `adapter` (`info` as returned, effective `protocolVersion`, `warnings`, `unknownMembers`; never the command line), `totals`, `classes`, `cases` sorted by id. Same output format as the other JSON files of the suite (2-space indentation, fixed member order, final newline).
- `junit.xml`: one `testsuite` per selected class; `<failure>` (failed), `<error>` (harness failure), `<skipped>` (skipped, withdrawn, and disputed with "disputed: passed/failed, see <issue>"). Only here: `time`.
- `report-<class>.txt` per selected class: header (adapter name, version, protocol version, warnings), `PASS <id>` / `FAIL <id> (§x.y): <message>` lines, then the sections Disputed, Skipped, Withdrawn.
- `cases/<id>/` for each failed case or harness failure: `stdout.txt`, `stderr.txt` (each at most 64 KiB) and the result file as written.
- Old `summary.json`, `junit.xml`, `report-core-*.txt` and `cases/` are replaced; other files stay (EC-5). Without `--report-dir` nothing is written (EC-6).

**Failure messages:** `FAIL <id> (§<first specRefs section>): <expectation>; got <actual>`. Harness failures use the same form, e.g. `harness failure: the adapter must exit 0; got exit code 3`.

## C) Tech Decisions
- **No shell, own process group:** the adapter starts via `shlex.split` and `subprocess` without `shell=True` (AC-7). It runs in a new session, so a timeout kills the whole group with `SIGKILL`, children included (AC-9). After a normal exit any leftover children of the group are killed as well. POSIX only (as the CI). A child that deliberately starts a session of its own leaves the group and is not reached; this cannot be prevented portably.
- **stdout/stderr to temporary files, not pipes:** a child that inherits a pipe cannot block the runner; the files are read up to 64 KiB.
- **Result file read with `O_NOFOLLOW`** after an `lstat` check: a symbolic link from the adapter is a harness failure and is never followed (EC-3). At most 16 MiB + 1 byte are read (EC-2).
- **Strict JSON** with the existing reader (duplicates, `NaN`, BOM, invalid UTF-8 rejected); the JCS check compares the bytes with RFC 8785 of the parsed value.
- **Schemas decide "missing or mistyped protocol member".** They allow unknown members; the runner lists undefined members separately from a fixed list of the members the protocol and OFF §11 define. The decision schema checks only types and presence; values (`type`, `specVersion`, `request`, `evaluationStatus`, …) are compared, so a wrong value fails the case with a message instead of being a harness failure (AC-25).
- **Issuer checks with our own code** (no JOSE library, docs/stack.md): three segments, strict unpadded base64url (alphabet, no padding, canonical trailing bits), header as JSON object equal to `expected.protectedHeader`, payload equal after JCS to the expected credential, no `vc` member, 64-byte `R‖S` that verifies (`cryptography`) with the public key of `inputs.privateKey` from the generated suite (not from the adapter's copy).
- **Determinism:** results are sorted by id; reports contain no time, temporary paths or command line; `--jobs` only changes the order of execution (AC-10, AC-11).
- **Parallelism with threads** (`ThreadPoolExecutor`): the work is waiting for subprocesses. All state lives in a run object, no global state.
- **Ctrl-C** (EC-4): every running process group is killed, nothing is written to `--report-dir`, exit `3`.
- **Excluded trace entries** of a case without `assertion` match any actual exclusion of that report (as validator entries without `pointer`); with `assertion` only the same assertion. Their reason code set must hold for one matching entry.
- **Explicit `protocolVersion: 0`** is accepted as version 0 without the "does not declare" warning. A `specVersion` in `info` other than `0.3-draft` is a warning, not an error.
- **JUnit check in the tests:** a small committed XSD (`tests/junit.xsd`, the common Jenkins/Ant subset) and the dev dependency `xmlschema`; no new runtime dependency.
- **docs/design-system.md** is aligned with the spec: the narrower versioning rule (additive optional result members do not raise the version), `--jobs` and `<suite dir>`, and the extended meanings of exit `2`.

## D) Dependencies
- Runtime: none new (`jsonschema`, `rfc8785`, `cryptography` as before).
- Dev: `xmlschema`: validates `junit.xml` against `tests/junit.xsd` in the tests.

## E) Backend needed?
No. A local CLI; the adapter is a subprocess.

## F) Operations
None: no service, no state, no secrets. CI already runs every check in `.factory/setup.json`; the runner's tests run there with the fake adapter, never with `off-core`.

## Decision Log
| Decision | Alternative | Trade-off |
|---|---|---|
| Fake adapter as a Python script in `tests/`, configured by a JSON file per test | One fake per scenario | One file covers every path; a test states only what differs from "answer correctly". |
| Output to temporary files | Pipes with `communicate` | A grandchild holding a pipe would turn a finished call into a timeout. |
| Reports built in memory, written at the end | Streaming per case | No half-written report after an interruption; the size is small. |
| Disputed harness failure counts as "disputed failed" | A separate counter | The spec names only passed/failed for disputed cases; the case outcome still says `harness-failure`. |
| Unknown members listed as JSON Pointers | Names only | Also works for members inside requirement results and trace entries. |
