# QA Report: PROJ-7 Verifier Cases: Signature and JWS Adversarial Set (#28)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-02 · **Commit:** `94a543f` (plus this report)

## Result
**Production-ready:** Yes
- Acceptance criteria: 12 of 12 passed (AC-12 is checked on the pull request itself)
- Edge cases: 5 of 5 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

The expected results were written from the specification text (OFF 0.3-draft on `off-specification` main: §8.1 with the codes by level of off-specification#30, §8.2, §6.1, §6.3, §4.1). No implementation was run to obtain them. The tests check the suite's own guarantees; the derivations are for review in the pull request.

## Acceptance Criteria
**Cases**
- ✅ AC-1: `cases/core-verifier/` contains exactly the 41 ids of the tables, all `active`, each with the inputs `report` and `trustPolicy` and the listed expected result (`test_core_verifier_has_exactly_the_41_cases`, `test_status_inputs_and_expected_result`).
- ✅ AC-2: every case's `specRefs` is §8.1 followed by exactly its deciding sections (§8.2 for trust and key matching, §6.1/§6.3 for the payload shape, §4.1 for duplicate members); every description has one or two sentences, names one of its sections and the expected code (`test_spec_refs_and_description`).
- ✅ AC-3: for each of the 33 cases of groups B, C and D a check decodes the case's JWS and A1's and asserts the one described difference in header, payload and signature (`test_rejected_case_differs_from_the_baseline_in_one_respect`). The checks are not vacuous: a JWS with one more defect fails them (`test_defect_check_detects_a_second_defect`).
- ✅ AC-4: groups A and D and C2/C3 verify with `cryptography` under their signing key; group A also under the key the policy lists for its `kid`, in the entry of the credential's issuer (`test_signature_verifies_under_its_signing_key`, `test_accepted_case_verifies_under_the_policy_key_of_its_kid`).
- ✅ AC-5: B24's policy contains `https://issuer-a.example#key-1`, the header's `jwk` is `forger`'s key, and the signature verifies with the embedded key but not with the policy key (`test_embedded_jwk_case`).
- ✅ AC-6: A8's policy lists `key-1` and `key-2` for `issuer-a`, the report's `kid` is `key-2` and it does not verify with `key-1` (`test_second_policy_key_case`).

**Coverage**
- ✅ AC-7: `RULES` in `tests/test_core_verifier_cases.py` is the committed list (the twelve §8.1 rules of AC-7 and the fourteen verifier items of briefing §4.2), each with a tag phrase. `test_every_rule_is_covered_by_an_active_case` passes; `test_rule_coverage_names_an_uncovered_rule` shows that a rule whose only case is disputed is named as missing.

**Protocol and examples**
- ✅ AC-8: `docs/adapter-protocol.md` §6.2: `accepted` covers signature, header, payload shape and trust policy; of the time fields only those consistent within the credential (`validUntil` later than `validFrom`); a new paragraph says that `verify` has no evaluation time and that EXPIRED, NOT_YET_VALID and STALE_ASSESSMENT are not part of it. The verify example now shows INVALID_TIME.
- ✅ AC-9: `verifier-expired-report-001` is replaced by `verifier-invalid-time-001` (validUntil before validFrom → INVALID_TIME, INVALID_SIGNATURE must not appear) in `tests/examples/valid/`, `docs/case-format.md` §8.2 and `docs/generator.md`; the golden digests are updated; every test that used the old example passes. The evaluator examples keep EXPIRED: they have an `evaluatedAt` (approved assumption).

**Suite**
- ✅ AC-10: on a fresh clone of the branch, `off-conformance check` passes before `generate`, `generate` exits `0`, `check` passes again, and the working tree stays clean. `git ls-files` contains no `.jwt`, `.jws` or `TEST-ONLY-*` file; the test also asserts that every `report.jwt` is git-ignored.
- ✅ AC-11: `off-conformance run` with the fake adapter answering the expected results: 41 verifier and 29 evaluator cases passed, exit `0` (`test_all_cases_pass_with_the_fake_adapter`). Negative control: the fake adapter answering UNTRUSTED_ISSUER for `verifier-vc-wrapper-001` and rejecting `verifier-high-s-001` fails exactly these two cases.
- ✅ AC-12: the pull request body has the table of all 41 cases; all checks of `.factory/setup.json` are green (ruff format, ruff check, mypy strict, pytest with 98.8 % coverage, actionlint, `off-conformance check`).

## Edge Cases
- ✅ EC-1: B3 (ES384) is one `header-set` before signing; its description names the single rule (unnegotiated algorithm). D2 adds the four JWT claims as one defect, "registered JWT claims".
- ✅ EC-2: header and payload segments encode ASCII JSON without `>`, `?` or `~` and can never contain `-` or `_`; B16 and B17 use the signature segment, which contains both and has unused bits. B15 pads the header, B18 puts a space into the payload. AC-3 checks that each defect is really there.
- ✅ EC-3: B24 expects only INVALID_SIGNATURE under `mustInclude`; UNTRUSTED_ISSUER is not forbidden.
- ✅ EC-4: C3 expects UNTRUSTED_ISSUER; INVALID_SIGNATURE is neither required nor forbidden.
- ✅ EC-5: no case has a `mustNotInclude` code; further codes are shown as additional codes.

## Cross-check with a throwaway strict verifier
To make sure each variant really contains its defect, a minimal strict §8.1 verifier written only for QA (not committed, not a source of expected results) was run over the generated cases: 40 of 41 matched. The difference is D1 (`vc` wrapper): that verifier looked up the top-level `issuer` before checking the payload shape, found none and reported UNTRUSTED_ISSUER. §8.1 ties the `vc` wrapper to INVALID_VALUE, so the case is right. Verifier implementers need to check the shape as well as the trust, which is the point of the case.

## Bugs
None.

## Security
- No JWS, no private key and no key-like material is committed; signed reports are generated and git-ignored, and `check` guards against `committed-jws` and `committed-private-jwk`. D4's `proofValue` is a plain illustrative string, not a signature.
- No network access was added to the tooling; the specification text was read once during the build to write the descriptions.

## Automated Tests
- New: `tests/test_core_verifier_cases.py` (155 tests). Whole suite: 957 passed, coverage 98.8 %.
- E2E: not applicable (no UI).

## Screenshots
None (no UI).
