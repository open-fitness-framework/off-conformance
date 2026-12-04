# QA Report: PROJ-9 Issuer Cases (#40)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** `0dfac77`

## Result
**Production-ready:** Yes
- Acceptance criteria: 12 of 12 passed (AC-12's PR table is in the pull request body)
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

## Acceptance Criteria
- ✅ AC-1: `cases/core-issuer/` holds exactly the 11 ids of the tables; each is `active`, has `extensions` `[]` and the PROJ-3 `sign` inputs in their order (A2 without `validUntil`) (`test_core_issuer_has_exactly_the_11_cases`, `test_status_extensions_and_sign_inputs`).
- ✅ AC-2: every case names §6.1 and §8.1; B2, B3, C1 and C2 add §4.1, B4 adds §4.2; every description names the section and the rule and says why ("so …") in one sentence (`test_spec_refs_and_description`).
- ✅ AC-3: A1's body and expected payload are the bytes of `fixtures/report-bodies/baseline.json` and `fixtures/credentials/baseline.credential.json` with their definition digest placeholder resolved; its inputs are the spec's baseline (`test_baseline_reproduces_the_shared_body_and_credential`).
- ✅ AC-4: on the parsed inputs (body and key name resolved), header and expected credential, each case differs from A1 exactly at the listed JSON Pointers; B1's body is the full body fixture and changes only body and `offReport`; a second change is detected (`test_case_differs_from_the_baseline_in_its_one_place`, `test_diff_finds_a_second_change`, `test_changed_values_are_the_ones_of_the_spec`).
- ✅ AC-5: each expected credential equals the §6.1 assembly of its inputs (context, type, id, issuer, validFrom, validUntil only when given, credentialSubject id/type/offReport), also in member order (`test_expected_credential_is_the_6_1_assembly`).
- ✅ AC-6: `expected.protectedHeader` is exactly the four members with the input `kid`; the key file's scalar and coordinates are those derived from its name, and that name has this `kid` in the key table of `fixtures/README.md` (`test_protected_header_and_kid_of_the_key`).
- ✅ AC-7: B2 has no lone surrogate, B3's numbers are integers ±9007199254740991 and 0, B4 matches the decimal grammar, B5 is `earl:manual`, C1/C2 are absolute HTTPS URIs without fragment (`test_b2_*`, `test_b3_*`, `test_b4_*`, `test_b5_*`, `test_c_identifiers_*`).
- ✅ AC-8: B2's body bytes contain `ß`, `é`, U+1D11E as raw UTF-8 (`F0 9D 84 9E`), `\"`, `\\` and `\u001f`, no raw control byte and no surrogate escape (`test_b2_bytes`).
- ✅ AC-9: `generate` writes `keys/TEST-ONLY-<name>.private.jwk.json` per case; keys and fixture copies are git-ignored, the case's own outputs are not; no tracked file under `cases/core-issuer` has a `"d"` member or a JWS (`test_generate_writes_the_private_key`, `test_keys_and_copies_are_git_ignored_and_readable_outputs_are_not`, `test_no_private_key_or_jws_is_committed`); `check` reports no `committed-private-jwk`.
- ✅ AC-10: `off-conformance generate` (245 cases built) and `off-conformance check` (245 cases checked, no findings) exit 0, also on a fresh clone.
- ✅ AC-11: the fake adapter passes all 11 issuer cases and all 234 other cases on a generated copy (`test_all_cases_pass_with_the_fake_adapter`).
- ✅ AC-12: the PR body has the table of the 11 cases; format, lint, typecheck, test, workflows and cases checks are green.

## Edge Cases
- ✅ EC-1: a JWS with the header members reversed and an indented payload passes A1 (`test_other_member_order_whitespace_and_high_s_pass`).
- ✅ EC-2: the same JWS with a high-S signature passes.
- ✅ EC-3: `"validUntil": null` fails A2 (`test_validuntil_null_fails_a2`).
- ✅ EC-4: `"0.98"` in B4, a decoded `~` or a dropped trailing slash in C1, lower-case percent-encoding in C2 and a trailing slash on the issuer fail (`test_normalised_value_fails`).
- ✅ EC-5: a JWS with a trailing newline fails; so does a JWS with another `kid` (`test_wrong_kid_and_trailing_newline_fail`).

## Bugs
None found.

## Regression
The fake adapter runs of PROJ-6, PROJ-7 and PROJ-8/14 used the working tree; signing needs the git-ignored keys, so they now run on their generated copies. A fresh clone runs the four class test modules and `check` green, and `generate` leaves `git status` clean.

## Security
- No private key and no JWS committed: keys are `key` outputs of the manifest, written only to git-ignored `keys/TEST-ONLY-*`; A1's body and credential are git-ignored copies of the shared fixtures. No scanner exceptions.
- No network access and no new dependency.

## Automated Tests
- Suite: `tests/test_core_issuer_cases.py` (new, 100 tests); `tests/test_core_{evaluator,verifier,validator}_cases.py` (fake adapter run on a generated copy). Full suite: 1795 passed, coverage 98.8 %.
