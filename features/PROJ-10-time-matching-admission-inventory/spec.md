# PROJ-10: Time, Matching, Admission and Inventory Cases

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-3, PROJ-4, PROJ-5: case format, generator (signing, header and payload operations, forged variants), runner.
- PROJ-6: the fixture world, the baseline request, profile, policy, report and the evaluator conventions (supported definitions, `excl.`/`acc.` expectations, report naming in traces); PROJ-14: the full definition (with `requiredDetails`).
- Specification: §4.1–§4.3, §5.2, §5.3, §6.1–§6.3, §7.1, §8.2, §9, §10.1–§10.5, §11.
- [off-specification#35](https://github.com/open-fitness-framework/off-specification/issues/35): the codes of three situations (cases E8, E6 and C6) are not stated; those cases are `disputed` until the specification decides.

## User Stories
- As an **implementer of an OFF evaluator** I want the boundary values, cross-object rules and inventory situations that Section 15.1 does not list, so that my evaluator agrees with the specification beyond its example rows.
- As **off-core** I want these cases to run through my adapter's `evaluate`, so that differences in time handling, matching, admission and input checks surface as failing cases.
- As a **reviewer** I want every case to change the PROJ-6 baseline in one described place and to name the deciding section, so that a failure points to one rule.

## Out of Scope
- The §15.1 rows already covered by PROJ-6 (one case per row); PROJ-10 adds boundaries and variants only.
- "Every input report accounted for" (§11): whether the decision itself must account for every report is open ([off-specification#25](https://github.com/open-fitness-framework/off-specification/issues/25)), and the case format has no accounting.
- The exception of §10.3 (a record that exactly matches another requirement is not listed with PARAMETERS_MISMATCH): the case format lists exclusions that must appear, not ones that must not; only the positive form is covered (B10).
- Extensions E1–E5, Appendix A and the guides (PROJ-11), resource limits (implementation-defined, §13).
- A credential without `validUntil` evaluated after the baseline's `validUntil`: every request uses the fixed `evaluatedAt` of the fixture world, at which the baseline assessment would also be stale.

## New Fixtures
- **Definition with an optional parameter:** a measurement like `completeness-1` (decimal, UNITLESS, range 0–1) whose `parameterSchema` has the required `attribute` and an optional boolean `countNulls`; used by B1 and B2 with a case-specific profile and policy that allow it.
- Everything else is a case-specific change of the PROJ-6 baseline (request, profile, policy, report bodies and credentials).

## Cases

All cases are `core-evaluator`, `extensions` `[]`, status `active` unless marked **disputed**. Conventions of PROJ-6: every case lists the definitions it uses in `inputs.supportedDefinitions` (except where support is the point), requirement reasons follow the outcome (PASS → PREDICATE_SATISFIED, FAIL → PREDICATE_VIOLATED, CONFLICT → CONFLICTING_EVIDENCE, UNKNOWN → NO_ADMISSIBLE_EVIDENCE or UNSUPPORTED_DEFINITION), "acc." is the exact accepted trace, "excl." lists exclusions that must appear. An authenticated report is named by its credential `id`; a report that is not authenticated (signature, issuer, digest, unavailable, or a structurally invalid payload, §10.2) by its `reportResources` id (`….jwt`). The baseline expectation is: `completed`, FIT; `completeness` PASS; acc. the baseline record with PASS.

### A. Time boundaries (§6.1, §6.2, §10.2, §5.3)

| # | Case id | Change against the baseline | Expected |
|---|---|---|---|
| A1 | `evaluator-valid-from-equals-001` | Credential `validFrom` equal to `evaluatedAt` | Baseline expectation (`validFrom` is inclusive) |
| A2 | `evaluator-not-yet-valid-001` | `validFrom` one second after `evaluatedAt` | NOT_ASSESSABLE; UNKNOWN; excl. the report, NOT_YET_VALID |
| A3 | `evaluator-before-valid-until-001` | `validUntil` one second after `evaluatedAt` | Baseline expectation |
| A4 | `evaluator-age-over-maximum-001` | Assessment ended 2592001 s (maximum + 1) before `evaluatedAt` | NOT_ASSESSABLE; UNKNOWN; excl. the record, STALE_ASSESSMENT |
| A5 | `evaluator-issued-after-evaluated-001` | Body `issuedAt` one second after `evaluatedAt` (`validFrom` unchanged) | NOT_ASSESSABLE; UNKNOWN; excl. the report, INVALID_TIME |
| A6 | `evaluator-body-time-order-001` | Body `startedAt` after `endedAt` (§6.2 rule of the body, off-specification#33) | NOT_ASSESSABLE; UNKNOWN; excl. the report by its `reportResources` id, INVALID_TIME |

### B. Matching and record checks (§4.1, §4.2, §5.2, §7.1, §10.3)

| # | Case id | Change against the baseline | Expected |
|---|---|---|---|
| B1 | `evaluator-parameters-member-order-001` | Definition with optional parameter; requirement `{"attribute": "height", "countNulls": false}`, record the same members in the other order | FIT; PASS; acc. the record (JCS equality) |
| B2 | `evaluator-parameters-omitted-vs-explicit-001` | Definition with optional parameter; requirement `{"attribute": "height"}`, record `{"attribute": "height", "countNulls": false}` | NOT_ASSESSABLE; UNKNOWN; excl. the record, PARAMETERS_MISMATCH |
| B3 | `evaluator-record-unit-mismatch-001` | Record value unit `http://qudt.org/vocab/unit/PERCENT` | NOT_ASSESSABLE; UNKNOWN; excl. the record, UNIT_MISMATCH |
| B4 | `evaluator-record-value-type-001` | Record value of type `integer` (`"1"`, UNITLESS) | NOT_ASSESSABLE; UNKNOWN; excl. the record, INVALID_VALUE |
| B5 | `evaluator-record-out-of-range-001` | Record value `"1.5"` (range 0–1) | NOT_ASSESSABLE; UNKNOWN; excl. the record, INVALID_VALUE |
| B6 | `evaluator-record-kind-mismatch-001` | The record is a test (`earl:passed`) for the measurement definition | NOT_ASSESSABLE; UNKNOWN; excl. the record, INVALID_VALUE |
| B7 | `evaluator-required-details-missing-001` | Profile and policy use the PROJ-14 full definition (with `requiredDetails`); the record has no `details` | NOT_ASSESSABLE; UNKNOWN; excl. the record, INVALID_VALUE |
| B8 | `evaluator-trailing-zeros-001` | Record value `"0.98"`, condition `gte "0.980"` | FIT; PASS; acc. the record |
| B9 | `evaluator-exact-arithmetic-001` | Record value `"0.97999999999999999999"`, condition `gte "0.98"` | NOT_FIT; FAIL; acc. the record with FAIL |
| B10 | `evaluator-parameters-mismatch-two-requirements-001` | Two requirements (`attribute` `height` and `width`); the only record has `depth` | NOT_ASSESSABLE; both UNKNOWN; excl. the record under each requirement, PARAMETERS_MISMATCH |
| B11 | `evaluator-unsupported-definition-invalid-parameters-001` | Requirement parameters `{"attribute": 5}` (violate `parameterSchema`); the definition is not in `supportedDefinitions` | `completed`, NOT_ASSESSABLE; UNKNOWN, UNSUPPORTED_DEFINITION (the profile is invalid only for a supported definition, §5.2) |

### C. Admission (§5.3, §8.2, §10.3, §10.4)

| # | Case id | Change against the baseline | Expected |
|---|---|---|---|
| C1 | `evaluator-unauthorized-definition-001` | Policy: `issuer-a` without `completeness-1` in `allowedDefinitions` | NOT_ASSESSABLE; UNKNOWN; excl. the record, UNAUTHORIZED_DEFINITION |
| C2 | `evaluator-method-not-allowed-001` | Policy `allowedMethods` with another method | NOT_ASSESSABLE; UNKNOWN; excl. the record, METHOD_NOT_ALLOWED |
| C3 | `evaluator-method-intersection-empty-001` | Profile `allowedMethods` the report's method, policy `allowedMethods` another method | NOT_ASSESSABLE; UNKNOWN; excl. the record, METHOD_NOT_ALLOWED |
| C4 | `evaluator-profile-max-age-smaller-001` | Profile `maxAssessmentAgeSeconds` 259200 (3 days); the assessment ended about 5 days before `evaluatedAt`; policy 30 days | NOT_ASSESSABLE; UNKNOWN; excl. the record, STALE_ASSESSMENT |
| C5 | `evaluator-coverage-empty-set-001` | Profile `allowedCoverage` `[]` | NOT_ASSESSABLE; UNKNOWN; excl. the record, COVERAGE_NOT_ALLOWED |
| C6 | `evaluator-profile-allowed-issuers-001` (**disputed**, #35) | Profile `allowedIssuers` `["https://issuer-b.example"]`; the report is from issuer-a | NOT_ASSESSABLE; UNKNOWN; excl. the record, UNTRUSTED_ISSUER |
| C7 | `evaluator-no-majority-vote-001` | Three reports: issuer-a 0.987, issuer-b 0.99, a second issuer-a report (new id) 0.95 | NOT_ASSESSABLE; CONFLICT; acc. all three records |
| C8 | `evaluator-no-newest-wins-001` | Two issuer-a reports with different ids: an older assessment 0.95, a newer one 0.987, no `corrects` | NOT_ASSESSABLE; CONFLICT; acc. both records |
| C9 | `evaluator-two-satisfying-values-001` | issuer-a 0.987 and issuer-b 0.99 | FIT; PASS, must not include CONFLICTING_EVIDENCE; acc. both records with PASS |

### D. Report inventory (§10.1, §10.2, §11)

| # | Case id | Change against the baseline | Expected |
|---|---|---|---|
| D1 | `evaluator-report-order-three-001` | The reports of C7 in another order | Exactly the expected of C7 |
| D2 | `evaluator-forged-same-id-001` | The baseline report, plus a 0.95 variant with the **same** credential `id` signed by `forger` | FIT; PASS; acc. the baseline record; excl. the forged report by its `reportResources` id, INVALID_SIGNATURE |
| D3 | `evaluator-same-payload-two-jws-001` | The baseline payload as two JWS that differ only in the protected header's member order | FIT; PASS; acc. exactly one entry (the baseline record) |
| D4 | `evaluator-report-unavailable-001` | The only report pinned by the request is not in the index | NOT_ASSESSABLE; UNKNOWN; excl. the report by its `reportResources` id, REPORT_UNAVAILABLE |
| D5 | `evaluator-report-digest-mismatch-001` (**withdrawn**) | The request pins the report with a digest other than its bytes' | NOT_ASSESSABLE; UNKNOWN; excl. the report by its `reportResources` id, DIGEST_MISMATCH |
| D6 | `evaluator-no-reports-001` | `reportResources` `[]` | NOT_ASSESSABLE; UNKNOWN, NO_ADMISSIBLE_EVIDENCE; acc. empty |

### E. Evaluation errors (§10.1)

All expect `error`, `result` null and the listed code in `errors`.

| # | Case id | Change against the baseline | Code |
|---|---|---|---|
| E1 | `evaluator-profile-unavailable-001` | The pinned profile is not in the index | INVALID_PROFILE |
| E2 | `evaluator-profile-digest-mismatch-001` | The request pins the profile with a digest other than its bytes' | INVALID_PROFILE |
| E3 | `evaluator-invalid-profile-001` | A second requirement with the same `id` | INVALID_PROFILE |
| E4 | `evaluator-policy-unavailable-001` | The pinned (and authorized) policy is not in the index | POLICY_UNAVAILABLE |
| E5 | `evaluator-invalid-policy-001` | Policy `trustedIssuers` `[]` | POLICY_UNAVAILABLE |
| E6 | `evaluator-policy-not-authorized-001` (**disputed**, #35) | `authorizedTrustPolicies` lists another policy than the request pins | POLICY_UNAVAILABLE |
| E7 | `evaluator-invalid-request-001` | Request `evaluatedAt` `2026-06-15 12:00` | INVALID_REQUEST |
| E8 | `evaluator-purpose-mismatch-001` (**disputed**, #35) | Request `purpose` differs from the profile's `purpose.id` | INVALID_REQUEST |
| E9 | `evaluator-requirement-parameters-schema-001` | Requirement parameters `{"attribute": 5}`; the definition is supported | INVALID_PROFILE |
| E10 | `evaluator-expected-unit-mismatch-001` | Condition `expected` unit `http://qudt.org/vocab/unit/PERCENT`; the definition is supported (unit UNITLESS) | INVALID_PROFILE |

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given `cases/core-evaluator/`, then it contains the 42 cases of the tables in addition to the 29 PROJ-6 cases, each with the listed id, status (`disputed` for C6, E6 and E8, `withdrawn` for D5, otherwise `active`) and expected result.
- [ ] AC-2: Given any case, then `specRefs` names the deciding sections, and `description` states the rule and why the result follows in one or two sentences; the disputed cases name off-specification#35.
- [ ] AC-3: Given every case, then its inputs differ from the PROJ-6 baseline case in exactly the described place (checked by a test on the parsed values; reports and credentials compared before signing).
- [ ] AC-4: Given every case, then `requirementResults` covers every requirement of its profile with outcome and reasons following the outcome, and `excludedTrace` entries name reports as described (credential `id` when authenticated, `reportResources` id otherwise).
- [ ] AC-5: Given D1, then its expected equals that of C7, and its `reportResources` are a permutation of C7's.
- [ ] AC-6: Given D2, then both JWS carry the same credential `id` and only the baseline one verifies with issuer-a's key; given D3, then both JWS decode to the same payload and differ in their bytes.
- [ ] AC-7: Given the time cases A1–A6 and C4, then a test checks each boundary against `evaluatedAt` `2026-06-15T12:00:00Z` (equal, one second before or after, maximum + 1).

**Fixtures**
- [ ] AC-8: Given `fixtures/`, then it contains the definition with the optional parameter, documented in `fixtures/README.md`, with `.example` names only.

**Coverage**
- [ ] AC-9: Given a committed list of the rules covered by this feature (one entry per row of the tables, naming its section), when the test suite runs, then each rule appears in at least one case, and the test names any uncovered rule.

**Suite**
- [ ] AC-10: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`.
- [ ] AC-11: Given the fake adapter of PROJ-5 configured to return exactly the expected results, when `off-conformance run` runs on the suite, then every evaluator case passes (67 active, the 3 disputed reported as disputed, D5 reported as withdrawn) and every other case passes.
- [ ] AC-12: Given the factory's pull request, then its body contains a table of all 42 cases with id, change, expected result, status and deciding section, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: An implementation reports further exclusions (e.g. a report rejected before matching recorded under another requirement) → allowed and shown for information (PROJ-3).
- EC-2: D3 with an implementation that deduplicates JCS-equal payloads, or one that does not → both pass: the accepted trace is a set, and identical reports do not count as additional evidence (§10.1).
- EC-3: A6 with an implementation that still names the report by its credential `id` → the case fails: a structurally invalid payload fails authentication (§10.2 "verify … credential structure"), and an unauthenticated report is named by its `reportResources` id (§11).
- EC-4: An implementation adds an `X_` code to a reason set → allowed, as in every evaluator case.
- EC-5: off-specification#35 decides a different code → the disputed cases are corrected and set to `active` in a follow-up.

## Technical Requirements (optional)
- Expected results come from the specification text only; no implementation is run to obtain or check them.
- Every value is synthetic under `.example`; times are relative to the fixed `evaluatedAt` of the fixture world.

## Open Questions
- [ ] [off-specification#35](https://github.com/open-fitness-framework/off-specification/issues/35): codes for purpose mismatch, an unauthorized pinned policy and an issuer outside the profile's `allowedIssuers` (cases E8, E6, C6 are disputed until decided).

## Product Decisions
- Scope: boundaries and variants beyond the §15.1 rows in five groups (time, matching and record checks, admission, inventory, evaluation errors); report accounting (#25), the PARAMETERS_MISMATCH exception and extensions are out of scope (2026-12-04).
- The three situations whose codes the text does not state are raised as off-specification#35, and their cases are `disputed` with the codes proposed there (INVALID_REQUEST, POLICY_UNAVAILABLE, UNTRUSTED_ISSUER) until the specification decides (2026-12-04).
- A report whose payload is structurally invalid fails authentication (§10.2) and is named by its `reportResources` id (A6) (2026-12-04).
- A request pin whose index entry has other bytes is a DIGEST_MISMATCH (reports) or INVALID_PROFILE (profile), not a harness failure: pins inside the request are part of the evaluation (adapter protocol) (2026-12-04). Superseded for reports, see the revision below.
- New fixture: one definition with an optional parameter, so omitted vs explicit parameters and member order can be tested; everything else is a case-specific change of the baseline (2026-12-04).
- Revision after the first run against off-core (2026-12-04): D5 is withdrawn. The adapter protocol resolves a pin by `id` and digest (`docs/adapter-protocol.md` section 3), and `check` rejects an index entry whose bytes differ from its digest (PROJ-3 AC-28), so a pin with another digest is not found: REPORT_UNAVAILABLE. A resolver that fetches by URI and finds other bytes reports DIGEST_MISMATCH, which is also correct under §4.3, so the suite requires neither code for this situation. E2 stays: both readings give INVALID_PROFILE for the profile.
