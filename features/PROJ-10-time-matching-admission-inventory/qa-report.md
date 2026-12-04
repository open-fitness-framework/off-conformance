# QA Report: PROJ-10 Time, Matching, Admission and Inventory Cases (#44)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** the head of `factory/44`

## Result
**Production-ready:** Yes
- Acceptance criteria: 12 of 12 passed (AC-12's PR table is in the pull request body)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `cases/core-evaluator/` holds exactly the 29 PROJ-6 ids plus the 42 PROJ-10 ids (71); C6, E6 and E8 are `disputed` with `issue` off-specification#35, the others `active`; status, result, outcomes, reasons, exact accepted traces and required exclusions match the restated tables (`test_class_directory_holds_the_proj6_and_proj10_cases`, `test_id_class_and_status`, `test_expected_result_matches_the_table`).
- ✅ AC-2: every case references the deciding section of its rule; the description has one or two sentences, every `§` it names is in `specRefs`, and exactly the disputed cases name off-specification#35 (`test_spec_refs_and_description`).
- ✅ AC-3: on the parsed sources (reports before signing, the case's own ids renamed to the baseline's), every case differs from `evaluator-threshold-pass-001` exactly in the declared JSON paths; a second change is reported (`test_case_differs_from_the_baseline_in_the_described_place`, `test_the_diff_sees_a_second_change`); shared variants (C2/C3 policy, B1/B2 policy, C7/D1/C9 reports, B11/E9 profile) are identical (`test_shared_variants_are_identical`).
- ✅ AC-4: completed cases have one result per profile requirement (B10: two), reasons follow the outcome; exclusions of A6, D2, D4, D5 name a `reportResources` id without assertion, all others a credential id of the case (`test_requirement_results_cover_the_profile_and_name_reports`). Error cases carry only `errors`, like PROJ-6 rows 20 and 23 (§11 allows an empty array).
- ✅ AC-5: D1's expected equals C7's; its `reportResources` are a permutation (`test_report_order_case_expects_exactly_the_majority_case`).
- ✅ AC-6: D2's JWS share the credential id, only the baseline verifies with issuer-a's key; D3's JWS have the same payload bytes, different header bytes, and both verify (`test_forged_variant_shares_the_id_and_does_not_verify`, `test_two_jws_of_one_payload_differ_only_in_the_header_order`).
- ✅ AC-7: A1 +0 s, A2 +1 s, A3 +1 s, A4 maximum + 1 (2592001 s), A5 issuedAt +1 s, A6 startedAt > endedAt, C4 age 442800 s between the profile's 259200 and the policy's 2592000 (`test_time_boundaries`); the other times of A1–A5 stay consistent (`test_time_cases_keep_the_rest_of_the_report_valid`).
- ✅ AC-8: `fixtures/definitions/completeness-nulls-1.json` with required `attribute` and optional boolean `countNulls`, no normalization, documented in `fixtures/README.md`, `.example` names only (`test_new_definition_has_an_optional_parameter`, `test_fixture_world_uses_example_names_only`).
- ✅ AC-9: `tests/proj10_rules.json` has one entry per table row (rule, section, case); each is covered, and a withdrawn or missing case is named (`test_rule_list_has_one_entry_per_row`, `test_every_rule_is_covered`, `test_rule_coverage_names_an_uncovered_rule`).
- ✅ AC-10: `off-conformance generate` (287 cases built, `git status` clean afterwards) and `off-conformance check` (287 cases, no findings) exit 0, also on a fresh clone.
- ✅ AC-11: the fake adapter passes 68 active evaluator cases and reports the 3 disputed ones as `disputedPassed` with their issue; the whole-suite run passes every case (`test_fake_adapter_passes_all_evaluator_cases`, `test_all_cases_pass_with_the_fake_adapter` in the evaluator and verifier modules).
- ✅ AC-12: the PR body has the table of the 42 cases; format, lint, typecheck, test (2061 tests, coverage 98.8 %), workflows and cases are green.

## Edge Cases
- ✅ EC-1: an additional exclusion in D2 passes (`test_further_exclusions_and_x_codes_are_allowed`).
- ✅ EC-2: D3 passes with the baseline record listed once or twice (`test_identical_reports_pass_with_or_without_deduplication`).
- ✅ EC-3: A6 with the report named by its credential id fails (`test_unauthenticated_report_named_by_credential_id_fails`).
- ✅ EC-4: an `X_` code beside the listed codes passes (same test as EC-1).
- ✅ EC-5: the disputed cases carry the proposed code and link #35, so a follow-up only changes code and status; a different code fails the comparison while the runner lists the case as disputed (`test_wrong_code_of_a_disputed_case_fails_the_comparison`).

## Bugs
None found.

## Regression
PROJ-6 tests that assumed exactly 29 evaluator cases now check that their 29 are present (the PROJ-10 module checks the whole directory); the signature check identifies forged reports by the `forger` key in the manifest instead of a report id, because D2's forged variant carries the baseline id; the `.example` check ignores the `issue` link of disputed cases. The verifier module's whole-suite run counts 68 passed and 3 disputed evaluator cases.

## Security
- No JWS and no private key committed: forged and reordered variants are generated at test time and git-ignored; no scanner exceptions.
- No network access, no new dependency.

## Automated Tests
- Unit: `tests/test_proj10_cases.py` (266 tests), adapted `tests/test_core_evaluator_cases.py` and `tests/test_core_verifier_cases.py`. E2E: not applicable (no UI).
