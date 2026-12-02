# QA Report: PROJ-8 Validator Cases: Strict JSON, Typed Values, Times and URIs (#30)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-02 · **Commit:** `545ee2e`

## Result
**Production-ready:** Yes
- Acceptance criteria: 9 of 9 passed (AC-9: PR table and green checks are verified on the pull request)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `cases/core-validator/` holds exactly the 43 ids of the tables; every case is `active` with the listed `inputs.type`, expected result and pointer (`test_core_validator_has_exactly_the_43_cases`, `test_status_inputs_and_expected_result`).
- ✅ AC-2: every case cites §4.1 or §4.2 first plus its carrier's section; every description has one or two sentences, names the deciding section and the code or "valid" (`test_spec_refs_and_description`).
- ✅ AC-3: each B case equals carrier A1's bytes with exactly the described edit; each C-F case equals its carrier's parsed value (number literals kept) with exactly the described change, member order included. A second change is detected (`test_case_differs_from_its_carrier_in_one_place`, `test_defect_check_detects_a_second_change`).
- ✅ AC-4: B3-B9 (and B1, B2) are `raw` sources; the bytes contain NaN, Infinity, the byte FF, `\ud800`, a leading `EF BB BF`, an array wrapper and a trailing `{}`; a strict reader rejects all of them (`test_byte_level_*`).
- ✅ AC-5: exactly one `mustInclude` entry per invalid case, INVALID_VALUE for B, C, D, F and INVALID_TIME for E; no pointer for B and C9 (`test_codes_by_group`).
- ✅ AC-6: the committed rule list (the AC-6 rules plus the byte order mark and the non-object top-level value) is covered by active cases; a rule whose only case is disputed is named (`test_every_rule_is_covered_by_an_active_case`, `test_rule_coverage_names_an_uncovered_rule`).
- ✅ AC-7: `off-conformance generate` and `off-conformance check` exit 0 (113 cases, no findings).
- ✅ AC-8: the fake adapter passes all 43 validator cases and all 70 other cases (`test_all_cases_pass_with_the_fake_adapter`).
- ✅ AC-9: all checks of `.factory/setup.json` green locally; the case table is in the PR body.

## Edge Cases
- ✅ EC-1: B5-B9 expect `valid: false` with INVALID_VALUE; `case.json` stays readable, only the object is malformed.
- ✅ EC-2: A1-A5 use the shared fixtures unchanged (`test_carriers_are_the_shared_fixtures`); the C-F sources are derived from them and the diff test fails if a carrier changes without its variants.
- ✅ EC-3: `mustNotInclude` is empty, so additional object-level codes are allowed.
- ✅ EC-4: group B has no pointer.
- ✅ EC-5: every `case.json` passes `check`; outside group B every object is strict JSON (`test_other_objects_are_strict_json`).

## Additional checks
- A lenient adapter that answers `valid: true` for everything fails exactly the 35 invalid cases and passes the 8 valid ones, so every invalid case actually discriminates.
- The report body fixture equals the `offReport` of the baseline credential (`test_report_body_fixture_is_the_credentials_report_body`).

## Bugs
- None.

## Security
- No findings. No JWS or private key is committed (`check`: no `committed-jws` / `committed-private-jwk`); the request cases' signed baseline report is git-ignored. Hosts are `.example` names only.

## Automated Tests
- Unit: `tests/test_core_validator_cases.py` (179 tests); full suite 1136 passed, coverage 98.8 %. E2E: not applicable (no UI).

## Screenshots
- None (no UI).
