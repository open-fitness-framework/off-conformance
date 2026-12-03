# Design: PROJ-14 Validator Cases: Object Validity per Type

**Spec:** [spec.md](spec.md)

## A) Components
```
fixtures/                                        shared fixture world (PROJ-6, PROJ-8), extended
+-- decisions/baseline-fit.json                  NEW carrier: completed FIT decision for the baseline request
+-- decisions/baseline-error.json                NEW carrier: error decision (INVALID_PROFILE), result null
+-- decisions/full.json                          NEW full variant: NOT_ASSESSABLE, UNKNOWN + X_ code,
|                                                excludedTrace without assertion, nonempty limitations
+-- profiles/height-completeness-full.json       NEW full variant: classification + requirement evidence
+-- definitions/completeness-full-1.json         NEW full variant: requiredDetails, dependencies, dimension
+-- policies/full.json                           NEW full variant: allowedMethods, allowedCoverage
+-- policies/private-key-member.json             NEW: the baseline policy whose key has a private d (E6),
|                                                written with the placeholder @key:issuer-a.d
+-- report-bodies/full.json                      NEW full variant: configuration, corrects, three record
|                                                forms, an evidence item with description
+-- README.md                                    documents every new file

cases/core-validator/<id>/                       121 new cases next to the 43 of PROJ-8
+-- src/manifest.json, src/case.json             as in PROJ-8: the object is the only indexed artifact
+-- src/<object>.json                            the carrier with its one change (groups B-I and A10-A15)

src/off_conformance/                             one small generator extension (see C)
+-- placeholders.py, generator.py, suite_check.py   @key:<name>.d, only in shared fixtures

tests/test_core_validator_objects.py             the guarantees of this feature (AC-1 to AC-8, AC-10)
tests/test_core_validator_cases.py               PROJ-8 tests now look at their own 43 cases; the
                                                 class total becomes 164
```

