# Design: PROJ-10 Time, Matching, Admission and Inventory Cases

**Spec:** [spec.md](spec.md)

## A) Components
```
fixtures/
+-- definitions/completeness-nulls-1.json   NEW: completeness with an optional boolean countNulls
+-- README.md                               the new definition and a "PROJ-10" section

cases/core-evaluator/<id>/                  42 new cases next to the 29 of PROJ-6
+-- src/manifest.json                       the baseline manifest of evaluator-threshold-pass-001,
|                                           changed only where the case needs it
+-- src/case.json                           title, description (rule and why), specRefs,
|                                           status (disputed + issue for C6, E6, E8), inputs, expected
+-- src/request.json                        every case: its own request id, otherwise the baseline
|                                           request unless the case changes it
+-- src/profile.json, src/trust-policy.json, src/*.credential.json   only what the case changes
+-- case.json, artifacts.json, readable outputs, .gitignore          generated, committed
+-- reports/*.jwt, copies of shared fixtures                         generated, git-ignored

tests/
+-- proj10_rules.json                       the committed rule list: one entry per table row
|                                           (row, rule, deciding section, case)
+-- test_proj10_cases.py                    the guarantees of this feature (AC-1 to AC-9, AC-11)
+-- test_core_evaluator_cases.py            PROJ-6 tests limited to their 29 ids; the suite-wide
                                            checks (signatures, fake adapter run) count all 71
```

## B) Data Model
**Baseline.** The PROJ-6 case `evaluator-threshold-pass-001`: baseline request, profile
`height-completeness`, policy `baseline`, report `https://issuer-a.example/reports/baseline`
(record `height-completeness`, 0.987), supported `completeness/1` and `schema-conformity/1`.
Expected: `completed`, FIT, `completeness` PASS, accepted trace the baseline record with PASS.

**Identities.** Like PROJ-6, an artifact whose bytes change gets its own id: every case has its
own request id (`https://evaluator.example/requests/<case id without evaluator- and -001>`); a
changed profile, policy or report gets an id named after the case. A changed report also renames
its assessment `id` (`…/runs/<name>`). These renames are not counted as a "change" by the
one-place test.

**Changes per case** (what the one-place test compares; "report" means the credential source
before signing):

| Case | Changed place |
|---|---|
| A1 | report `validFrom` = 2026-06-15T12:00:00Z |
| A2 | report `validFrom` = 2026-06-15T12:00:01Z |
| A3 | report `validUntil` = 2026-06-15T12:00:01Z |
| A4 | report assessment `endedAt` = 2026-05-16T11:59:59Z (`startedAt` one hour earlier, so the body stays ordered) |
| A5 | report body `issuedAt` = 2026-06-15T12:00:01Z |
| A6 | report body `startedAt` = 2026-06-10T09:30:00Z (after `endedAt` 09:00) |
| B1 | new definition; policy allows it for issuer-a; profile requirement and record use it with the same two members in a different order; supported |
| B2 | as B1, but the requirement omits `countNulls` and the record states `false` |
| B3 | record value unit PERCENT |
| B4 | record value `{"type": "integer", "value": "1"}` |
| B5 | record value `"1.5"` |
| B6 | record `kind` test with `result` `earl:passed` (no `executionStatus`, no `value`) |
| B7 | profile, policy, record and supported definitions use `completeness-detailed/1` (with `requiredDetails`); the record has no `details` |
| B8 | record value `"0.98"`, condition expected `"0.980"` |
| B9 | record value `"0.97999999999999999999"` |
| B10 | profile gains requirement `width-completeness` (attribute width); the record measures `depth` (record id `depth-completeness`) |
| B11 | requirement parameters `{"attribute": 5}`; `completeness/1` removed from supported |
| C1 | policy: issuer-a's `allowedDefinitions` without `completeness/1` |
| C2 | policy `allowedMethods` [`roads-quality/2`] |
| C3 | as C2, plus profile `evidence.allowedMethods` [`roads-quality/1`] |
| C4 | profile `evidence.maxAssessmentAgeSeconds` 259200 (the baseline assessment ended 5 days 3 hours before) |
| C5 | profile `evidence.allowedCoverage` [] |
| C6 | profile `evidence.allowedIssuers` [issuer-b] |
| C7 | two more reports: issuer-b 0.99 (`…issuer-b.example/reports/high`) and issuer-a 0.95 (`…/reports/low`) |
| C8 | one more report: issuer-a 0.95, assessment ended 2026-06-01T09:00:00Z (`…/reports/older`) |
| C9 | one more report: issuer-b 0.99 (`…/reports/high`) |
| D1 | the reports of C7 in the order low, high, baseline |
| D2 | one more report: the baseline credential with value 0.95, same credential `id`, signed by `forger` under issuer-a's `kid` (`…/reports/baseline-forged.jwt`) |
| D3 | one more report: the baseline credential signed with the header members in the order `kid`, `alg`, `typ`, `cty` (`header-bytes`, `…/reports/baseline-reordered-header.jwt`) |
| D4 | the report is built but not listed in the artifact index (`index: false`) |
| D5 | the request pins the report with the illustrative digest of "report digest mismatch" |
| D6 | `reportResources` [] (the baseline report stays in the index, unpinned) |
| E1 | the profile is not listed in the index (`index: false`) |
| E2 | the request pins the profile with the illustrative digest of "profile digest mismatch" |
| E3 | profile gains a second requirement with id `completeness` (attribute width) |
| E4 | the policy is not listed in the index; `authorizedTrustPolicies` omitted, so the request's policy is authorized by default (adapter protocol §4) |
| E5 | policy `trustedIssuers` [] |
| E6 | `authorizedTrustPolicies` lists `policies.example/roads/full` (indexed), the request pins the baseline policy |
| E7 | request `evaluatedAt` `2026-06-15 12:00` |
| E8 | request `purpose` `https://purposes.example/road-width-model` |
| E9 | requirement parameters `{"attribute": 5}` |
| E10 | condition expected unit PERCENT |

