# PROJ-11: End-to-End Cases: Appendix A and the Guides

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-3, PROJ-4, PROJ-5: case format, generator, runner. This feature extends the generator and `check` for vendored examples (see "Vendored Examples").
- PROJ-6 to PROJ-10 and PROJ-14: the conventions of the four classes, which these cases follow.
- Specification: the exact bytes of the worked examples in `off-specification` under `spec/0.3/examples/` (Apache-2.0), Appendix A, and the guides "Checking INSPIRE conformity of a road network", "Selecting orthoimagery for tree-vitality training data" and "Checking clinical trial data before an FDA submission".

## User Stories
- As an **implementer** I want the specification's own worked examples as conformance cases, so that my implementation reproduces the documented decisions from the published bytes.
- As **off-core** I want the examples to run through my adapter in all four classes, so that the suite checks the same bytes my own end-to-end tests use.
- As a **specification editor** I want an example that contradicts the current text to show up as a failing or disputed case, so that examples and text stay consistent.

## Out of Scope
- The clinical-trial example outside the evaluator class: it declares E1, E2 and E4, so its objects, reports and credentials belong to future extension classes. In the evaluator class it gives two error cases (UNSUPPORTED_EXTENSION).
- Reproducing the clinical-trial decisions themselves (status lists, evidence and four definitions are not published; the example README says so).
- Changing the examples: they are vendored unchanged; a defect is raised on `off-specification`.
- Report accounting (off-specification#25).

## Vendored Examples
- The examples `appendix-a`, `inspire-road-network`, `tree-vitality-orthoimagery` and `clinical-trial-submission` are copied unchanged from `off-specification` `spec/0.3/examples/` at a pinned commit (`6caf96d`, the latest commit changing the examples) into one vendored folder of this repository, together with a source note (repository, commit, path, date) and the Apache-2.0 notice. Only a person updates the copy, with a sync script; no submodule and no download during `generate`, `check` or `run`.
- The examples' signed reports are generated, not committed, as in the specification: the generator signs each example credential (JCS payload, RFC 6979) with the example's published `TEST-ONLY` key, so the JWS bytes equal those whose digests the example requests and indexes pin.
- `check` allows committed private JWKs only for the published `TEST-ONLY-*.private.jwk.json` files of the vendored folder; anywhere else they stay a finding (PROJ-4), and no JWS is committed anywhere.
- The vendored files keep Apache-2.0; the cases built from them are licensed like every case (CC-BY-SA-4.0) and name the source.

## Cases

All cases are status `active` and `extensions` `[]`, use the exact vendored bytes and their digests, and name the example and its section or guide in `specRefs` and `description`. Ids follow the pattern `<class>-e2e-<example>-<object>-001` (examples `appendix-a`, `inspire`, `tree-vitality`, `clinical`).

### A. Evaluator: the documented decisions (8 cases)

| # | Example | Request | Documented result |
|---|---|---|---|
| A1 | Appendix A | `request.json` | `completed`, FIT |
| A2 | INSPIRE road network | `requests/2026-03-23-geobasis-tn-ro.json` | `completed`, NOT_FIT |
| A3 | INSPIRE road network | `requests/2026-05-15-geobasis-tn-ro.json` | `completed`, FIT |
| A4 | Tree vitality | `requests/2026-11-16-a.json` | `completed`, NOT_ASSESSABLE |
| A5 | Tree vitality | `requests/2026-11-16-b.json` | `completed`, NOT_FIT |
| A6 | Tree vitality | `requests/2026-11-27-a.json` | `completed`, FIT |
| A7 | Clinical trial | `requests/aur-301-2026-11-13.json` | `error`, `result` null, errors UNSUPPORTED_EXTENSION (core class; the documented NOT_ASSESSABLE needs E1, E2, E4) |
| A8 | Clinical trial | `requests/aur-301-2026-11-20.json` | `error`, `result` null, errors UNSUPPORTED_EXTENSION (the documented FIT needs E1, E2, E4) |

For A1–A6 the expectation is taken from the example's documented decision (`expected-decision.json` or `expected-decisions/*.json`): `evaluationStatus`, `result`, every requirement's `outcome`, its `reasons` as `mustInclude`, the exact `acceptedTrace`, and every documented `excludedTrace` entry with its reasons as an exclusion that must appear. The authorized policy is the example's trust policy; `supportedDefinitions` lists every definition of the example's profile. A1 names the Appendix A completeness definition in `requiresDomainSupport` (its consistency rule of §7.3 needs a domain check); the guides' definitions need only the generic checks.

### B. Verifier: every signed report of the core examples (7 cases)

| # | Example | Report | Policy | Expected |
|---|---|---|---|---|
| B1 | Appendix A | `report.jwt` | `trust-policy.json` | `accepted: true` |
| B2–B4 | INSPIRE road network | the three reports | the example's policy | `accepted: true` |
| B5–B7 | Tree vitality | the three reports | the example's policy | `accepted: true` |

### C. Issuer: every credential of the core examples (7 cases)

For each report of B1–B7: `sign` with the credential's report body, `id`, `issuer`, `validFrom`, `validUntil` (when present), `kid` and the example's published key; the expected header has that `kid`, the expected payload is the example's `*.credential.json`.

### D. Validator: every object of the core examples (37 cases)

Every object below is `valid: true` with its `type`:

| Example | Objects |
|---|---|
| Appendix A (7) | 2 definitions, profile, trust policy, request, report credential, documented decision |
| INSPIRE road network (13) | 4 definitions, profile, trust policy, 2 requests, 3 report credentials, 2 documented decisions |
| Tree vitality (17) | 6 definitions, profile, trust policy, 3 requests, 3 report credentials, 3 documented decisions |

## Acceptance Criteria

**Vendored examples**
- [ ] AC-1: Given the vendored folder, then it holds the four examples byte-identical to `off-specification` `spec/0.3/examples/` at the pinned commit, a source note naming repository, commit, path and date, and the Apache-2.0 notice; a test compares every file with the digests of the examples' `artifacts.json` and with a committed list of file digests.
- [ ] AC-2: Given a sync script, when a person runs it with a commit, then it replaces the vendored copy with that commit's examples and updates the source note; no other command downloads anything.
- [ ] AC-3: Given `off-conformance generate`, then every example report is signed with its example's published key (JCS payload, RFC 6979), and the resulting JWS bytes have exactly the digests the example's `artifacts.json` and requests pin.
- [ ] AC-4: Given `check`, then the published `TEST-ONLY-*.private.jwk.json` files of the vendored folder are no finding, a private JWK anywhere else still is, and no JWS is committed.

**Cases**
- [ ] AC-5: Given the suite, then it contains exactly the 59 cases of the tables (8 evaluator, 7 verifier, 7 issuer, 37 validator) with ids following the pattern, status `active`, `extensions` `[]`.
- [ ] AC-6: Given A1–A6, then a test derives each expectation from the example's documented decision (status, result, outcomes, reasons, exact `acceptedTrace`, every documented `excludedTrace` entry) and finds no difference to the case's `expected`.
- [ ] AC-7: Given A1, then `requiresDomainSupport` names the Appendix A completeness definition; given A2–A8, then `requiresDomainSupport` is absent.
- [ ] AC-8: Given A7 and A8, then they expect `error`, `result` null and UNSUPPORTED_EXTENSION, and `description` says that the documented decision needs E1, E2 and E4.
- [ ] AC-9: Given B1–B7 and C1–C7, then each uses the example's exact report bytes, policy and credential; C's expected payload is byte-identical to the example's `*.credential.json` after JCS.
- [ ] AC-10: Given D, then every listed object of the three core examples has exactly one validator case with the matching `type`.
- [ ] AC-11: Given any case, then `specRefs` names the deciding sections and `description` names the example (Appendix A or the guide) in one or two sentences.

**Suite**
- [ ] AC-12: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`.
- [ ] AC-13: Given the fake adapter of PROJ-5 configured to return exactly the expected results, when `off-conformance run` runs on the suite, then all 59 cases and every other case pass.
- [ ] AC-14: Given the factory's pull request, then its body contains a table of all 59 cases with id, example, object and expected result, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: A vendored example contradicts the current specification text (e.g. it predates a later decision such as the closed code list or the time order of the report body) → the factory raises it in its issue; the affected case becomes `disputed` with an `off-specification` issue, and the example is not edited.
- EC-2: Regenerating the reports gives other bytes than the pinned digests → `generate` fails with the example and report named (the examples are byte-reproducible by RFC 6979).
- EC-3: An adapter without a plug-in for the Appendix A definition → A1 is skipped ("definition support"), as for any case with `requiresDomainSupport`.
- EC-4: Two examples use the same artifact `id` → no conflict: every case has its own index.

## Technical Requirements (optional)
- Expected results come from the specification's documented decisions and text only; no implementation is run to obtain them.
- The vendored copy is never edited by hand.

## Open Questions
- [ ] _none_

## Product Decisions
- The examples are vendored byte-exactly from a pinned `off-specification` commit, like off-core does; the generator signs with the published TEST-ONLY keys, which `check` allows only in the vendored folder, so the cases use the specification's own bytes and digests (2026-12-04).
- The examples feed all four classes: 8 evaluator, 7 verifier, 7 issuer and 37 validator cases; the validator cases cover the Appendix A objects deferred by PROJ-14 (2026-12-04).
- The clinical-trial example appears only as two evaluator error cases (UNSUPPORTED_EXTENSION in the core class); its extension objects belong to future extension classes (2026-12-04).
- A contradiction between an example and the current text is raised on `off-specification`, never fixed in the vendored copy (2026-12-04).
