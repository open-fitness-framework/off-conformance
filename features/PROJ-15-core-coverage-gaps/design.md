# Design: PROJ-15 Cases for the Core Coverage Gaps

**Spec:** [spec.md](spec.md)

## A) Components
```
cases/core-validator/
+-- validator-decision-without-request-001/      NEW A1: the full decision (PROJ-14) without `request`
+-- validator-profile-import-member-001/         NEW A2: the baseline profile with an `imports` member

cases/core-evaluator/
+-- evaluator-undeclared-extension-report-001/   NEW A3: the baseline evaluation, report body with an
|                                                undeclared E1 `coverage`
+-- evaluator-profile-reformatted-001/           NEW A4: the pinned profile is indexed only as
|                                                reformatted (JCS-equal) bytes with their own digest
+-- evaluator-decision-as-report-001/            NEW A5: the PROJ-14 FIT decision, signed like a report,
|                                                as the only report resource
+-- evaluator-report-unavailable-001/            statements + 13-7, specRefs + §13
+-- evaluator-profile-unavailable-001/           statements + 13-7, specRefs + §13
+-- evaluator-policy-unavailable-001/            statements + 13-7, specRefs + §13
+-- evaluator-threshold-pass-001/                statements + 11-1, 11-6
+-- evaluator-e2e-appendix-a-request-001/        statements + 11-1, 11-6

src/off_conformance/compare.py                   two checks on every evaluator result (11-1, 11-6)
inventory/statements.json                        13-7 without justification; 2.2-2 justified
.factory/setup.json                              coverage --fail-under 100 (CI runs it from there)

tests/fake_adapter.py                            decidedAt = the request's evaluatedAt when valid
tests/test_core_coverage_gaps.py                 NEW: AC-1 to AC-6, AC-10, AC-11
tests/test_runner_decision_checks.py             NEW: AC-7 to AC-9 (pass, fail, skipped; EC-1 to EC-4)
docs/case-format.md, docs/adapter-protocol.md    both checks run on every evaluator case
docs/coverage.md, fixtures/README.md             gate 100; the conventions of the new cases
```

## B) Data Model

**The five cases** (all `active`, `extensions` `[]`; evaluator cases follow the PROJ-6/PROJ-10
conventions: own request with an id named after the case, a changed report gets its own id):

| # | Object under test / change | Expected | Statements |
|---|---|---|---|
| A1 | `decisions/full.json` with the member `request` removed (case source; nothing else pinned) | `valid: false`, INVALID_VALUE without pointer (a missing member, the PROJ-14 pointer rule) | 3-2 |
| A2 | `profiles/height-completeness.json` with a last member `imports`: `[ArtifactRef]` of `https://profiles.example/roads/schema-conformity` (its real digest, built `index: false`) | `valid: false`, INVALID_VALUE at `/imports` | 5.1-4, 4.1-4 |
| A3 | Credential `https://issuer-a.example/reports/undeclared-extension`: the baseline credential whose body has `coverage` `{"kind": "sampled", "samplingPlan": <ArtifactRef>}` (the PROJ-14 E1 shape), no `requiredExtensions`; pinned as `…/undeclared-extension.jwt` | completed, NOT_ASSESSABLE; `completeness` UNKNOWN, NO_ADMISSIBLE_EVIDENCE; excluded `…/undeclared-extension.jwt` with INVALID_VALUE | 4.1-3, 2.2-1 |
| A4 | Request pins the baseline profile bytes (`profile.json`, `index: false`); the index lists the profile id only for `profile-reformatted.json`, a `raw` source with other whitespace and member order | error, `null`, INVALID_PROFILE | 4.3-1 |
| A5 | One report resource `https://issuer-a.example/reports/decision-as-report.jwt`: the PROJ-14 FIT decision (`decisions/baseline-fit.json`) signed by `issuer-a` under `https://issuer-a.example#key-1` with the generator's report header | completed, NOT_ASSESSABLE; UNKNOWN, NO_ADMISSIBLE_EVIDENCE; excluded `…/decision-as-report.jwt` with INVALID_VALUE | 11-8 |

