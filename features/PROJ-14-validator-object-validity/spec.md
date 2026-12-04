# PROJ-14: Validator Cases: Object Validity per Type

**Status:** Planned
**Created:** 2026-12-03

## Dependencies
- PROJ-3, PROJ-4, PROJ-5: case format, generator, runner.
- PROJ-6: the shared fixture world (`fixtures/`); PROJ-8: the five carrier objects and the `core-validator` conventions this feature continues.
- Specification: §2.2, §4.1–§4.5, §5, §6.1–§6.4, §7.1, §8.1, §8.2, §9 and §11, with the code rule of [off-specification#31](https://github.com/open-fitness-framework/off-specification/issues/31): an object rejected under §4.1 or §4.2 is reported with INVALID_VALUE, or INVALID_TIME for a timestamp, a duration or the order of time fields. INVALID_PROFILE, INVALID_REQUEST and POLICY_UNAVAILABLE name failing evaluation inputs and are not expected here.
- The off-core adapter reports every violation without a spec reason code as INVALID_VALUE (off-core#77), as these cases expect.

## User Stories
- As an **implementer of an OFF validator** I want one case for every rule that decides whether a single profile, definition, policy, request, report body, credential or decision is valid, so that my implementation accepts exactly the objects the specification allows.
- As an **implementer of an OFF evaluator** I want the same cases to tell me which inputs I must reject before evaluating, so that I do not evaluate against a malformed profile or policy.
- As **off-core** I want these cases to run through my adapter's `validate`, so that gaps in my readers surface as failing cases.
- As a **reviewer** I want every case to change one valid carrier in exactly one place and to name the deciding section, so that a failure points to one rule.

## Out of Scope
- The rules of §4.1 and §4.2 already covered by PROJ-8 (strict JSON, typed value grammar, numbers in `parameters` and `details`, timestamps, durations, absolute and HTTPS URIs on the PROJ-8 carriers).
- Rules that need a second object: request `purpose` against the profile's `purpose.id`, request `requiredExtensions` against the profile's and policy's, `parameters` against a definition's `parameterSchema`, record values against a definition's type, unit and range, decision `decidedAt` against the request's `evaluatedAt`, one requirement result per profile requirement, `issuedAt` against `evaluatedAt`, trace report naming against `reportResources`, the decision `result` against the requirement outcomes (E3 can change the conjunction rule, and only the request says whether E3 applies). These are evaluator cases (PROJ-10).
- Objects that validly declare an extension, and extension members in a decision (allowed only when the pinned request declares the extension): future extension classes.
- The objects of Appendix A: PROJ-11.
- How an evaluator treats a defect (excluding a record or the whole report, which code it records): evaluator cases (PROJ-6, PROJ-10).
- Rules the text does not decide: a boolean JSON Schema as `parameterSchema`, a `range` with `minimum` greater than `maximum`, members of a JWK beyond `kty`, `crv`, `x`, `y` and `d`.
- Resource limits (implementation-defined, §13); JWS-level defects (PROJ-7).

## Carrier Objects
Every invalid case starts from one valid carrier and changes it in exactly one place. The carriers are part of the shared fixture world:
- **PROJ-8 carriers:** the baseline profile, report body, trust policy, request and credential.
- **Definitions:** `definitions/completeness-1.json` (measurement, `decimal`) and `definitions/schema-conformity-1.json` (test).
- **Decisions (new):** a completed FIT decision for the baseline request (one requirement result `completeness`, PASS, PREDICATE_SATISFIED, an `acceptedTrace` entry for the baseline report) and an `error` decision for the baseline request (`result` null, one error INVALID_PROFILE with a message). Both are written by hand from §11, not produced by an implementation; `decidedAt` equals the baseline `evaluatedAt`.
- **Full variants (new):** one valid object per type that uses every optional core member:
  - **profile:** `classification` and a requirement `evidence` object with `allowedIssuers`, `allowedMethods`, `maxAssessmentAgeSeconds`, `allowedCoverage` `["complete"]` and `evidenceAccess` `summary`;
  - **definition:** a measurement with `requiredDetails`, `dependencies` and `dimension`;
  - **policy:** `allowedMethods` and `allowedCoverage` in addition to the baseline's maximum age and `evidenceAccess`;
  - **report body:**
    - `configuration`, `corrects`;
    - a measurement record with `assertedBy` and `details` that references an evidence item;
    - a test record `earl:cantTell` with reason EXECUTION_ERROR;
    - a measurement record `inconclusive` without a value;
    - an evidence item with `description`;
  - **decision:** completed NOT_ASSESSABLE, an UNKNOWN requirement result with NO_ADMISSIBLE_EVIDENCE and an additional `X_` code, an `excludedTrace` entry without `assertion` and with UNTRUSTED_ISSUER, and a nonempty `limitations` array.

## Cases

All cases are `core-validator`, status `active`, `extensions` `[]`, `specRefs` naming the deciding sections. Invalid cases expect `valid: false` with exactly one `mustInclude` entry, INVALID_VALUE unless INVALID_TIME is listed. **Pointer rule:** the entry has the pointer of the member or value the case changed; it has no pointer (marked "–") when the defect is a missing member, a duplicate, a relation between two values, or a value whose defect the specification does not locate. "Carrier" names the object the case changes; `full` means the full variant of that type.

### A. Valid objects

| # | Case id | Type | Object |
|---|---|---|---|
| A1 | `validator-carrier-definition-measurement-001` | AssertionDefinition | Carrier `completeness-1` |
| A2 | `validator-carrier-definition-test-001` | AssertionDefinition | Carrier `schema-conformity-1` |
| A3 | `validator-carrier-decision-fit-001` | FitnessDecision | Completed FIT carrier |
| A4 | `validator-carrier-decision-error-001` | FitnessDecision | Error carrier |
| A5 | `validator-full-profile-001` | FitnessProfile | Full profile |
| A6 | `validator-full-definition-001` | AssertionDefinition | Full definition |
| A7 | `validator-full-policy-001` | TrustPolicy | Full policy |
| A8 | `validator-full-report-001` | FitnessReport | Full report body |
| A9 | `validator-full-decision-001` | FitnessDecision | Full decision |
| A10 | `validator-profile-empty-allowed-coverage-001` | FitnessProfile | Full profile with `allowedCoverage` `[]` (optional array without a nonempty rule, §5.3) |
| A11 | `validator-request-repeated-report-resource-001` | EvaluationRequest | The baseline report resource twice with the same id and digest (§9) |
| A12 | `validator-request-no-reports-001` | EvaluationRequest | `reportResources` `[]` (§9) |
| A13 | `validator-report-manual-no-tools-001` | FitnessReport | `mode` `earl:manual`, `tools` `[]` (§6.2) |
| A14 | `validator-report-no-started-at-001` | FitnessReport | Without `startedAt` (§6.2) |
| A15 | `validator-credential-no-valid-until-001` | FitnessReportCredential | Without `validUntil` (§6.1) |

### B. Members, versions and extension declarations (§4.1, §2.2)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| B1 | `validator-unknown-member-profile-001` | profile | Top-level member `note` | `/note` |
| B2 | `validator-unknown-member-definition-001` | definition (measurement) | Top-level member `note` | `/note` |
| B3 | `validator-unknown-member-policy-001` | policy | Top-level member `note` | `/note` |
| B4 | `validator-unknown-member-request-001` | request | Top-level member `note` | `/note` |
| B5 | `validator-unknown-member-report-001` | report body | Top-level member `note` | `/note` |
| B6 | `validator-unknown-member-credential-001` | credential | `proof` member (§8.1) | `/proof` |
| B7 | `validator-unknown-member-decision-001` | decision (FIT) | Top-level member `note` | `/note` |
| B8 | `validator-unknown-member-nested-001` | profile | Member `weight` in the requirement | `/requirements/0/weight` |
| B9 | `validator-missing-member-profile-001` | profile | Without `purpose` | – |
| B10 | `validator-missing-member-definition-001` | definition (measurement) | Without `indeterminateCases` | – |
| B11 | `validator-missing-member-policy-001` | policy | Without `trustedIssuers` | – |
| B12 | `validator-missing-member-request-001` | request | Without `evaluatedAt` | – |
| B13 | `validator-missing-member-report-001` | report body | Without `coverage` | – |
| B14 | `validator-missing-member-credential-001` | credential | Without `validFrom` | – |
| B15 | `validator-missing-member-decision-001` | decision (FIT) | Without `limitations` | – |
| B16 | `validator-spec-version-001` | profile | `specVersion` `0.2-draft` | `/specVersion` |
| B17 | `validator-type-value-001` | profile | `type` `TrustPolicy`, validated as FitnessProfile | `/type` |
| B18 | `validator-required-extensions-empty-001` | profile | `requiredExtensions` `[]` | `/requiredExtensions` |
| B19 | `validator-required-extensions-duplicate-001` | profile | `requiredExtensions` with the E3 URI twice | – |
| B20 | `validator-undeclared-extension-profile-001` | profile | E3 `acceptance` without declaring E3 | `/acceptance` |
| B21 | `validator-undeclared-extension-report-001` | report body | E1 sampled `coverage` without declaring E1 | – |
| B22 | `validator-undeclared-extension-policy-001` | policy | E4 `allowNoCredentialStatus` without declaring E4 | `/allowNoCredentialStatus` |
| B23 | `validator-undeclared-extension-credential-001` | credential | E4 `credentialStatus` while the report body does not declare E4 | `/credentialStatus` |
| B24 | `validator-undeclared-extension-request-001` | request | E5 `verificationResources` without declaring E5 | `/verificationResources` |
| B25 | `validator-local-id-pattern-001` | profile | Requirement `id` `1-completeness` | `/requirements/0/id` |

### C. Profiles (§5)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| C1 | `validator-profile-no-requirements-001` | profile | `requirements` `[]` | `/requirements` |
| C2 | `validator-profile-duplicate-requirement-id-001` | profile | A second requirement with the same `id` | – |
| C3 | `validator-profile-missing-condition-001` | profile | Requirement without `condition` | – |
| C4 | `validator-profile-operator-token-001` | profile | `operator` `ge` | `/requirements/0/condition/operator` |
| C5 | `validator-profile-operator-type-001` | profile | `gte` with a `boolean` expected value | – |
| C6 | `validator-profile-allowed-issuers-empty-001` | full | `allowedIssuers` `[]` | the array |
| C7 | `validator-profile-allowed-issuer-http-001` | full | An `allowedIssuers` entry with `http:` | the entry |
| C8 | `validator-profile-sampled-coverage-001` | full | `allowedCoverage` `["sampled"]` without declaring E1 | the entry |
| C9 | `validator-profile-retrievable-access-001` | full | `evidenceAccess` `retrievable` without declaring E2 | the value |
| C10 | `validator-profile-evidence-access-token-001` | full | `evidenceAccess` `full` | the value |
| C11 | `validator-profile-classification-fraction-001` | full | A number `1.5` in `classification` | the number |

### D. Assertion definitions (§7.1)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| D1 | `validator-definition-kind-001` | measurement | `kind` `metric` | `/kind` |
| D2 | `validator-definition-value-type-missing-001` | measurement | Without `valueType` | – |
| D3 | `validator-definition-value-type-token-001` | measurement | `valueType` `float` | `/valueType` |
| D4 | `validator-definition-test-value-type-001` | test | `valueType` `boolean` | `/valueType` |
| D5 | `validator-definition-unit-missing-001` | measurement | `decimal` without `unit` | – |
| D6 | `validator-definition-test-unit-001` | test | A `unit` | `/unit` |
| D7 | `validator-definition-test-range-001` | test | A `range` | `/range` |
| D8 | `validator-definition-range-number-001` | measurement | `range.minimum` as the JSON number `0` | `/range/minimum` |
| D9 | `validator-definition-parameter-schema-type-001` | measurement | `parameterSchema` the string `"object"` | `/parameterSchema` |
| D10 | `validator-definition-parameter-schema-invalid-001` | measurement | `parameterSchema` violates the JSON Schema 2020-12 metaschema (`"type": 5`) | – |
| D11 | `validator-definition-indeterminate-cases-001` | measurement | `indeterminateCases` a string | `/indeterminateCases` |

### E. Trust policies (§8.2)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| E1 | `validator-policy-no-trusted-issuers-001` | policy | `trustedIssuers` `[]` | `/trustedIssuers` |
| E2 | `validator-policy-no-keys-001` | policy | `keys` `[]` | `/trustedIssuers/0/keys` |
| E3 | `validator-policy-no-allowed-definitions-001` | policy | `allowedDefinitions` `[]` | `/trustedIssuers/0/allowedDefinitions` |
| E4 | `validator-policy-algorithm-001` | policy | `algorithm` `ES384` | `/trustedIssuers/0/keys/0/algorithm` |
| E5 | `validator-policy-key-curve-001` | policy | `crv` `P-384` | `/trustedIssuers/0/keys/0/key/crv` |
| E6 | `validator-policy-key-private-001` | policy | The key has a private `d` member | `/trustedIssuers/0/keys/0/key/d` |
| E7 | `validator-policy-key-off-curve-001` | policy | `x`/`y` is not a point on P-256 | – |
| E8 | `validator-policy-http-key-id-001` | policy | Key `id` with `http:` | `/trustedIssuers/0/keys/0/id` |
| E9 | `validator-policy-allowed-issuers-001` | policy | `allowedIssuers` (profile only, §5.3) | `/allowedIssuers` |
| E10 | `validator-policy-allowed-methods-empty-001` | full | `allowedMethods` `[]` | `/allowedMethods` |

### F. Requests, references and bindings (§9, §4.3–§4.5)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| F1 | `validator-request-report-digest-conflict-001` | request | A second `reportResources` entry with the same id and another digest | – |
| F2 | `validator-digest-algorithm-001` | request | Profile digest `algorithm` `sha-512` | `/profile/digest/algorithm` |
| F3 | `validator-digest-uppercase-001` | request | Profile digest `value` in uppercase hex | `/profile/digest/value` |
| F4 | `validator-digest-length-001` | request | Profile digest `value` with 63 characters | `/profile/digest/value` |
| F5 | `validator-request-selection-scope-001` | request | E1 selection `scope` without declaring E1 | – |
| F6 | `validator-request-digest-kind-001` | request | `subject.digestKind` `file` | `/subject/digestKind` |

### G. Report bodies (§6.2–§6.4)

| # | Case id | Carrier | Defect | Code / pointer |
|---|---|---|---|---|
| G1 | `validator-report-no-assertions-001` | report body | `assertions` `[]` | `/assertions` |
| G2 | `validator-report-duplicate-record-id-001` | report body | A second record with the same `id` | – |
| G3 | `validator-report-record-kind-001` | report body | Record `kind` `assessment` | `/assertions/0/kind` |
| G4 | `validator-report-completed-without-value-001` | report body | Completed measurement without `value` | – |
| G5 | `validator-report-error-with-value-001` | report body | `executionStatus` `error` while the value is kept | – |
| G6 | `validator-report-execution-status-token-001` | report body | `executionStatus` `failed` | `/assertions/0/executionStatus` |
| G7 | `validator-report-test-with-value-001` | full | The test record has a `value` | the value |
| G8 | `validator-report-test-outcome-token-001` | full | `outcome` `earl:pass` | the outcome |
| G9 | `validator-report-reason-with-passed-001` | full | `earl:passed` with the reason kept | – |
| G10 | `validator-report-reason-token-001` | full | `reason` `TIMEOUT` | the reason |
| G11 | `validator-report-dangling-evidence-001` | full | A record references an evidence id the report does not contain | the reference |
| G12 | `validator-report-duplicate-evidence-id-001` | full | A second evidence item with the same `id` | – |
| G13 | `validator-report-mode-token-001` | report body | `mode` `earl:auto` | `/assessment/mode` |
| G14 | `validator-report-automatic-without-tools-001` | report body | `earl:automatic` with `tools` `[]` | – |
| G15 | `validator-report-tool-version-empty-001` | report body | Tool `version` `""` | `/assessment/tools/0/version` |
| G16 | `validator-report-started-after-ended-001` | report body | `startedAt` after `endedAt` | INVALID_TIME, – |
| G17 | `validator-report-ended-after-issued-001` | report body | `endedAt` after `issuedAt` | INVALID_TIME, – |
| G18 | `validator-report-evidence-role-token-001` | full | Evidence `role` `data` | the role |
| G19 | `validator-report-media-type-001` | full | Evidence `mediaType` `json` (not RFC 6838 syntax) | the media type |
| G20 | `validator-report-evidence-http-href-001` | full | Evidence `href` with `http:` | the href |

### H. Credentials (§6.1, §8.1)

| # | Case id | Carrier | Defect | Code / pointer |
|---|---|---|---|---|
| H1 | `validator-credential-context-inline-missing-001` | credential | `@context` without the inline context | `/@context` |
| H2 | `validator-credential-context-v1-001` | credential | First `@context` entry the VC 1.1 context | – |
| H3 | `validator-credential-type-order-001` | credential | `type` entries in reverse order | `/type` |
| H4 | `validator-credential-id-fragment-001` | credential | `id` with a fragment | `/id` |
| H5 | `validator-credential-valid-until-equal-001` | credential | `validUntil` equal to `validFrom` | INVALID_TIME, – |
| H6 | `validator-credential-subject-id-001` | credential | `credentialSubject.id` differs from the body's `subject.snapshotId` | – |
| H7 | `validator-credential-subject-type-001` | credential | `credentialSubject.type` `AssetSnapshot` | `/credentialSubject/type` |
| H8 | `validator-credential-jwt-claim-001` | credential | Registered JWT claim `iat` | `/iat` |
| H9 | `validator-credential-invalid-body-001` | credential | The embedded report body has `assertions` `[]` | `/credentialSubject/offReport/assertions` |

### I. Decisions (§11)

| # | Case id | Carrier | Defect | Pointer |
|---|---|---|---|---|
| I1 | `validator-decision-completed-with-errors-001` | FIT | `completed` with one error | – |
| I2 | `validator-decision-error-with-result-001` | error | `error` with `result` `NOT_FIT` | – |
| I3 | `validator-decision-completed-null-result-001` | FIT | `completed` with `result` null | – |
| I4 | `validator-decision-error-without-errors-001` | error | `error` with `errors` `[]` | – |
| I5 | `validator-decision-status-token-001` | FIT | `evaluationStatus` `failed` | `/evaluationStatus` |
| I6 | `validator-decision-result-token-001` | FIT | `result` `FITTING` | `/result` |
| I7 | `validator-decision-unknown-reason-001` | FIT | Reason `UNKNOWN_ISSUER` (not in the closed list, no `X_` prefix) | `/requirementResults/0/reasons/0` |
| I8 | `validator-decision-x-code-alone-001` | FIT | Reasons only `X_SATISFIED`, without a listed code | – |
| I9 | `validator-decision-reason-mismatch-001` | FIT | PASS with PREDICATE_VIOLATED | – |
| I10 | `validator-decision-empty-reasons-001` | FIT | `reasons` `[]` | `/requirementResults/0/reasons` |
| I11 | `validator-decision-outcome-token-001` | FIT | `outcome` `PASSED` | `/requirementResults/0/outcome` |
| I12 | `validator-decision-predicate-token-001` | FIT | `acceptedTrace` `predicate` `UNKNOWN` | `/requirementResults/0/acceptedTrace/0/predicate` |
| I13 | `validator-decision-excluded-empty-reasons-001` | full | `excludedTrace` entry with `reasons` `[]` | the array |
| I14 | `validator-decision-unknown-error-code-001` | error | Error `code` `BAD_PROFILE` | `/errors/0/code` |

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given `cases/core-validator/`, then it contains the 121 cases of the tables in addition to the 43 PROJ-8 cases, each with the listed id, `inputs.type`, status `active`, `extensions` `[]` and the listed expected result.
- [ ] AC-2: Given any case, then `specRefs` names the deciding sections, and `description` states the rule and why the result follows in one or two sentences.
- [ ] AC-3: Given every invalid case, then its object differs from its named carrier in exactly the one described place, compared on the parsed value by a test; B19, C2, F1, G2 and G12 add one element, the missing-member cases remove one member.
- [ ] AC-4: Given every invalid case, then `expected.errors.mustInclude` contains exactly one entry with INVALID_VALUE, or INVALID_TIME for G16, G17 and H5, with the pointer of the tables (none where marked "–"), and `mustNotInclude` is empty.
- [ ] AC-5: Given the carriers and full variants, then they are part of the shared fixture world, documented in `fixtures/README.md`, and every value is synthetic under `.example`; the two decision carriers and the full decision pin the baseline request by digest.
- [ ] AC-6: Given the full variants, then a test checks that each uses every optional core member of its type listed under Carrier Objects.
- [ ] AC-7: Given B19, then the extension URI is the provisional E3 URI of §2.2 (`https://www.open-fitness-framework.org/spec/0.3/extensions/E3`), and the extension members of B20–B24, C8, C9 and F5 have the shape the extension's section defines, so that the only defect is the missing declaration.

**Coverage**
- [ ] AC-8: Given a committed list of the object-validity rules covered by this feature (one entry per row of groups B to I, naming its section), when the test suite runs, then each rule appears in at least one active case, and the test names any uncovered rule.

**Suite**
- [ ] AC-9: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`.
- [ ] AC-10: Given the fake adapter of PROJ-5 configured to return exactly the expected results, when `off-conformance run` runs on the suite, then all 164 validator cases and every other case pass.
- [ ] AC-11: Given the factory's pull request, then its body contains a table of all 121 cases with id, type, carrier, defect, expected result and deciding section, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: A case's change also breaks a second rule (e.g. B21's sampled coverage brings a `samplingPlan` member) → only the listed entry is required; further errors with other codes or pointers are allowed.
- EC-2: An implementation reports an additional object-level code (INVALID_PROFILE, INVALID_REQUEST, POLICY_UNAVAILABLE) or an `X_` code → allowed and shown for information (#31).
- EC-3: B19 declares an extension (E3) that a core-only validator does not support → the object is invalid because of the duplicate whatever the support; the expected result stays INVALID_VALUE.
- EC-4: The credential cases validate the credential payload as JSON; no JWS is involved, and the embedded report body is validated as part of it (H9).
- EC-5: A carrier turns out invalid under a rule found later → the carrier is corrected and every case derived from it is regenerated; group A proves the carriers and full variants valid.
- EC-6: A decision carrier's trace names the baseline report by its credential `id`; no case changes that naming (cross-object, PROJ-10).

## Technical Requirements (optional)
- Expected results come from the specification text only; no implementation is run to obtain or check them.
- The off-curve point of E7 is a fixed published value, not derived from a key name.

## Open Questions
- [ ] _none_

## Product Decisions
- Scope: only rules decidable from the one object `validate` receives, for all seven types; rules needing a second object go to PROJ-10, objects that validly declare an extension to future extension classes, Appendix A to PROJ-11 (2026-12-03).
- Carriers: the five PROJ-8 carriers, the two definition fixtures (measurement and test), two hand-written decision carriers (completed FIT and error), and one full variant per type with every optional core member, so a validator that rejects a legal optional member fails (2026-12-03).
- Invalidity: every locally decidable MUST of the type's section and of §4 makes the object invalid, including record-level defects inside a report body; SHOULDs and informative text never do. Whether an evaluator drops a record or the report is evaluator behaviour (2026-12-03).
- The time-order rules of §6.2 ("for admission") make a report body invalid with INVALID_TIME, as §4.1 names the order of time fields; only `issuedAt` against `evaluatedAt` needs the request and is out of scope (2026-12-03).
- Borderline rules are included: `parameterSchema` must satisfy the JSON Schema 2020-12 metaschema, a policy key must be a valid P-256 public key (no `d`, point on the curve), `mediaType` must follow RFC 6838 / RFC 9110 syntax (2026-12-03).
- Valid edges: `allowedCoverage` `[]` is valid (no nonempty rule; it only admits nothing); a repeated `reportResources` entry with the same id and digest is valid (2026-12-03).
- Pointers: the member or value the case changed; none for a missing member, a duplicate, a relation between two values, or a defect the text does not locate (continues PROJ-8) (2026-12-03).
- Codes by defect, as decided in off-specification#31, also for the decision rules: a decision with a code outside the closed list is invalid with INVALID_VALUE (2026-12-03).
- Revision after the first run against off-core (2026-12-04): B21, F5 and H2 have no pointer. off-core reported `/coverage/kind`, `/scope/kind` and `/@context`, and the specification locates neither choice, so these defects fall under "a defect the text does not locate". G16 and G17 stay: [off-specification#33](https://github.com/open-fitness-framework/off-specification/issues/33) / [#34](https://github.com/open-fitness-framework/off-specification/pull/34) make the order of `startedAt`, `endedAt` and `issuedAt` a rule of the report body.
