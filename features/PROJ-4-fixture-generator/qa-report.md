# QA Report: PROJ-4 Fixture Generator (#17)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-01 · **Commit:** `b30aab0` (plus this report)

## Result
**Production-ready:** Yes
- Acceptance criteria: 34 of 34 passed
- Edge cases: 11 of 11 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0 (one Low found and fixed, see "Bugs")

## Acceptance Criteria
**`generate`**
- ✅ AC-1: every manifest output exists, no `@digest:`/`@key:` left, `artifacts.json` lists every indexed output with id, SHA-256 and path, `index: false` outputs are left out; the generated suite passes `check` (`test_every_output_exists_with_placeholders_replaced`, `test_index_false_outputs_are_not_indexed_but_can_be_digest_targets`).
- ✅ AC-2: a second run writes nothing; bytes and modification times are unchanged (`test_second_run_changes_nothing`).
- ✅ AC-3: every generated file of both example suites (30 cases, including JWS and keys) matches `tests/examples/golden.sha256`; a run from another directory with another locale gives the same bytes (`test_generated_files_match_the_golden_digests`, `test_output_does_not_depend_on_locale_or_directory`). All writes are binary, all paths `/`-joined.
- ✅ AC-4: stale files (also nested, hidden, symbolic links) are removed and listed as `removed <path>`; `src/` is never touched (`test_stale_files_are_removed_and_listed`, `test_symbolic_link_directory_is_stale`).
- ✅ AC-5: `--case` (repeatable) builds only those cases; an unknown id exits 2 with nothing on stdout.
- ✅ AC-6: `--out` writes `cases/` (with `src/`, JWS and keys), `fixtures/`, `schema/`, `LICENSE`, `LICENSE-DATA`; the working tree is unchanged (bytes and times); the copy passes `check`. Also run by hand on the repository.
- ✅ AC-7: 73 invalid examples, one or more per generator rule (unknown placeholder target, cycle, invalid key name, unknown fixture, invalid manifest, contradicting operations, output paths, sources), each with case id, file and JSON Pointer; nothing is written for that case, the other three cases are built, exit 1, and `check` reports the same finding (`tests/test_generator_errors.py`).
- ✅ AC-8: stdout per class "n cases built, n files written, n files removed" and a total; exit 0; usage errors (missing suite, unknown option, unknown case, unusable `--out`) exit 2; an internal error exits 3.
- ✅ AC-9: a raw source with BOM, CRLF, duplicate members and invalid UTF-8 is copied byte for byte, only `"@key:…"`/`"@@…"` tokens are replaced.
- ✅ AC-10: `@@digest:report.jws` becomes the literal `@digest:report.jws` (example evaluator request).
- ✅ AC-11: the shared trust policy with `@key:issuer-a.x/.y` gives identical coordinates in both cases; a `@digest:` in a shared fixture resolves to the output of the case that uses it.

**Keys**
- ✅ AC-12: scalar = `int(SHA-256("off-conformance test key: issuer-a")) mod n`; coordinates checked against `cryptography`.
- ✅ AC-13: `keys/TEST-ONLY-issuer-a.private.jwk.json` with `kty`, `crv`, `x`, `y`, `d`; `git check-ignore` confirms it is ignored.
- ✅ AC-14: names with upper case, `_`, space, `.`, non-ASCII or empty are errors (`key-name`), in placeholders and in `sign.key`.

**Signatures**
- ✅ AC-15: `rfc6979` signatures equal RFC 6979 A.2.5 (P-256, SHA-256, messages "sample" and "test").
- ✅ AC-16: the explicit-nonce routine with the vectors' `k` gives the same `r`, `s`.
- ✅ AC-17: header bytes `{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":…}`, JCS payload, 64-byte `R‖S`, verifies with `cryptography`, no final newline.
- ✅ AC-18: `label:` signatures are identical across runs and differ from RFC 6979 and from another label.
- ✅ AC-19: `short-r` / `short-s` give a zero first byte of `r` / `s` and verify.
- ✅ AC-20: a simulated explicit-nonce routine that returns a wrong `s` gives `signature-invalid` at `/artifacts/0/sign`; the case directory keeps only `src/`.
- ✅ AC-21: the JCS form of `report.credential.json` equals the decoded JWS payload; `1.50` stays `1.50` in the readable file; payload operations are reflected.

**Adversarial operations**
- ✅ AC-22: every one of the 21 operations alone: "before" operations verify over the changed segments and change only header or payload; "after" operations change only the described segment(s) (`tests/test_jws.py`).
- ✅ AC-23: `high-s` gives `s > n/2` and verifies, for four different nonces.
- ✅ AC-24: `hmac` gives `alg: HS256` and HMAC-SHA-256 keyed with `0x04‖X‖Y`.
- ✅ AC-25: `embed-jwk` adds the public JWK (no `d`) and verifies.
- ✅ AC-26: operations apply in the listed order (wrap/set and padding/whitespace in both orders); 18 contradicting combinations are rejected.

