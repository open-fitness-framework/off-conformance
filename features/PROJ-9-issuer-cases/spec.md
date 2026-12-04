# PROJ-9: Issuer Cases

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-3 (case format: issuer inputs and `expected` with `protectedHeader` and `payload`), PROJ-4 (generator: name-derived private test keys in `keys/TEST-ONLY-<name>.private.jwk.json`), PROJ-5 (runner: header compared as a JSON object, payload after JCS, the fixed §8.1 checks).
- PROJ-6 fixture world: the baseline report body and credential, the keys `issuer-a`, `issuer-a-2` and `issuer-b`; PROJ-14: the full report body.
- Specification: §6.1 (credential structure), §8.1 (baseline signature binding), §4.1 (identifiers compared as exact strings).

## User Stories
- As an **implementer of an OFF report issuer** I want cases that give me a report body, an issuer, validity times, a `kid` and a test key, so that I can check that my secured report is exactly the credential and JWS that §6.1 and §8.1 require.
- As **off-core** I want these cases to run through my adapter's `sign`, so that differences in credential assembly or encoding surface as failing cases.
- As a **reviewer** I want every case to differ from the baseline case in one described place, so that a failure points to one rule.

## Out of Scope
- Negative issuer cases (an adapter refusing to sign an invalid body): the adapter protocol has no refusal result (PROJ-3 decision).
- Extensions, e.g. E4 `credentialStatus`.
- An issuer–verifier round trip (the issued JWS accepted by the same adapter's `verify`): each class is tested on its own; a round trip would need a protocol change.
- Comparing signature bytes: ES256 signatures are randomised unless RFC 6979 is used, so the runner verifies them instead. Low-S is not required (§8.1 does not require it; the verifier accepts high-S, PROJ-7 A5).
- Changes to the runner or the case format: PROJ-5 already implements the issuer comparison.

## Inputs and Expectations
Every case gives the `sign` inputs of PROJ-3: `reportBody` (ArtifactRef), `id`, `issuer`, `validFrom`, optional `validUntil`, `kid` and `privateKey` (ArtifactRef of a generated test key). It expects:
- `protectedHeader`: exactly `{"alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": <inputs.kid>}`;
- `payload`: an ArtifactRef to the expected credential in the case's index: `@context` (VC v2 context, then the fixed inline context of §6.1), the input `id`, `type` `["VerifiableCredential", "OffFitnessReportCredential"]`, the input `issuer`, `validFrom` and `validUntil` (absent when the input has none), and `credentialSubject` with `id` equal to the body's `subject.snapshotId`, `type` `OffAssetSnapshot` and `offReport` equal to the input body.

**Baseline:** `issuer-baseline-001` signs `fixtures/report-bodies/baseline.json` as `https://issuer-a.example/reports/baseline`, issuer `https://issuer-a.example`, `validFrom` `2026-06-10T10:00:00Z`, `validUntil` `2027-06-10T10:00:00Z`, `kid` `https://issuer-a.example#key-1` with key `issuer-a`; its expected payload is `fixtures/credentials/baseline.credential.json`.

## Cases

All cases are `core-issuer`, status `active`, `extensions` `[]`. Every other case differs from the baseline case in the one place listed; the expected credential differs from the baseline credential only where that change requires.

### A. Credential assembly (§6.1, §8.1)

| # | Case id | Change against the baseline | Expected in addition |
|---|---|---|---|
| A1 | `issuer-baseline-001` | – | Payload equals the baseline credential |
| A2 | `issuer-no-valid-until-001` | No `validUntil` input | The credential has no `validUntil` member (not `null`) |
| A3 | `issuer-second-issuer-001` | Issuer `https://issuer-b.example`, `kid` `https://issuer-b.example#key-1`, key `issuer-b`, report id `https://issuer-b.example/reports/baseline` (one change: another issuer signs) | Header `kid` and credential `issuer`/`id` of issuer-b |
| A4 | `issuer-second-key-001` | `kid` `https://issuer-a.example#key-2`, key `issuer-a-2` | Header `kid` is the input `kid` |

### B. Body carried unchanged (§6.1 `offReport` as `@json`)

| # | Case id | Report body | Expected in addition |
|---|---|---|---|
| B1 | `issuer-full-body-001` | The PROJ-14 full report body (every optional core member) | `offReport` equals it, every optional member kept |
| B2 | `issuer-unicode-001` | A `limitations` entry with non-ASCII characters (`ß`, `é`, a character outside the Basic Multilingual Plane) and characters JSON must escape (a quotation mark, a backslash, a control character) | The strings are unchanged |
| B3 | `issuer-integer-edges-001` | `details` with `9007199254740991`, `-9007199254740991` and `0` | The numbers are unchanged integers |
| B4 | `issuer-decimal-trailing-zeros-001` | Measurement value `"0.980"` | The value stays `"0.980"` (no normalisation, §4.2) |
| B5 | `issuer-empty-containers-001` | Manual assessment with `tools` `[]`, a record with `parameters` `{}` and `details` `{}`, `evidence` `[]`, `limitations` `[]` | Empty arrays and objects are kept, not dropped |

### C. Identifiers copied verbatim (§4.1, §6.1)

| # | Case id | Change against the baseline | Expected in addition |
|---|---|---|---|
| C1 | `issuer-snapshot-id-verbatim-001` | Body `subject.snapshotId` with a query, percent-encoding and a trailing slash (`https://data.example/roads/snapshots/2026-06-01/?v=%7E1`) | `credentialSubject.id` is exactly that string |
| C2 | `issuer-report-id-verbatim-001` | Report `id` with a query and percent-encoding (`https://issuer-a.example/reports/baseline?rev=%7E2`) | Credential `id` is exactly that string |

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given `cases/core-issuer/`, then it contains exactly the 11 cases of the tables, each with the listed id, status `active`, `extensions` `[]` and the inputs of PROJ-3.
- [ ] AC-2: Given any case, then `specRefs` names §6.1 and §8.1 (and §4.1 or §4.2 where they decide), and `description` states the rule and why the expected credential follows in one or two sentences.
- [ ] AC-3: Given A1, then its expected payload is byte-identical to `fixtures/credentials/baseline.credential.json` and its report body to `fixtures/report-bodies/baseline.json`.
- [ ] AC-4: Given every case except A1, then its inputs and its expected credential differ from A1 in exactly the place the tables describe (checked by a test on the parsed values).
- [ ] AC-5: Given every case, then a test checks that the expected credential is the §6.1 assembly of its inputs: the fixed `@context` and `type`, `id`, `issuer`, `validFrom`, `validUntil` (absent when not given), `credentialSubject.id` equal to the body's `subject.snapshotId`, `credentialSubject.type` `OffAssetSnapshot`, and `offReport` equal to the input body.
- [ ] AC-6: Given every case, then `expected.protectedHeader` is exactly `{"alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": <inputs.kid>}`, and the `kid` belongs to the key of `inputs.privateKey` as listed in `fixtures/README.md`.
- [ ] AC-7: Given the group B and C changes, then each keeps the body valid, checked by a test: B2's strings contain no lone surrogate, B3's numbers are integers in the §4.1 range, B4's value matches the decimal grammar of §4.2, B5's manual assessment has `mode` `earl:manual`, and C1/C2 are absolute HTTPS URIs without a fragment.
- [ ] AC-8: Given B2, then the body's bytes contain the listed characters (the non-BMP character as raw UTF-8, the control character escaped as `\u001f`).

**Keys and secrets**
- [ ] AC-9: Given `off-conformance generate`, then every case gets its private key at `keys/TEST-ONLY-<name>.private.jwk.json` (git-ignored), and no JWS and no private key is committed (`check` passes).

**Suite**
- [ ] AC-10: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`.
- [ ] AC-11: Given the fake adapter of PROJ-5 configured to sign each case with its key and expected credential, when `off-conformance run` runs on the suite, then all 11 issuer cases and every other case pass.
- [ ] AC-12: Given the factory's pull request, then its body contains a table of all 11 cases with id, change, expected result and deciding section, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: An adapter writes the header members in another order, or the payload with other whitespace or member order → the case passes (header compared as a JSON object, payload after JCS, PROJ-5).
- EC-2: An adapter produces a high-S signature → the case passes (§8.1 does not require low-S).
- EC-3: An adapter writes `"validUntil": null` in A2 → the case fails (the member must be absent).
- EC-4: An adapter normalises `"0.980"` to `"0.98"`, a percent-encoding or a trailing slash → the case fails (§4.1, §4.2: exact strings).
- EC-5: An adapter that writes the JWS with a trailing newline → the case fails by the PROJ-5 rules for the `sign` result (ASCII, no trailing newline).

## Technical Requirements (optional)
- Expected credentials come from the specification text only; no implementation is run to obtain or check them.
- Report ids and issuers stay under the `.example` names of the fixture world; every value is synthetic.

## Open Questions
- [ ] _none_

## Product Decisions
- Scope: 11 positive `core-issuer` cases in three groups (credential assembly, body carried unchanged, identifiers copied verbatim); no negative cases, no extensions, no issuer–verifier round trip (2026-12-04).
- The baseline issuer case reproduces the committed baseline credential, so the issuer class and the verifier and validator classes share one reference credential (2026-12-04).
- Each case changes one place against the baseline; A3 changes issuer, `kid`, key and report id together, because they are one change ("another issuer signs") (2026-12-04).
- Signatures are verified, not compared, and low-S is not required (2026-12-04).
