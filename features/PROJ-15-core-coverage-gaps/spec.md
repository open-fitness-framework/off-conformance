# PROJ-15: Cases for the Core Coverage Gaps

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-12: inventory, `statements` in `case.json`, `off-conformance coverage` and the gate (today 94.5 %, 121 of 128 core MUSTs).
- PROJ-3, PROJ-4, PROJ-5: case format, generator, runner (the runner gets two checks).
- PROJ-6, PROJ-7, PROJ-14: the fixture world and the conventions for evaluator and validator cases (report exclusion with INVALID_VALUE for a payload outside the credential shape, unauthenticated reports named by their `reportResources` id).
- Specification: §2.2, §3, §4.1, §4.3, §5.1, §11, §13 at the vendored commit `8c3a7b8`.

## User Stories
- As a **maintainer of the suite** I want every core MUST statement covered or justified, so that the coverage gate is 100 and stays there.
- As an **implementer** I want the remaining core rules (decision bindings, flattened profiles, byte digests, undeclared semantics, no FIT-label reuse, decision time, extension codes) checked, so that my evaluator and validator are tested against all of them.
- As a **specification editor** I want untestable statements to carry an honest justification and testable ones a case, so that the coverage report can be trusted.

## Out of Scope
- The extension gaps (E1–E5 statements and the E3/E4 rows of §15.1): they come with the extension classes.
- Changes to the coverage model of PROJ-12 (no "checked by the runner" status).
- Changes to `off-core`: its `decidedAt` fallback for unreadable requests is fixed there after this feature, if the run shows it.
- Rewording other justifications (e.g. 13-6 stays `out-of-band`).

## Changes

### A. New cases (5)

All `active`, `extensions` `[]`, built from the fixture world; `statements` and `specRefs` as listed.