## B) Data Model
**Objects under test.** Every case validates one object, given as an ArtifactRef in `inputs.object` with the object's `id` (a report body uses its credential id, as in PROJ-8; the full report body uses `https://issuer-a.example/reports/full`). Outputs the object pins with `@digest:` are built with `index: false`:
- definitions: nothing (the full definition's `dependencies` use illustrative digests);
- decisions: the baseline request and everything it pins (profile, policy, signed baseline report, definitions), so `request.digest` is the real digest of the baseline request bytes (AC-5);
- profiles, policies, report bodies, credentials, requests: as in PROJ-8.

**Carriers per type.** profile, report body, policy, request, credential: the PROJ-8 carriers; definitions: `completeness-1` (measurement) and `schema-conformity-1` (test); decisions: the FIT and error carriers. "full" means the full variant of the type.

**Where each defect sits** (JSON Pointers into the object; "–" means no pointer, per the spec's pointer rule):

| Group | Places |
|---|---|
| B | a top-level `note` (B1-B5, B7), `proof` (B6), `/requirements/0/weight` (B8); the removed member (B9-B15); `/specVersion`, `/type`; `requiredExtensions` `[]` or the E3 URI twice; the extension member `acceptance` (E3: `allOf` of the one requirement), sampled `coverage` with a `samplingPlan` (E1), `allowNoCredentialStatus` `false` (E4), a `BitstringStatusListEntry` in `credentialStatus` (E4), one `verificationResources` entry (E5); requirement id `1-completeness` |
| C | `requirements` `[]`, a copy of the requirement, condition removed, `operator` `ge`, a `boolean` expected value under `gte`; full profile: `/requirements/0/evidence/allowedIssuers` (`[]`, entry `http:`), `allowedCoverage/0` `sampled`, `evidenceAccess` `retrievable` / `full`, `/classification/priority` `1.5` |
| D | measurement: `kind`, `valueType` (removed, `float`), `unit` removed, `/range/minimum` number, `parameterSchema` `"object"` or `"type": 5`, `indeterminateCases` a string; test: `valueType`, `unit`, `range` added |
| E | `trustedIssuers` / `keys` / `allowedDefinitions` `[]`, `ES384`, `P-384`, private `d`, an off-curve point, `http:` key id, `allowedIssuers` in a policy; full policy: `allowedMethods` `[]` |
| F | a second report resource with the same id and another digest; profile digest `sha-512`, uppercase, 63 characters; E1 selection `scope`; `digestKind` `file` |
| G | baseline record 0: `kind`, value removed, `error` with value, `failed`; assessment `mode`, `tools` `[]`, tool `version` `""`, `startedAt` 09:30 (after `endedAt`), `endedAt` 10:30 (after `issuedAt`); full report: test record 1 (`value` added, `earl:pass`, `earl:passed` with its reason, `TIMEOUT`), record 0's evidence reference, a copy of evidence item 0, evidence 0 `role` / `mediaType` / `href` |
| H | `@context` (inline entry removed, VC 1.1 first), `type` reversed, `id` with `#report`, `validUntil` = `validFrom`, another `credentialSubject.id`, `credentialSubject.type`, an `iat` claim, the embedded body's `assertions` `[]` |
| I | FIT carrier: an error added, `result` null, `failed`, `FITTING`, reasons `UNKNOWN_ISSUER` / `X_SATISFIED` alone / `PREDICATE_VIOLATED` / `[]`, `PASSED`, predicate `UNKNOWN`; error carrier: `NOT_FIT`, `errors` `[]`, `BAD_PROFILE`; full decision: excluded entry `reasons` `[]` |

**Valid cases A10-A15** change their carrier the same way (one or two members) and expect `{"valid": true}`; A1-A9 validate the fixture files unchanged.

**Expected results.** Valid: `{"valid": true}`. Invalid: exactly one `mustInclude` entry, INVALID_VALUE (INVALID_TIME for G16, G17, H5), with the pointer of the tables, `mustNotInclude` `[]`.

**specRefs.** The deciding section first (`4.1` for members, versions, extension declarations, local ids; `2.2` additionally for missing extension declarations; `4.3`, `4.4`, `4.5`, `5.1`-`5.4`, `6.1`-`6.4`, `7.1`, `8.1`, `8.2`, `9`, `11`), then the carrier's section if different.

## C) Technical Decisions
- **One edit table drives sources and tests.** Each case's change is written once as a small edit (set, add, remove, append) in the test module; the committed sources are the carrier with that edit, and the test re-applies the edit to the generated carrier and compares on the parsed value (number literals kept, member order visible). A reviewer reads one line per case.
- **Full variants and decision carriers are fixtures**, so a corrected fixture changes every derived case (EC-5) and group A proves them valid.
- **E6 without committing a private key.** The project forbids committed private JWKs and `check` rejects them. The generator gets one new placeholder, `@key:<name>.d` (the base64url private scalar of a name-derived test key), allowed only in shared fixtures: their copies in a case are git-ignored, so the private scalar exists only in generated, ignored files, exactly like `keys/TEST-ONLY-*`. A `d` whose value is that placeholder is not key material, so `check`'s private-JWK guard ignores it; anywhere else the placeholder is a generator error. The key `d` is issuer-a's own scalar, so the JWK is a valid private key and the private member is the only defect.
- **E7's off-curve point** is a fixed published value: the x coordinate of the P-256 base point with its y coordinate plus one (not on the curve, not derived from a key name).
- **F3/F4 use literal digest values** (the profile's real digest in uppercase, or cut to 63 characters), because a placeholder always yields lowercase 64 characters; the AC-3 test recomputes both from the generated profile, so they cannot drift.
- **Extension members have their extension's shape** (AC-7): E1 `{"kind": "sampled", "samplingPlan": ArtifactRef}` and `{"kind": "selection", "selector": ArtifactRef}`, E3 `{"allOf": [{"requirement": "completeness"}]}`, E4 a `BitstringStatusListEntry` with `id`, `type`, `statusPurpose`, `statusListIndex`, `statusListCredential` and the boolean `allowNoCredentialStatus`, E5 an entry with `role`, `artifact`, `retrievedFrom`, `observedAt`. B22 adds only `allowNoCredentialStatus` as the table says; the second E4 policy member is not needed to make the declaration the deciding defect (EC-1).
- **Duplicates are copies**: C2, G2 and G12 append an identical copy of the first element, so the duplicate id is the only defect; F1's copy differs only in its digest.
- **Coverage list (AC-8)** as in PROJ-8: one rule per row of B-I with its section and a tag phrase that the case's description contains.
- **PROJ-8 tests** keep their checks but select their 43 ids instead of the whole directory; the class count for the fake adapter run is 164.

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
- **Decision:** `@key:<name>.d` only in shared fixtures | **Alternative:** commit a JWK with a made-up `d`, or drop E6 | **Trade-off:** a small generator extension, but no private key material in Git and E6 stays as specified (2026-12-03)
- **Decision:** full variants and decisions as shared fixtures | **Alternative:** case-specific sources | **Trade-off:** more fixture files, but one place to correct a carrier (2026-12-03)
- **Decision:** literal digests for F3/F4 | **Alternative:** a generator operation for uppercase/truncated digests | **Trade-off:** no tooling change; the test recomputes them (2026-12-03)
- **Decision:** B22 adds one E4 member | **Alternative:** both E4 policy members | **Trade-off:** exactly one change, as the table and AC-3 require (2026-12-03)
