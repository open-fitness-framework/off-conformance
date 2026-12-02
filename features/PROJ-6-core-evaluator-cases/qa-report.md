# QA Report: PROJ-6 Core Evaluator Cases from Section 15.1 (#23)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-02 · **Commit:** `a8da238` (plus this report)

## Result
**Production-ready:** Yes
- Acceptance criteria: 15 of 15 passed (AC-15 is checked on the pull request itself)
- Edge cases: 6 of 6 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0 open; 1 High found and fixed during QA (B-1)

The expected results were written from the specification text (OFF 0.3-draft on `off-specification` main, including the §11 code list of off-specification#27). No implementation was run to obtain or check them. The tests check the suite's own guarantees; the derivations themselves are for review in the pull request.

## Acceptance Criteria
**Fixtures**
- ✅ AC-1: `fixtures/` has the three definitions, the baseline profile (plus a schema-conformity profile used by rows 5, 7 and 21), the baseline trust policy with the public keys of `issuer-a` and `issuer-b` (`@key:` placeholders), the baseline report, a baseline request carrying the subject, and `fixtures/README.md` with the keys (`issuer-a`, `issuer-b`, `issuer-x`, `forger`), subject and times. `test_fixture_world_uses_example_names_only` finds only `.example` hosts apart from the VC context, the OFF namespace and QUDT; `test_baseline_fixtures` checks the baseline values.
- ✅ AC-2: the definitions use only the generic members of §7.1 (no `requiredDetails`, no `dependencies`); no case has `requiresDomainSupport` (`test_no_case_requires_domain_support`, `test_definitions_need_only_the_generic_checks`). A run with the fake adapter declaring `genericSupport: case-declared` and no plug-ins skips nothing.

**Cases**
- ✅ AC-3: `cases/core-evaluator/` contains exactly the 29 ids of the table, all `active`; status, result, outcomes, required exclusions and accepted traces match the table (`test_core_evaluator_has_exactly_the_29_cases`, `test_expected_result_matches_the_table`, `test_conflict_and_pass_traces`, `test_error_cases_name_their_evaluation_error`).
- ✅ AC-4: every case's first `specRefs` entry is section 15.1 with the exact row text, followed by at least one deciding section; every description has one to three sentences and names at least one of its deciding sections (`test_spec_refs_and_description`).
- ✅ AC-5: every request has `evaluatedAt` `2026-06-15T12:00:00Z` (`test_request_evaluated_at`).
- ✅ AC-6: `supportedDefinitions` covers every definition of the pinned profile and both baseline definitions; case 19 omits exactly `completeness` (`test_supported_definitions_cover_the_profile`).
- ✅ AC-7: `expected` of 17a equals case 10, of 17b equals case 2; 17a's `reportResources` are case 10's reversed, 17b's are case 2's twice while the index lists the report once (`test_row_17_cases_expect_exactly_their_base`, `test_row_17_requests_differ_only_in_report_order_or_duplication`).
- ✅ AC-8: every requirement result requires exactly the outcome reason of §11 (PASS → PREDICATE_SATISFIED, FAIL → PREDICATE_VIOLATED, CONFLICT → CONFLICTING_EVIDENCE, UNKNOWN → NO_ADMISSIBLE_EVIDENCE, case 19 UNSUPPORTED_DEFINITION); cases 5, 21a, 21b and 24 require the record in `excludedTrace` with EXECUTION_ERROR, INAPPLICABLE, NOT_EXECUTED and EXECUTION_ERROR.
- ✅ AC-9: cases 7 and 13 have an empty `excludedTrace`; case 8 has `mustNotInclude: ["CONFLICTING_EVIDENCE"]` (`test_no_exclusion_required_and_no_conflict`).

**Coverage**
- ✅ AC-10: `CORE_ROWS` in `tests/test_core_evaluator_cases.py` lists the 25 core row texts; `test_every_core_row_has_an_active_case` passes and names missing rows; `test_row_coverage_names_a_row_without_a_case` shows that a row whose only case is disputed is reported as missing.

**Codes**
- ✅ AC-11: `schema/case.schema.json` and `docs/case-format.md` list REPORT_UNAVAILABLE, COVERAGE_NOT_ALLOWED and UNSPECIFIED (33 codes; `test_schema_codes_are_the_core_code_list`, `test_codes_added_by_the_specification_are_core_codes`).
- ✅ AC-12: UNSPECIFIED under `mustInclude` of a requirement's reasons, a verifier's reasons or a validator error entry is a `code-unspecified` finding; under `mustNotInclude` it is allowed. Checked by hand through the CLI as well: exit `1` with `code-unspecified: UNSPECIFIED must not be listed under mustInclude …`.

**Suite**
- ✅ AC-13: on a fresh clone of the branch, `off-conformance check` passes before `generate`, `generate` exits `0`, `check` passes again and the working tree stays clean. `git ls-files` contains no `.jwt`, `.jws` or `TEST-ONLY-*` file; `check` reports no `committed-jws` or `committed-private-jwk`. (This found B-1.)
- ✅ AC-14: `off-conformance run` with the fake adapter answering the expected results: 29 passed, exit `0` (`test_all_cases_pass_with_the_fake_adapter`, and by hand). Negative control: the fake adapter answering FIT for `evaluator-conflict-001` fails exactly that case with `result must be "NOT_ASSESSABLE"; got "FIT"`, exit `1`.
- ✅ AC-15: the pull request body has the table of all 29 cases; all checks of `.factory/setup.json` are green (ruff format, ruff check, mypy strict, pytest with 98.9 % coverage, actionlint, `off-conformance check`).

## Edge Cases
- ✅ EC-1: no case needed a `disputed` status: every outcome is decided by the text (see the deciding sections per case). No question was needed in the issue.
- ✅ EC-2: no row needed a code #26 does not assign. Row 7 requires no code because §10.3 names none for a different definition.
- ✅ EC-3: case 18 expects one `excludedTrace` entry for `https://issuer-a.example/reports/equivocal` with REPORT_ID_EQUIVOCATION and no assertion; `test_equivocating_reports_share_issuer_and_id` checks that the two variants are validly signed by issuer-a with the same id and different payloads.
- ✅ EC-4: case 17b lists the same ArtifactRef twice in `reportResources`; the index lists it once.
- ✅ EC-5: case 13's evidence `href` is `https://evidence.example/private/…` (reserved name, never resolves).
- ✅ EC-6: cases 23a and 23b declare E1 in the request; the profile or policy uses E1 semantics (`allowedCoverage` with `sampled`) and lists E1 in `requiredExtensions`; the expected error is UNSUPPORTED_EXTENSION.

## Bugs
- **B-1 (High, fixed):** the readable report credentials (`reports/*.credential.json`) of the cases were not committed, because the root `.gitignore` entry `reports/` (runner output) matched every directory named `reports`. Steps: clone the branch, run `off-conformance check`. Expected: no findings. Actual: 34 `generated-missing` findings. Fix: the entry is anchored to the repository root (`/reports/`); `test_committed_outputs_are_not_git_ignored` asks git whether any committed output of a case is ignored (it fails without the fix).

## Security
- No findings. No JWS and no private key is committed (`git ls-files`, `check`'s guard); keys are name-derived and generated at run time. All names are reserved `.example` domains; no tooling accesses the network. The new rule only reads `case.json`.

## Automated Tests
- Unit and suite tests: `tests/test_core_evaluator_cases.py` (139 tests: table, row coverage, reason mapping, inputs, fixture world incl. signature verification of every generated report, git-ignore guard, fake adapter run), three new invalid examples for `code-unspecified` and two code-list tests in `tests/test_check_rules.py`.
- Full suite: 803 passed, coverage 98.9 %. No E2E framework (no UI).
