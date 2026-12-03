# QA Report: PROJ-14 Validator Cases: Object Validity per Type (#35)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-03 · **Commit:** `6ec9773`

## Result
**Production-ready:** Yes
- Acceptance criteria: 11 of 11 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `cases/core-validator/` holds exactly 164 cases, the 121 ids of the tables and the 43 of PROJ-8; each new case has the listed `inputs.type`, status `active`, `extensions` `[]` and expected result (`test_core_validator_has_the_164_cases`, `test_status_inputs_and_expected_result`).
- ✅ AC-2: `specRefs` start with the deciding sections and include the carrier's section; every description has one or two sentences, names the deciding section and the code (or "valid") and the rule's tag (`test_spec_refs_and_description`).
- ✅ AC-3: each of the 112 changed objects equals its carrier with its one edit applied, compared on the parsed value with number literals and member order; a second change is detected; B19, C2, F1, G2, G12 add one element and the missing-member cases remove one (`test_case_differs_from_its_carrier_in_one_place`, `test_additions_and_removals_change_one_element`, `test_defect_check_detects_a_second_change`).
- ✅ AC-4: every invalid case has exactly one `mustInclude` entry, INVALID_TIME only for G16, G17 and H5, the table's pointer or none, and an empty `mustNotInclude` (`test_codes_follow_the_tables`).
- ✅ AC-5: carriers and full variants are fixtures documented in `fixtures/README.md`, every URI is under `.example` or a vocabulary host, and the three decisions pin the real digest of the baseline request bytes with `decidedAt` equal to `evaluatedAt`.
- ✅ AC-6: `test_full_variants_use_every_optional_core_member` checks every listed optional member of the five full variants.
- ✅ AC-7: B19 uses `https://www.open-fitness-framework.org/spec/0.3/extensions/E3` twice; the extension members of B20-B24, C8, C9 and F5 have their section's shape and no object declares an extension (`test_extension_members_have_their_extensions_shape`).
- ✅ AC-8: the committed list has 106 rules (one per row of B-I, each with its section); all are covered, and a rule whose only case is disputed is named (`test_every_rule_is_covered_by_an_active_case`, `test_rule_coverage_names_an_uncovered_rule`).
- ✅ AC-9: `off-conformance generate` and `off-conformance check` exit 0 (234 cases checked, no findings).
- ✅ AC-10: the fake adapter returning the expected results passes all 164 validator cases and every other case (`test_all_cases_pass_with_the_fake_adapter`).
- ✅ AC-11: the PR body carries the table of all 121 cases; format, lint, typecheck, test, workflows and cases checks are green.

## Edge Cases
- ✅ EC-1: only the listed entry is required (`mustInclude` with one entry, nothing in `mustNotInclude`), so further errors are allowed.
- ✅ EC-2: no case lists INVALID_PROFILE, INVALID_REQUEST, POLICY_UNAVAILABLE or an `X_` code in `mustNotInclude`.
- ✅ EC-3: B19 expects INVALID_VALUE without a pointer and `extensions` `[]`.
- ✅ EC-4: the credential cases validate the JSON payload (`credential.json`); H9 changes the embedded body.
- ✅ EC-5: group A validates the fixtures themselves; the AC-3 test applies each edit to the generated carrier, so a corrected carrier fails until its cases are regenerated.
- ✅ EC-6: no case changes the trace naming of the decision carriers.

## Bugs
None found.

## Security
- No private key material is committed: E6's `d` is written as the placeholder `@key:issuer-a.d` in a shared fixture; the generator resolves it only into the case's git-ignored copy and rejects it in case sources, signed sources and operations (`tests/test_private_key_placeholder.py`). `check` still reports a literal `d` (`committed-private-jwk`), and a test asserts the scalar appears in no committed source.
- No JWS committed; no network access added.

## Automated Tests
- Unit/suite: `tests/test_core_validator_objects.py` (new), `tests/test_private_key_placeholder.py` (new), `tests/test_core_validator_cases.py` (adjusted to the 164-case class). Full suite green with 98.8 % coverage.

## Screenshots
None: no UI.
