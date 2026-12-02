# Design: PROJ-6 Core Evaluator Cases from Section 15.1

**Spec:** [spec.md](spec.md)

## A) Components
```
fixtures/                                 shared sources of the fixture world (committed)
+-- README.md                             the world in one page: keys and their roles, issuers,
|                                         subject binding, times, illustrative digests
+-- definitions/
|   +-- completeness-1.json               measurement, decimal, UNITLESS, range 0–1, parameter attribute
|   +-- schema-conformity-1.json          test, parameter schema
|   +-- schema-conformity-2.json          the same criterion as a different pinned definition (row 7)
+-- profiles/
|   +-- baseline.json                     one requirement "completeness": attribute height, gte 0.98
|   +-- schema-conformity.json            one requirement "schema-conformity": eq true (rows 5, 7, 21)
+-- policies/baseline.json                issuer-a and issuer-b (public keys from their names),
|                                         all three definitions, 30 days maximum age, summary access
+-- credentials/baseline.credential.json  the baseline report of issuer-a: completeness 0.987
+-- requests/baseline.json                the baseline request: subject, evaluatedAt, baseline report

cases/core-evaluator/<id>/                29 cases, one per row situation of Section 15.1
+-- src/manifest.json                     what to build: request, profile, policy, definitions, reports
+-- src/case.json                         title, derivation, specRefs (row text + deciding sections),
|                                         inputs, expected
+-- src/request.json, profile.json, *.credential.json   only what the case changes
+-- case.json, artifacts.json, request.json, reports/*.credential.json   generated, committed
+-- reports/*.jwt, definitions/*, copies of shared fixtures             generated, git-ignored

src/off_conformance/                      tooling changes (AC-11, AC-12)
+-- schema/case.schema.json               core code list + REPORT_UNAVAILABLE, COVERAGE_NOT_ALLOWED, UNSPECIFIED
+-- case_rules.py / findings.py           new rule "code-unspecified": UNSPECIFIED in a mustInclude
docs/case-format.md                       code list and rule table updated

tests/
+-- test_core_evaluator_cases.py          the suite-level guarantees of this feature: 29 ids, status,
                                          evaluatedAt, supportedDefinitions, no requiresDomainSupport,
                                          reason mapping of #26, 17a/17b equal 10/2, row coverage
                                          (list of the 25 core row texts), .example names only,
                                          run with the fake adapter passes all 29
```

## B) Data Model
**The fixture world** (all names under reserved `.example` domains, all data synthetic):
- **Keys** (name-derived, PROJ-4): `issuer-a` (`https://issuer-a.example`, trusted), `issuer-b` (`https://issuer-b.example`, trusted), `issuer-x` (`https://issuer-x.example`, not in the policy), `forger` (signs the forged variant under issuer-a's `kid`). Every `kid` is `<issuer>#key-1`.
- **Subject:** asset `https://data.example/roads`, representation `https://data.example/roads/geopackage`, snapshot `https://data.example/roads/snapshots/2026-06-01` with a fixed content digest.
- **Times:** `evaluatedAt` 2026-06-15T12:00:00Z everywhere. Baseline assessment ended 2026-06-10T09:00:00Z, report issued and valid from 2026-06-10T10:00:00Z for one year.
- **Records:** the measurement record `height-completeness` and the test record `schema-conformity`; requirement ids `completeness` and `schema-conformity`.
- **Reports** are pinned in requests as `<report id>.jwt`; traces use the report id itself.

**A case** consists of its manifest and `case.json` plus only the sources it changes. Every case pins its request, the authorized policy and the supported definitions as ArtifactRefs; digests are placeholders resolved by `generate`.

**Expected results** follow Section 7.2 of the case format: exact outcome, `acceptedTrace` as an exact set, reason codes as `mustInclude` / `mustNotInclude`, and only the exclusions the specification requires. Record-level exclusions (5, 8, 12, 21a, 21b, 24) name the assertion; report-level exclusions (6a, 6b, 10, 11, 14, 18) name only the report, so either granularity of an implementation matches.

## C) Technical Decisions
- **Every case has its own `request.json` source** except where the baseline request fits unchanged: a reviewer sees `evaluatedAt`, the profile and the report list of each case in one file, and changed profiles get their own id instead of reusing the baseline id with other bytes.
- **Shared fixtures for everything that is shared** (definitions, policy, baseline profile, baseline report): changing the world is one edit, and the copies in case directories are generated and git-ignored.
- **Readable credentials are committed** next to each signed report (`credentialOutput`), so the reviewer sees exactly what each JWS contains; the JWS itself is never committed.
- **Definitions stay generic** (§7.1: kind, parameter schema, value type, unit, range; no required details), so every case runs on any adapter with `genericSupport: case-declared` and no case needs `requiresDomainSupport`.
- **Version 2 of schema-conformity is a distinct definition id**, also allowed by the policy and supported in case 7, so that case 7 isolates exact definition matching (no authorization or support effect).
- **Case 20** uses `gt` on a boolean expected value: §4.2 allows only `eq` and `ne` for booleans, and §5.2 makes such a profile invalid.
- **Cases 23a / 23b** declare E1 in the request (EC-6) and assume a core adapter without E1; the runner cannot skip by supported extension. Named in the PR body.
- **`code-unspecified`** is a separate `check` rule (not part of `code-unknown`), because UNSPECIFIED is a valid code, just never a valid expectation; it stays allowed under `mustNotInclude`.
- **The row-coverage list** is a constant in the test module with the 25 exact "Case and scope" texts (including the `Core: ` prefix), taken from the specification table.

## D) Dependencies
- No new packages

## E) Backend Needed?
No. Files in the repository only.

## F) Operations
- **New dependencies → health check:** none
- **New state → `state`:** none
- **New secrets (names only):** none
- **Feature flag:** none

## Decision Log
- **Decision:** one request source per case | **Alternative:** one shared request fixture with placeholders for every case | **Trade-off:** more small files, but each case readable on its own and no reused profile ids with different bytes (2026-12-02)
- **Decision:** report-level exclusions without `assertion` | **Alternative:** always name the assertion | **Trade-off:** slightly weaker check, but §11 lets a report rejected before matching be recorded without an assertion (2026-12-02)
- **Decision:** new rule `code-unspecified` | **Alternative:** remove UNSPECIFIED from the allowed list | **Trade-off:** one more rule, but `mustNotInclude: [UNSPECIFIED]` stays expressible (2026-12-02)