**`check` extended**
- ✅ AC-27: on a real fresh `git clone` of the branch (no JWS, keys or fixture copies), `check` passes both example suites (4 and 26 cases) and writes nothing.
- ✅ AC-28: a changed `case.json`, `artifacts.json`, readable credential or `.gitignore` is `generated-differs` with "run off-conformance generate"; a missing committed output is `generated-missing`; a present but outdated JWS is reported too.
- ✅ AC-29: a stale file is `stale-file`; files under `src/` are allowed.
- ✅ AC-30: a JWS in a text file and a private JWK (parsed or not) in a case or in `fixtures/` are findings; generated JWS, keys and fixture copies are not; dotted names and URLs are not taken for JWS.
- ✅ AC-31: a missing `src/manifest.json` is `manifest-missing` in `check` and in `generate`.

**Repository and documentation**
- ✅ AC-32: `.gitignore` has `**/cases/**/*.jws`, `*.jwt`, `keys/TEST-ONLY-*`; fixture copies are ignored by the generated per-case `.gitignore` (checked with `git check-ignore --no-index`); `.gitattributes` marks `cases/**` and `fixtures/**` (and the test suites') `-text`.
- ✅ AC-33: `docs/generator.md` covers manifest, placeholders, key derivation, nonce modes, every operation with stage and effect (the table is checked against the catalogue), output format, committed vs generated, `generate` and `check` with examples (the manifest example is the committed file; the `sign` examples are validated).
- ✅ AC-34: example cases for each class (`tests/examples/valid/`) and one verifier case per operation and per nonce mode (`tests/examples/generator/`); every check of `.factory/setup.json` is green.

## Edge Cases
- ✅ EC-1: `a.json` ↔ `b.json` is `placeholder-cycle` "a.json -> b.json -> a.json" with file and pointer; also a self-reference and a cycle through `artifacts.json`.
- ✅ EC-2: a `@digest:` target with `index: false` is allowed.
- ✅ EC-3: after changing a shared fixture, `check` reports `case.json`, `artifacts.json` and the copy of both cases until `generate` runs.
- ✅ EC-4: `nonce: ["short-r", "short-s"]` is `operations-conflict`; `short-s` with `high-s` too.
- ✅ EC-5: `label:` with empty text is an error.
- ✅ EC-6: a forced zero scalar retries with `/1`.
- ✅ EC-7: outputs under `src/`, leaving the case, absolute, reserved, colliding (also by letter case or as a directory of another output) are `output-path` errors.
- ✅ EC-8: raw sources with invalid UTF-8 or a BOM are copied as they are.
- ✅ EC-9: `--out` to a non-empty directory, a file or a path inside `cases/` exits 2 without writing; an empty directory is accepted.
- ✅ EC-10: a run interrupted after two files (with a half-written temporary file) is reported by `check`; the next `generate` removes the temporary file and completes the case.
- ✅ EC-11: covered by the golden digests and the RFC 6979 tests; runbook added to `docs/operations.md`.

## Bugs
- **B-1 (Low, fixed in `b30aab0`):** a source that is a symbolic link out of `src/` was correctly not read, but the error said "does not exist". Now: "… resolves outside src/ (symbolic link); not read"; a directory as source says "is not a regular file".

## Security
- **No key or JWS material in Git:** gitleaks (`factory-verify` secret scan) over the whole branch history: no findings. The RFC 6979 vector values in the tests are published test vectors; test keys and JWS in tests are derived at test time. A first version stored the golden digests as JSON, which gitleaks read as credential assignments; they are now in `sha256sum` format and the branch history was rewritten before the PR.
- **Path confinement:** sources are located with the PROJ-3 confinement rules (no `..`, no absolute paths, letter case, symbolic links resolved and kept inside `src/` or `fixtures/`). Output paths are restricted to plain segments inside the case directory. Writing replaces an output that is a symbolic link instead of following it; stale symbolic links are removed without following them.
- **No network, no clock:** the generator reads only the suite; nothing in the output depends on time or locale.
- `check` writes only into a temporary directory that it removes.

## Automated Tests
- Unit and command tests (pytest): 504 tests, branch coverage 99 % (`off_conformance`). New: `test_keys_and_signing.py`, `test_jws.py`, `test_generator.py`, `test_generator_errors.py`, `test_check_regeneration.py`, `test_generator_docs.py`, `test_jsonio_and_placeholders.py`; the PROJ-3 tests run on generated copies of the converted example suite.
- ruff format, ruff check, mypy strict, actionlint, `off-conformance check`: green.
- E2E: not applicable (CLI, no UI).

## Screenshots
None: command-line tool without UI.