**Expected results** follow PROJ-6: exact outcome, accepted trace exact, one outcome reason,
required exclusions only. Record-level exclusions name the credential `id` and the assertion;
report-level exclusions of an authenticated report (A2, A5) name the credential `id` without an
assertion; unauthenticated reports (A6, D2, D4, D5) are named by their `reportResources` id.
Error cases (E1–E10) carry `errors.mustInclude` with the code and no `requirementResults`, like
PROJ-6 rows 20 and 23 (§11: error responses may have an empty array).

## C) Technical Decisions
- **B1 member order lives in the profile.** A signed payload is always JCS (generator §5), so a
  record's member order cannot survive signing. B1's requirement therefore states
  `{"countNulls": false, "attribute": "height"}` and the record (JCS) `{"attribute": "height",
  "countNulls": false}`: the same two members in the other order, compared by JCS equality.
- **Missing pins are built, not invented.** D4, E1 and E4 build the artifact with `index: false`
  so the request pins its real digest and only the index entry is missing; D5 and E2 pin a
  literal illustrative digest (fixtures README convention) while the index has the real bytes.
- **E4 omits `authorizedTrustPolicies`.** An input of `case.json` must resolve in the index
  (`artifact-ref-unresolved`); the protocol's default (the request's policy is authorized)
  keeps the policy "pinned and authorized" without an index entry.
- **The one-place test compares a normalized "world"** per case (request, profile, policy,
  each report's credential source and signing parameters, index flags, supported and authorized
  ids) against the baseline after renaming the case's own ids to the baseline ids, and requires
  the set of changed JSON paths to equal the declared set.
- **The rule list** is `tests/proj10_rules.json`: one entry per table row with the rule, the
  deciding section and the case; a rule counts as covered when the case exists, is not
  withdrawn and names the section in `specRefs`. The test reports every uncovered row.
- **The disputed cases** carry `issue` off-specification#35 and the proposed code; the fake
  adapter run counts them as `disputedPassed`.
- **No new tooling.** Everything uses existing generator features (`index`, `header-bytes`,
  `forger` key, literal digests).

## D) Dependencies
- No new packages

## E) Backend Needed?
No. Files in the repository and tests only.

## F) Operations
- **New dependencies → health check:** none
- **New state → `state`:** none
- **New secrets (names only):** none
- **Feature flag:** none

## Decision Log
- **Decision:** B1's non-sorted member order is in the requirement, the record is JCS | **Alternative:** a literal `payload-bytes` record | **Trade-off:** keeps the readable committed credential and resolved digests; the spec's sides are swapped, same rule (2026-12-04)
- **Decision:** D4/E1/E4 build the artifact with `index: false` | **Alternative:** a literal digest of nothing | **Trade-off:** the request is byte-identical to the baseline apart from its id, so the only change is the missing index entry (2026-12-04)
- **Decision:** case-specific copies for shared variants (C2/C3 policy, B1/B2 policy, C7/D1 reports) | **Alternative:** new shared fixtures | **Trade-off:** small duplication, guarded by tests; the spec allows only one new fixture (2026-12-04)
