# PROJ-8: Validator Cases: Strict JSON, Typed Values, Times and URIs

**Status:** Planned
**Created:** 2026-12-02

## Dependencies
- PROJ-3, PROJ-4, PROJ-5: case format, generator (including `raw` sources for byte-level defects), runner.
- PROJ-6: the shared fixture world (`fixtures/`) provides the carrier objects.
- Specification: §4.1 and §4.2, with the code rule of [off-specification#31](https://github.com/open-fitness-framework/off-specification/issues/31) / [#32](https://github.com/open-fitness-framework/off-specification/pull/32): an object rejected under §4.1 or §4.2 is reported with INVALID_VALUE, or INVALID_TIME for a timestamp, a duration or the order of time fields.
- PROJ-14 (object validity per type) is the second half of the validator class; it is specified separately.

## User Stories
- As an **implementer of an OFF parser or validator** I want one case for every rule of §4.1 and §4.2, so that my implementation rejects exactly the malformed JSON, values, times and URIs the specification forbids, and accepts the valid edge forms.
- As **off-core** I want these cases to run through my adapter's `validate`, so that differences in strict parsing surface as failing cases.
- As a **reviewer** I want every case to change one valid carrier object in exactly one place, so that a failure points to one rule.

## Out of Scope
- Rules specific to one object type (profile §5, definition §7.1, policy §8.2, request §9, decision §11, report §6, credential §6.1), valid examples of every type, unknown and missing members, `requiredExtensions` rules: PROJ-14.
- Resource limits (RESOURCE_LIMIT): limits are implementation-defined (§13), so no case can expect a specific limit.
- JWS-level defects: verifier cases (PROJ-7).
- Comparisons of typed values during evaluation (unit mismatch, exact arithmetic): evaluator cases (PROJ-6, PROJ-10).

## Carrier Objects
Every case starts from one valid carrier object of the PROJ-6 fixture world and changes it in exactly one place:
- **Profile** (`FitnessProfile`): `fixtures/profiles/height-completeness.json`.
- **Report body** (`FitnessReport`): the report body of the baseline credential.
- **Trust policy** (`TrustPolicy`): `fixtures/policies/baseline.json`.
- **Request** (`EvaluationRequest`): `fixtures/requests/baseline.json`.
- **Credential** (`FitnessReportCredential`): the baseline credential.

Byte-level defects (invalid UTF-8, byte order mark, duplicate members, `NaN`, trailing content) use `raw` sources (PROJ-4), so the bytes on disk are exactly the defect.

## Cases

All cases are `core-validator`, status `active`, `specRefs` naming §4.1 or §4.2 (and the carrier's section where it decides). Invalid cases expect `valid: false` with the listed code under `mustInclude`; where a pointer is listed, the entry also requires it. Valid cases expect `valid: true`.

### A. Carriers (valid)

| # | Case id | Type | Expected |
|---|---|---|---|
| A1 | `validator-carrier-profile-001` | FitnessProfile | valid |
| A2 | `validator-carrier-report-001` | FitnessReport | valid |
| A3 | `validator-carrier-policy-001` | TrustPolicy | valid |
| A4 | `validator-carrier-request-001` | EvaluationRequest | valid |
| A5 | `validator-carrier-credential-001` | FitnessReportCredential | valid |

### B. Strict JSON (§4.1), carrier: profile

| # | Case id | Defect | Code |
|---|---|---|---|
| B1 | `validator-json-duplicate-member-001` | A top-level member twice | INVALID_VALUE |
| B2 | `validator-json-duplicate-nested-member-001` | A member twice inside a requirement | INVALID_VALUE |
| B3 | `validator-json-nan-001` | `NaN` as a number in `parameters` | INVALID_VALUE |
| B4 | `validator-json-infinity-001` | `Infinity` as a number in `parameters` | INVALID_VALUE |
| B5 | `validator-json-invalid-utf8-001` | A byte that is not valid UTF-8 inside a string | INVALID_VALUE |
| B6 | `validator-json-lone-surrogate-001` | An escaped lone surrogate (`\ud800`) in a string | INVALID_VALUE |
| B7 | `validator-json-bom-001` | A UTF-8 byte order mark before the value | INVALID_VALUE |
| B8 | `validator-json-top-level-array-001` | The profile wrapped in an array | INVALID_VALUE |
| B9 | `validator-json-trailing-content-001` | Non-whitespace content after the value | INVALID_VALUE |

### C. Typed values (§4.2), carriers: profile condition value and report record value

| # | Case id | Defect | Code / pointer |
|---|---|---|---|
| C1 | `validator-decimal-exponent-001` | Decimal `"9.8e-1"` | INVALID_VALUE, the value |
| C2 | `validator-decimal-plus-001` | Decimal `"+0.98"` | INVALID_VALUE, the value |
| C3 | `validator-decimal-leading-zero-001` | Decimal `"00.98"` | INVALID_VALUE, the value |
| C4 | `validator-decimal-no-integer-part-001` | Decimal `".98"` | INVALID_VALUE, the value |
| C5 | `validator-decimal-no-fraction-digits-001` | Decimal `"0."` | INVALID_VALUE, the value |
| C6 | `validator-decimal-negative-zero-001` | Decimal `"-0"` | INVALID_VALUE, the value |
| C7 | `validator-integer-negative-zero-001` | Integer `"-0"` | INVALID_VALUE, the value |
| C8 | `validator-integer-fraction-001` | Integer `"5.0"` | INVALID_VALUE, the value |
| C9 | `validator-unit-missing-001` | Decimal value without `unit` | INVALID_VALUE |
| C10 | `validator-unit-relative-001` | `unit` `"m"` (not an absolute URI) | INVALID_VALUE, the unit |
| C11 | `validator-iri-non-ascii-001` | `iri` value with a non-ASCII character | INVALID_VALUE, the value |
| C12 | `validator-boolean-as-string-001` | Boolean value `"true"` | INVALID_VALUE, the value |
| C13 | `validator-decimal-trailing-zeros-001` | Decimal `"0.980"` | valid |

### D. Numbers in `parameters` and `details` (§4.1), carriers: profile and report body

| # | Case id | Defect | Code / pointer |
|---|---|---|---|
| D1 | `validator-parameter-fraction-001` | `5.0` in `parameters` | INVALID_VALUE, the number |
| D2 | `validator-parameter-exponent-001` | `1e2` in `parameters` | INVALID_VALUE, the number |
| D3 | `validator-parameter-negative-zero-001` | `-0` in `parameters` | INVALID_VALUE, the number |
| D4 | `validator-details-out-of-range-001` | `9007199254740992` in `details` | INVALID_VALUE, the number |
| D5 | `validator-details-max-integer-001` | `9007199254740991` in `details` | valid |

### E. Timestamps and durations (§4.2), carriers: request and trust policy

| # | Case id | Defect | Code / pointer |
|---|---|---|---|
| E1 | `validator-timestamp-fraction-001` | `evaluatedAt` with fractional seconds | INVALID_TIME, the timestamp |
| E2 | `validator-timestamp-offset-001` | `evaluatedAt` with `+01:00` | INVALID_TIME, the timestamp |
| E3 | `validator-timestamp-lowercase-z-001` | `evaluatedAt` ending in `z` | INVALID_TIME, the timestamp |
| E4 | `validator-timestamp-second-60-001` | Second `60` | INVALID_TIME, the timestamp |
| E5 | `validator-timestamp-february-30-001` | `2026-02-30` | INVALID_TIME, the timestamp |
| E6 | `validator-duration-negative-001` | `maxAssessmentAgeSeconds` `-1` | INVALID_TIME, the duration |
| E7 | `validator-duration-fraction-001` | `maxAssessmentAgeSeconds` `1.5` | INVALID_TIME, the duration |

### F. URIs (§4.1), carriers: profile, credential and trust policy

| # | Case id | Defect | Code / pointer |
|---|---|---|---|
| F1 | `validator-uri-relative-001` | Profile `id` `"profiles/roads"` | INVALID_VALUE, the id |
| F2 | `validator-http-issuer-001` | Credential `issuer` with `http:` | INVALID_VALUE, the issuer |
| F3 | `validator-http-report-id-001` | Credential `id` with `http:` | INVALID_VALUE, the id |
| F4 | `validator-kid-fragment-001` | Policy key `id` with a different fragment (`https://issuer-a.example#signing-key`), so the case differs from carrier A3 | valid |

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given `cases/core-validator/`, then it contains exactly the 43 cases of the tables (A1–A5 included), each with the listed id, `inputs.type`, status `active`, and the listed expected result and pointer.
- [ ] AC-2: Given any case, then `specRefs` names the deciding section (§4.1 or §4.2, and the carrier's section where needed), and `description` states the rule and why the result follows in one or two sentences.
- [ ] AC-3: Given every invalid case, then its object differs from its carrier in exactly the one described place (checked by a test: for JSON-level defects on the bytes, for all others on the parsed value).
- [ ] AC-4: Given cases B3 to B9, then their objects are `raw` sources and their bytes on disk contain the defect exactly as described (e.g. B5 contains a byte that is not valid UTF-8, B7 starts with `EF BB BF`).
- [ ] AC-5: Given every invalid case, then `expected.errors.mustInclude` contains exactly one entry with INVALID_VALUE (groups B, C, D, F) or INVALID_TIME (group E), with a `pointer` where the table lists one; groups B and C9 have no pointer.

**Coverage**
- [ ] AC-6: Given a committed list of the rules of §4.1 and §4.2 covered by this feature (duplicate members, non-finite numbers, invalid Unicode, trailing content, decimal grammar, integer grammar, negative zero, missing and relative units, non-ASCII `iri`, numbers in parameters and details, timestamp form, durations, absolute URIs, HTTPS identifiers), when the test suite runs, then each rule appears in at least one active case, and the test names any uncovered rule.

**Suite**
- [ ] AC-7: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`.
- [ ] AC-8: Given the fake adapter of PROJ-5 configured to return exactly the expected results, when `off-conformance run` runs on the suite, then all 43 validator cases and every other case pass.
- [ ] AC-9: Given the factory's pull request, then its body contains a table of all 43 cases with id, type, defect, expected result and deciding section, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: A defect would make the object unparseable before the carrier's type is known (B5–B9) → the expected result is still `valid: false` with INVALID_VALUE; an adapter must not treat it as a harness failure (it can read the case, only the object is invalid).
- EC-2: A carrier is itself invalid under a PROJ-14 rule discovered later → the carrier is corrected, and every case derived from it is regenerated; the A-group cases prove the carriers valid.
- EC-3: An implementation reports an additional object-level code (e.g. INVALID_PROFILE) → allowed and shown for information (#31).
- EC-4: An implementation reports the duplicate member at another pointer than expected → groups B have no pointer, so only the code is compared.
- EC-5: `case.json` itself stays strict JSON within the PROJ-3 limits; only the object under test carries the defect.

## Technical Requirements (optional)
- Expected results come from the specification text only; no implementation is run to obtain or check them.
- Byte-level defects use `raw` sources; the generator replaces only placeholder tokens in them.

## Open Questions
- [ ] _none_

## Product Decisions
- The validator class is split: PROJ-8 covers the rules of §4.1 and §4.2 on a few carrier objects; PROJ-14 covers object validity per type (2026-12-02).
- Codes by defect, as decided in off-specification#31: INVALID_VALUE, or INVALID_TIME for timestamps, durations and time ordering; object-level codes are evaluation-error codes (2026-12-02).
- Pointers only where unambiguous (the offending value or member); none for JSON-level defects (2026-12-02).
- Carrier objects come from the PROJ-6 fixtures; each case changes one place (2026-12-02).
- No resource-limit cases: limits are implementation-defined (2026-12-02).
- Revision after the factory's question in #30: the case count is 43 (the tables, A1–A5 included); "38" in AC-1, AC-8 and AC-9 was a counting error. F4 uses the key id `https://issuer-a.example#signing-key`, because the baseline policy's `#key-1` would make it identical to carrier A3 (2026-12-02).
