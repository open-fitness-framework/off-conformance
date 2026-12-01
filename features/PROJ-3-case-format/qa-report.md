# QA Report: PROJ-3 Case Format and Suite Check (#15)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-01 · **Commit:** `09cc54f` (implementation and tests; this report is the next commit)

## Result
**Production-ready:** Yes
- Acceptance criteria: 39 of 39 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: both schemas declare `https://json-schema.org/draft/2020-12/schema`, pass `Draft202012Validator.check_schema`, and every `$ref` is local (`#/...`). Test `test_schema_is_valid_2020_12_without_remote_refs`. `check` validates with an empty reference registry, so it never retrieves anything.
- ✅ AC-2: `docs/case-format.md` covers layout, reading rules, limits, every metadata member, `inputs` per class, ArtifactRef, the index, `expected` per class with the comparison rules, code sets and the code list, status, and the `check` command. One example `case.json` per class (section 8). A test asserts that each example is byte-identical to `tests/examples/valid/.../case.json` and that the example suite passes `check`; another asserts that every rule is in the rule table.
- ✅ AC-3: the document names both schemas, the directory layout, the comparison rules per class, the limits and the license (CC BY-SA 4.0 via `LICENSE-DATA`, Apache-2.0 for schemas and tooling). Checked by reading and by `test_doc_names_what_a_third_party_needs`.
- ✅ AC-4: example suite → exit 0, one line per class (`core-evaluator: 1 case` …) and `4 cases checked, no findings`.
- ✅ AC-5: no `cases/` and an empty `cases/` → exit 0, `0 cases checked, no findings`. The repository itself has no `cases/` yet and reports the same.
- ✅ AC-6: `check` without an argument in the suite directory checks it (test changes the working directory).
- ✅ AC-7: four broken cases plus an unknown class directory → all 9 findings, one line each in the form `<case id>: <file>#<pointer>: <rule>: <message>`, sorted; exit 1. Array indices sort numerically (`/10` after `/9`).
- ✅ AC-8: two runs give byte-identical stdout and stderr; also checked from the shell with `PYTHONHASHSEED=1` and `2` (`cmp` equal).
- ✅ AC-9: `--case` twice limits output to those cases; duplicate ids and `replacedBy` targets in other cases are still found; an unknown id → exit 2, `no such case: …` on stderr, nothing on stdout.
- ✅ AC-10: missing suite directory → exit 2, usage and error on stderr, empty stdout; unknown option → exit 2 with usage (argparse).
- ✅ AC-11: `.factory/setup.json` has `"cases": "uv run --locked off-conformance check"`; green in `.github/scripts/run-checks` and in a test that runs the command on the repository. `run-checks` names the gate "Suite check (off-conformance check)".
- ✅ AC-12: BOM (UTF-8 and UTF-16), invalid UTF-8, syntax error, duplicate member (with its pointer), `NaN` / `Infinity`, top-level array or string, each in `case.json` and `artifacts.json`; another case in the same suite is still checked.
- ✅ AC-13: size (256 KiB + 2 bytes), depth 17, string 8193 bytes (UTF-8 counted, after unescaping, member names included), number of 41 characters → findings whose messages name the limit; 16 levels, 8192 bytes and 40 characters pass.
- ✅ AC-14: id pattern (`Verifier_Expired-1`, `verifier-001`), prefix versus class, id versus directory name.
- ✅ AC-15: `class` versus parent directory, unknown class directory, plain file in `cases/` and in a class directory, case directory without `case.json` (also `Case.json` and `case.json` as a directory).
- ✅ AC-16: the same case copied into another class directory → both `case.json` files get `id-duplicate`, each naming the other.
- ✅ AC-17: unknown members at the top, in `specRefs`, deep inside `expected`, in `inputs` and in the index, each with the pointer of the member.
- ✅ AC-18: empty `specRefs`, `§8.1` and `08.1` as section, `row` with section `8.1`.
- ✅ AC-19: nonempty `extensions` → `extensions-core`.
- ✅ AC-20: disputed without `issue`, disputed with another repository's URL, `issue` / `withdrawnReason` / `replacedBy` with status `active`, withdrawn without `withdrawnReason`.
- ✅ AC-21: `replacedBy` naming a missing case, the case itself, or an evaluator case from a verifier case; a valid replacement passes.
- ✅ AC-22: a verifier case without `trustPolicy` (`inputs`), and with the evaluator input `request` (`unknown-member` at `/inputs/request`).
- ✅ AC-23: `type: "Profile"` → `validator-type`.
- ✅ AC-24: index with an extra top-level member, an entry with `size`, relative `id`, `sha-512`, upper-case and short hex.
- ✅ AC-25: absolute path, `..`, `.`, empty segment, empty path, backslash, drive letter, control character, and a symbolic link to a file outside the case directory; a spy on `Path.open` shows the file is not opened.
- ✅ AC-26: `inputs.artifacts` with `..`, and `artifacts.json` as a symbolic link outside the case → `index-location`; an index in a subdirectory is valid.
- ✅ AC-27: missing file, path below a file, directory instead of a file, `Trust-Policy.json` versus `trust-policy.json` (found by comparing with the directory listing, so it also works on case-insensitive file systems), and `Artifacts.json` as index path.
- ✅ AC-28: a changed file → `index-digest-mismatch` naming the actual and the indexed digest.
- ✅ AC-29: a duplicated entry → `index-duplicate-entry`; the same id with another digest and the same file under another id → no finding.
- ✅ AC-30: unresolved ArtifactRefs in `inputs` (single and array), in the issuer's `expected.payload` and in `requiresDomainSupport`, each with the pointer of the reference.
- ✅ AC-31: completed with `result: null` or with `errors.mustInclude`, error with `result: "FIT"`, without `errors` or with an empty `mustInclude`.
- ✅ AC-32: duplicate requirement id; completed without `requirementResults`.
- ✅ AC-33: `evaluationStatus: "done"`, `result: "MAYBE"`, `outcome: "OK"`, `predicate: "MAYBE"`.
- ✅ AC-34: verifier `accepted: true` with `reasons` and `false` without; validator `valid: true` with `errors` and `false` without.
- ✅ AC-35: `REVOKED` in a verifier code set and `BAD` in a validator entry → `code-unknown`.
- ✅ AC-36: the same code in both lists of a verifier code set and of an excluded-trace code set; the same validator entry in both lists.
- ✅ AC-37: issuer without `protectedHeader`, with a string `protectedHeader`, without `payload`, and with a `payload` that lacks `digest`.
- ✅ AC-38: `tests/examples/valid/` holds one valid case per class; `tests/test_check_rules.py` has at least one invalid example for every rule, and a test fails if a rule has none. All checks of `.factory/setup.json` are green (216 tests, coverage 97 %).
- ✅ AC-39: `requiresDomainSupport` in a verifier case, an entry missing from `supportedDefinitions`, an entry without an index entry.