**A5's decision source** is the fixture with one difference: it pins the baseline request built as
`baseline-request.json` (`index: false`, together with the baseline report it pins), because the
case's own `request.json` pins the decision JWS and the fixture's `@digest:request.json` would be
a cycle. The bytes of the baseline request are the same as in the PROJ-14 decision cases, so the
signed payload is JCS-equal to the generated carrier of `validator-carrier-decision-fit-001`.

**Runner checks** (in `compare_evaluator`, after the comparison with `expected`; both failures are
ordinary failures of the case, never harness failures):
- *Request bytes:* the index entry of `inputs.request` (id and digest). The request counts only if
  those bytes are strict JSON (`parse_json`) and a JSON object; otherwise it has no `evaluatedAt`
  and no `requiredExtensions`.
- *11-1:* skipped unless the request has `evaluatedAt` that is a valid §4.2 timestamp
  (`YYYY-MM-DDTHH:MM:SSZ`, a real calendar date, seconds 00–59). Then `decidedAt` must be a valid
  timestamp and must not precede `evaluatedAt` (equal passes, EC-1). Message:
  `decidedAt must be a valid timestamp not before the request's evaluatedAt 2026-06-15T12:00:00Z (§11, 11-1); got "…"`.
- *11-6:* the E2 codes MISSING_EVIDENCE, EVIDENCE_UNAVAILABLE and the E4 codes REVOKED, SUSPENDED,
  STATUS_UNAVAILABLE, STALE_STATUS, STATUS_REQUIRED, searched in `errors[].code`, requirement
  `reasons` and `excludedTrace[].reasons`. A code fails unless the request's `requiredExtensions`
  contains `https://www.open-fitness-framework.org/spec/0.3/extensions/E2` (or `…/E4`). `X_` codes
  are no extension codes (EC-4). Message:
  `extension code REVOKED may appear only when the request declares …/E4 (§11, 11-6); got it in requirement completeness: excludedTrace`.

**Inventory:** 13-7 loses its justification (named by the three unavailable-input cases);
2.2-2 gets `not-observable` with the sentence of the spec. Gate: 128 of 128 core MUSTs.

## C) Technical Decisions
- **Checks in `compare.py`, not in the runner loop:** they are part of comparing a decision with
  its case, so their failures share the message format, the reports and the unit-test helpers.
- **Request read from the generated case directory** through `artifacts.json`, never from the
  adapter's copy, like the issuer comparison does.
- **The fake adapter answers with `decidedAt` equal to `evaluatedAt`** when the request has a valid
  one, so every suite run exercises the boundary of EC-1; otherwise a fixed time (check skipped).
- **A4's reformatted profile is a `raw` source**: the generator always writes its own format, so
  only a raw source keeps other whitespace and member order. Its placeholder is replaced as text.
- **No protocol version change:** the result format is unchanged; the runner only checks two rules
  that §11 already makes binding on every decision.
- **One new test module per concern**, so the PROJ-6/10/14 tests keep their own case counts; their
  class totals are widened by exactly the new ids.

## D) Dependencies
- No new packages.

## E) Backend Needed?
No. Files in the repository, the runner and tests.

## F) Operations
- **New dependencies → health check:** none
- **New state → `state`:** none
- **New secrets (names only):** none
- **Feature flag:** none
- **CI:** the `coverage` check in `.factory/setup.json` runs with `--fail-under 100`.

## Decision Log
- **Decision:** A5 signs a case source equal to the FIT fixture except for the pinned request's
  output name | **Alternative:** sign the fixture and rename the case's own request | **Trade-off:**
  one more source file, but every evaluator case keeps `request.json` as its request (2026-12-04).
- **Decision:** a request that is not a strict JSON object declares no extensions | **Alternative:**
  skip 11-6 for such requests | **Trade-off:** stricter, but §11 allows extension codes only when
  the pinned request declares the extension, and an unreadable request declares nothing (2026-12-04).