| # | Case id | Input | Expected | Statements |
|---|---|---|---|---|
| A1 | `validator-decision-without-request-001` | The full decision of PROJ-14 without `request` | `valid: false`, INVALID_VALUE | 3-2 |
| A2 | `validator-profile-import-member-001` | The baseline profile with an `imports` member (an array with one ArtifactRef to another profile) | `valid: false`, INVALID_VALUE (no imports in this draft; undefined member) | 5.1-4, 4.1-4 |
| A3 | `evaluator-undeclared-extension-report-001` | The baseline evaluation, its report's body carrying E1 `coverage` (sampled, with a `samplingPlan`) without `requiredExtensions`; the record would otherwise PASS | `completed`, NOT_ASSESSABLE; requirement UNKNOWN with NO_ADMISSIBLE_EVIDENCE; the report excluded with INVALID_VALUE, named by its `reportResources` id | 4.1-3, 2.2-1 |
| A4 | `evaluator-profile-reformatted-001` | The baseline evaluation; the index holds the pinned profile `id` only as reformatted bytes (other whitespace and member order, JCS-equal) with their own digest; the request pins the original digest | `error`, `result` null, INVALID_PROFILE | 4.3-1 |
| A5 | `evaluator-decision-as-report-001` | The baseline evaluation with one report resource only: a FIT `FitnessDecision` for the same snapshot and profile, signed like a report (ES256, `typ` `vc+jwt`, `cty` `vc`, the trusted issuer's key) | `completed`, NOT_ASSESSABLE; requirement UNKNOWN with NO_ADMISSIBLE_EVIDENCE; the decision excluded with INVALID_VALUE (outside the credential shape), named by its `reportResources` id (a FIT label is no substitute) | 11-8 |

### B. Runner checks (2)

The runner applies two checks to every evaluator result; a failed check fails the case (not a harness failure) with a message naming the statement:
- **11-1:** `decidedAt` is a valid §4.2 timestamp and does not precede the request's `evaluatedAt`. Applied when the case's request bytes are a JSON object whose `evaluatedAt` is a valid §4.2 timestamp, even if the request is invalid for another reason; otherwise skipped.
- **11-6:** the decision contains no code of the E2 or E4 rows of §11 (in `errors`, requirement `reasons` or trace `reasons`) for an extension the request does not declare in `requiredExtensions`.

`docs/case-format.md` and `docs/adapter-protocol.md` state that both checks run on every evaluator case. The baseline evaluator case `evaluator-threshold-pass-001` and the Appendix A end-to-end case `evaluator-e2e-appendix-a-request-001` name 11-1 and 11-6 in `statements`.

### C. Mapping and justification
- **13-7** loses its justification and is named by `evaluator-report-unavailable-001`, `evaluator-profile-unavailable-001` and `evaluator-policy-unavailable-001` (failing to resolve a required input is diagnosed by role and never becomes acceptance).
- **2.2-2** gets the justification `not-observable`: "In the core the union of declared extensions is empty; a missing declaration can only occur together with an extension the core evaluator rejects with UNSUPPORTED_EXTENSION anyway, so the rule becomes observable in the extension classes."

### D. Gate
- `.factory/setup.json` and CI run `off-conformance coverage --fail-under 100`.

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given the suite, then it contains the five cases of table A with the listed ids, inputs, expectations and `statements`, status `active`, `extensions` `[]`.
- [ ] AC-2: Given A1 and A2, then a test checks that each input differs from its PROJ-14 source object in exactly the described place.
- [ ] AC-3: Given A3, then a test checks that the report body differs from the baseline body only by the undeclared E1 `coverage`, and that without it the record satisfies the requirement.
- [ ] AC-4: Given A4, then a test checks that the indexed profile bytes differ from the original, are JCS-equal to it, and carry their own digest, and that the original digest is in no index entry.
- [ ] AC-5: Given A5, then a test checks that the decision payload is a valid FIT `FitnessDecision` (validated like a PROJ-14 decision) and its JWS header is that of a report of the trusted issuer.
- [ ] AC-6: Given any new case, then `specRefs` names the deciding sections and `description` states the rule and the expected result in one or two sentences.

**Runner**
- [ ] AC-7: Given an evaluator result whose `decidedAt` precedes the request's valid `evaluatedAt`, or is not a valid timestamp, then the case fails with a message naming 11-1; given a request without a valid `evaluatedAt`, then the check is skipped.
- [ ] AC-8: Given an evaluator result containing an E2 or E4 code that the request does not declare, then the case fails with a message naming 11-6.
- [ ] AC-9: Given the PROJ-5 fake adapter, then unit tests cover both checks passing, failing and (11-1) skipped; the documentation states both checks.

**Mapping and gate**
- [ ] AC-10: Given the inventory and the cases, then 13-7 has no justification and is named by the three unavailable-input cases, 2.2-2 has the `not-observable` justification, and `evaluator-threshold-pass-001` and `evaluator-e2e-appendix-a-request-001` name 11-1 and 11-6.
- [ ] AC-11: Given `off-conformance coverage`, then no core MUST statement is a gap, the gate value is 100.0, and `.factory/setup.json` and CI run it with `--fail-under 100`.

**Suite**
- [ ] AC-12: Given the repository, when `generate`, `check` and `coverage --fail-under 100` run, then all exit `0`, and the fake adapter passes every case.
- [ ] AC-13: Given the factory's pull request, then its body contains a table of the five cases (id, change, expected result, statements), the two runner checks and the coverage summary, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: An adapter writes `decidedAt` equal to `evaluatedAt` → the 11-1 check passes (MUST NOT precede).
- EC-2: A request whose `evaluatedAt` is invalid (e.g. a validator-style time defect in an evaluator case) → the 11-1 check is skipped for that case.
- EC-3: A decision for an INVALID_REQUEST case whose request has a valid `evaluatedAt` → the 11-1 check applies.
- EC-4: An adapter adds an `X_`-prefixed code → not an extension code of §11; the 11-6 check ignores it (the closed-list rules of PROJ-6 decide).
- EC-5: An adapter accepts the signed decision in A5 and returns FIT → the case fails on result, requirement outcome and the missing exclusion.
- EC-6: An adapter resolves A4's profile by JCS equality → it returns a completed decision instead of INVALID_PROFILE and the case fails.

## Technical Requirements (optional)
- Expected results come from the specification text only; no implementation is run to obtain them.
- New signed inputs are generated, not committed (RFC 6979), like every other report.

## Open Questions
- [ ] _none_

## Product Decisions
- Scope: five new cases (3-2, 5.1-4, 4.1-3, 4.3-1, 11-8), two runner checks (11-1, 11-6), 13-7 mapped to the unavailable-input cases, 2.2-2 justified as not observable in the core; gate raised to 100; extension gaps stay out (2026-12-04).
- A failed runner check fails the case; two representative cases name 11-1 and 11-6, and the documentation states that the checks run on every evaluator case; the PROJ-12 coverage model is unchanged (2026-12-04).
- The `decidedAt` check applies whenever the request has a valid `evaluatedAt`, also for error decisions; otherwise it is skipped (2026-12-04).