## Edge Cases
- ✅ EC-1: `case.json` as a symbolic link to a file outside the case → `layout-outside`; the target is not read.
- ✅ EC-2: unreadable `case.json`, class directory and index subdirectory (chmod 000) → `unreadable` findings for that case only; exit 1.
- ✅ EC-3: `{"artifacts": []}` → no index finding, every input reference is `artifact-ref-unresolved`.
- ✅ EC-4: the same file under two ids → valid.
- ✅ EC-5: unlisted files in the case directory → no finding.
- ✅ EC-6: index entries no input names → no finding.
- ✅ EC-7: for a 1 MiB `case.json` exactly 256 KiB + 1 byte is read (spy on the stream), then `limit-size`.
- ✅ EC-8: `.DS_Store` and hidden directories under `cases/` and in class directories are ignored.
- ✅ EC-9: a disputed case with an unknown member reports exactly that finding.
- ✅ EC-10: an unexpected exception and a missing schema directory → exit 3, message on stderr, nothing on stdout.

## Bugs
- None.

## Security
- `check` reads only: no network, no writes, no subprocesses. Paths from index files are checked textually and after resolving symbolic links before any file is opened. Reading is bounded (256 KiB + 1 byte for JSON, streamed hashing for indexed files). The depth scan runs before the parser, so deeply nested input cannot exhaust the stack. Special files (a FIFO as an index entry) are reported as "not a regular file" without being opened, so they cannot hang the check.
- Output escapes everything outside printable ASCII, so file names with control characters cannot forge output lines.
- No key or JWS material is committed: the example suite's `report.jws` and issuer key file are placeholders written at test time (`tests/helpers.py`).
- Observation (not a finding of the spec): a case directory that is itself a symbolic link is treated as the confinement root. The spec confines paths to the case directory and says nothing about the case directory itself.

## Automated Tests
- Unit and integration (pytest): `test_check_rules.py` (one invalid example per rule plus edge cases), `test_check_command.py` (command behaviour), `test_strict_json.py`, `test_schemas_and_docs.py`. No E2E framework (CLI project).

## Screenshots
- None: no UI.
