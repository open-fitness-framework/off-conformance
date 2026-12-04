# QA Report: PROJ-11 End-to-End Cases: Appendix A and the Guides (#49)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** the head of `factory/49` (see the PR)

## Result
**Production-ready:** Yes
- Acceptance criteria: 13 of 13 testable here passed (AC-14 is checked on the pull request)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `vendor/off-specification/examples/` holds the four examples (120 files, the complete `spec/0.3/examples/` at `6caf96d88144d33ad4200ed0685f06462a8c3778`); `diff -r` against a clone of that commit shows no difference. `SOURCE.md` names repository, commit, path, commit date and sync date; `LICENSE` is the Apache-2.0 text. Tests compare every file with `SHA256SUMS` and with the digests of the examples' `artifacts.json` (the only index entries without a file are the 12 signed reports).
- ✅ AC-2: `scripts/sync_examples.py <commit>` replaced the copy (used for this build); tests run it against a local Git repository (abbreviated commit, byte-exact including CRLF, removed files disappear, failure changes nothing). The package imports no network module.
- ✅ AC-3: all 12 example reports are rebuilt with JCS header and payload, RFC 6979 and the published keys; each has exactly the digest of its example's `artifacts.json` and verifies with the key the trust policy lists for its `kid`.
- ✅ AC-4: `check` has no finding for the 10 published `TEST-ONLY-*.private.jwk.json` files; a private JWK elsewhere in `vendor/` or in `fixtures/` and a JWS in `vendor/` are findings. Git tracks no `.jws`/`.jwt` and no private JWK outside the vendored examples. gitleaks (default rules): no leaks.
- ✅ AC-5: 59 cases (8 evaluator, 7 verifier, 7 issuer, 37 validator), ids `<class>-e2e-<example>-<object>-001`, all `active`, `extensions` `[]`.
- ✅ AC-6: a test derives A1–A6 from the documented decisions (status, result, outcomes, reasons, exact `acceptedTrace`, every documented `excludedTrace` entry) and finds no difference; a changed reason is detected.
- ✅ AC-7: A1 requires domain support for `https://defs.example.org/off/attribute-completeness/1.0` with its pinned digest; A2–A8 have no `requiresDomainSupport`.
- ✅ AC-8: A7 and A8 expect `error`, `result` null, `UNSUPPORTED_EXTENSION`; their descriptions name the documented decision and E1, E2 and E4.
- ✅ AC-9: B1–B7 use the pinned report bytes and the example's policy; C1–C7 use the credential's body, `id`, `issuer`, `validFrom`, `validUntil`, the example's `kid` and published key; the expected payload is the example's `*.credential.json` byte for byte (and equal after JCS).
- ✅ AC-10: the 37 objects read from the three core examples' manifests each have exactly one validator case with the exact bytes and the matching `type`.
- ✅ AC-11: `specRefs` stay within the deciding sections per class; every description names Appendix A or the guide in one or two sentences.
- ✅ AC-12: `off-conformance generate` and `off-conformance check` exit 0 (346 cases, no findings).
- ✅ AC-13: the PROJ-5 fake adapter (declaring the Appendix A completeness definition) passes all 59 cases and every other case; no failures, harness failures or skips.
- ⏳ AC-14: the PR body has the table of the 59 cases; the checks of `.factory/setup.json` are green locally and in `factory-verify`.

## Edge Cases
- ✅ EC-1: no contradiction found in what the cases check (time order of all 12 report bodies, codes of the documented decisions are core codes); no case is `disputed`.
- ✅ EC-2: a changed vendored credential makes `generate` fail with `example-report`, naming the example and the report; the case is not written and `check` reports the same.
- ✅ EC-3: an adapter without the Appendix A definition skips A1 with "definition support"; the other seven evaluator cases pass.
- ✅ EC-4: every case has its own index; no (id, digest) pair repeats within one.

## Bugs
- None.

## Security
- Example paths are confined (no `..`, no absolute paths, symbolic links out of the vendored folder are not followed); key files named by an example's manifest go through the same checks, and a published key must have `x`, `y` matching `d`.
- Only the published TEST-ONLY keys are committed (10 files, the issue comment said 12: there are 12 reports, two of them signed with the same key). They carry no authority; gitleaks reports no leak.
- No network access in the tooling; only the sync script, run by a person, clones.

## Automated Tests
- `tests/test_vendored_examples.py` (50 tests) and `tests/test_e2e_cases.py` (193 tests); tests of earlier features adapted to the new cases.
- Full suite: 2304 tests, coverage 98.8 %; ruff format, ruff check, mypy strict, actionlint and `off-conformance check` green.

## Screenshots
- None: no UI.
