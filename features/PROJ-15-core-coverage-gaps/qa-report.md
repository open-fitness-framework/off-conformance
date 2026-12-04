# QA Report: PROJ-15 Cases for the Core Coverage Gaps (#57)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** `01aba16` (plus this report)

## Result
**Production-ready:** Yes
- Acceptance criteria: 13 of 13 passed (AC-13 is completed by the pull request body)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: The five cases exist with the ids, inputs, expectations and `statements` of table A, `active`, `extensions` `[]` (`test_id_status_expected_and_statements`, `test_inputs_of_*`).
- ✅ AC-2: A1 equals the PROJ-14 full decision with only `request` removed; A2 equals the baseline profile plus one last member `imports` (one ArtifactRef that pins another profile by its real digest).
- ✅ AC-3: The signed body of A3 differs from the baseline body only in `coverage` (E1 sampled with a `samplingPlan`); nothing declares E1. With the baseline coverage the body is JCS-equal to the baseline body, whose record matches the requirement and satisfies `gte 0.98` (0.987).
- ✅ AC-4: A4's indexed profile bytes differ from the pinned original, are JCS-equal to it, have other member order, carry their own digest; the request pins the original digest, which is in no index entry.
- ✅ AC-5: A5's payload is JCS-equal to the PROJ-14 FIT carrier (`validator-carrier-decision-fit-001`, expected valid), passes the decision schema without undefined members; the protected header is byte-identical to the baseline report's (ES256, `vc+jwt`, `vc`, issuer-a's `kid`) and the signature verifies with the policy key.
- ✅ AC-6: `specRefs` open with the deciding sections; each description states rule and result in one or two sentences and names the codes.
- ✅ AC-7: `decidedAt` before a valid `evaluatedAt`, or not a valid timestamp, fails the case with a message naming 11-1; requests without a valid `evaluatedAt` (missing, invalid, not a JSON object, not in the index) skip the check.
- ✅ AC-8: An E2 or E4 code (in `errors`, requirement `reasons` or `excludedTrace` `reasons`) not declared in the request's `requiredExtensions` fails the case naming 11-6.
- ✅ AC-9: Unit tests cover pass, fail and skipped; runs with the fake adapter show a passing case and failed (not harness-failed) cases; `docs/case-format.md` §7.2 and `docs/adapter-protocol.md` §6.1 state both checks.
- ✅ AC-10: 13-7 has no justification and is named by the three unavailable-input cases (with §13 in `specRefs`); 2.2-2 is justified `not-observable` with the spec's sentence; the two representative cases name 11-1 and 11-6.
- ✅ AC-11: `off-conformance coverage`: core gap 0, gate 100.0 (128 of 128); `.factory/setup.json` runs `coverage --fail-under 100`, which CI runs through `.github/scripts/run-checks`.
- ✅ AC-12: `generate`, `check` (351 cases, no findings) and `coverage --fail-under 100` exit 0; the fake adapter passes every case (the class-wide runs in the PROJ-6/8/10/14 tests, widened by the new cases).
- ✅ AC-13: All seven checks of `.factory/setup.json` are green; the PR body contains the table of cases, the two runner checks and the coverage summary.

## Edge Cases
- ✅ EC-1: `decidedAt` equal to `evaluatedAt` passes; the fake adapter now answers exactly that, so every suite run exercises the boundary.
- ✅ EC-2: An invalid `evaluatedAt` (fractional seconds, month 13, a number) skips 11-1.
- ✅ EC-3: An error decision for a request that is invalid for another reason but has a valid `evaluatedAt` is checked.
- ✅ EC-4: `X_REVOKED`, `X_STATUS_REQUIRED` and core codes are ignored by 11-6.
- ✅ EC-5: A fake adapter answering FIT for A5 fails the case (manual run: 2 failed of A3–A5, A3 passed).
- ✅ EC-6: A fake adapter answering a completed decision for A4 fails the case (same run).

## Bugs
None.

## Security
- No findings. No JWS or private key is committed: the three new signed reports are generated (RFC 6979) and git-ignored (`test_signed_inputs_are_never_committed`); the runner reads the request from the generated suite, never from the adapter's copy; no network access.

## Automated Tests
- Unit: `tests/test_runner_decision_checks.py` (timestamps, 11-1, 11-6, request reading, runs with the fake adapter, docs) and `tests/test_core_coverage_gaps.py` (AC-1 to AC-6, AC-10 to AC-12). Existing class-count tests widened by the new ids. Full suite green with coverage above 90 %. · E2E: not applicable (CLI tool, no UI).

## Screenshots
None: no visible UI.
