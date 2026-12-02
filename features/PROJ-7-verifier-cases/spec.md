# PROJ-7: Verifier Cases: Signature and JWS Adversarial Set

**Status:** Planned
**Created:** 2026-12-02

## Dependencies
- PROJ-3, PROJ-4, PROJ-5: case format, generator (keys, nonce modes, adversarial operations), runner.
- PROJ-6: the shared fixture world (`fixtures/`: keys `issuer-a`, `issuer-b`, `issuer-x`, `forger`, the baseline credential and trust policy) is reused.
- Specification: §8.1 with the rejection codes of [off-specification#26](https://github.com/open-fitness-framework/off-specification/issues/26) and their separation by level in [off-specification#30](https://github.com/open-fitness-framework/off-specification/pull/30) (JOSE level → INVALID_SIGNATURE; payload outside the credential shape → INVALID_VALUE or INVALID_TIME as in §6.3; issuer or key not in the policy → UNTRUSTED_ISSUER).

## User Stories
- As an **implementer of an OFF verifier** I want one case for every rejection rule of §8.1 and for every valid variation a verifier must accept, so that I know my verifier neither accepts a broken report nor rejects a valid one.
- As **off-core** I want these cases to run through my adapter's `verify`, so that differences in JOSE handling surface as failing cases.
- As a **reviewer** I want every case to have exactly one defect and to explain which rule it tests, so that a failure points to one rule.

## Out of Scope
- Anything that needs an evaluation time: EXPIRED, NOT_YET_VALID, STALE_ASSESSMENT (`verify` has no evaluation time and adapters have no clock; evaluator cases PROJ-6, PROJ-10).
- Detailed validation of the report body's content (records, typed values, units, evidence references): validator cases (PROJ-8).
- Invalid trust policies (`POLICY_UNAVAILABLE`): validator cases (PROJ-8).
- Issuer cases (PROJ-9).
- Running off-core's adapter against the cases (a separate step after the merge).

## Fixtures
- Reuses the PROJ-6 fixtures: keys `issuer-a`, `issuer-b`, `issuer-x`, `forger`; the baseline credential (issued by `issuer-a`); the baseline trust policy.
- One new key `issuer-a-2` (`kid` `https://issuer-a.example#key-2`), listed as a second key of `issuer-a` only in the policy of case A8.
- Every case's inputs are `report` (the JWS, generated) and `trustPolicy`, as `core-verifier` requires.

## Cases

All cases are `core-verifier`, status `active`, `specRefs` naming §8.1 (and §8.2 or §6.3 where they decide). Every rejected variant has exactly one defect (PROJ-4: header and payload operations before signing, signature and segment operations after). Expected codes go under `mustInclude`; a case expecting `accepted: true` fails on any reported reason.

### A. Must accept (`accepted: true`)

| # | Case id | Variant |
|---|---|---|
| A1 | `verifier-baseline-rfc6979-001` | Baseline credential, RFC 6979 signature |
| A2 | `verifier-nonce-label-001` | Same credential, non-RFC 6979 nonce (`label:`) |
| A3 | `verifier-short-r-001` | Signature whose `r` has a leading zero byte (`short-r`) |
| A4 | `verifier-short-s-001` | Signature whose `s` has a leading zero byte (`short-s`) |
| A5 | `verifier-high-s-001` | `s` replaced by `n − s` (`high-s`) |
| A6 | `verifier-payload-not-jcs-001` | Payload is the credential indented (not JCS), signed as it is (`payload-bytes`) |
| A7 | `verifier-header-member-order-001` | The four header members in another order (`header-bytes`) |
| A8 | `verifier-second-policy-key-001` | Signed with `issuer-a-2`; the policy lists `issuer-a` with two keys |

### B. JOSE level (`accepted: false`, INVALID_SIGNATURE)

| # | Case id | Variant |
|---|---|---|
| B1 | `verifier-alg-none-001` | `alg: none`, empty signature |
| B2 | `verifier-alg-hmac-001` | `alg: HS256`, HMAC keyed with the issuer's public key bytes |
| B3 | `verifier-alg-es384-001` | Header `alg: ES384` over an ES256 signature (algorithm not negotiated) |
| B4 | `verifier-der-signature-001` | Signature in ASN.1 DER |
| B5 | `verifier-signature-truncated-001` | 63 signature bytes |
| B6 | `verifier-signature-extended-001` | 65 signature bytes |
| B7 | `verifier-header-unknown-member-001` | Extra header member (e.g. `x5u`) |
| B8 | `verifier-header-crit-001` | `crit` header member |
| B9 | `verifier-header-b64-false-001` | `b64: false` |
| B10 | `verifier-typ-missing-001` | No `typ` |
| B11 | `verifier-typ-wrong-001` | `typ: JWT` |
| B12 | `verifier-cty-missing-001` | No `cty` |
| B13 | `verifier-cty-wrong-001` | `cty: json` |
| B14 | `verifier-header-duplicate-member-001` | `alg` twice in the protected header |
| B15 | `verifier-b64-padding-001` | `=` padding in a segment |
| B16 | `verifier-b64-standard-alphabet-001` | `+` or `/` instead of `-` or `_` |
| B17 | `verifier-b64-noncanonical-bits-001` | Non-zero trailing bits in the last base64url character |
| B18 | `verifier-b64-whitespace-001` | Whitespace inside a segment |
| B19 | `verifier-segments-two-001` | Two segments |
| B20 | `verifier-segments-four-001` | Four segments |
| B21 | `verifier-payload-reformatted-001` | Payload segment replaced by an indented form of the same JSON after signing |
| B22 | `verifier-payload-tampered-001` | One payload value changed after signing |
| B23 | `verifier-wrong-signing-key-001` | `issuer-a`'s `kid`, signed by `forger` |
| B24 | `verifier-embedded-jwk-001` | `jwk` header member with a foreign key, signed by that key, `kid` of `issuer-a` (the key delivered in the report must not be trusted) |

### C. Trust (`accepted: false`, UNTRUSTED_ISSUER)

| # | Case id | Variant |
|---|---|---|
| C1 | `verifier-kid-not-in-policy-001` | `issuer-a` credential, `kid` `https://issuer-a.example#key-9` (no such key in the policy) |
| C2 | `verifier-issuer-not-in-policy-001` | Credential of `issuer-x`, signed with its own key |
| C3 | `verifier-kid-of-other-issuer-001` | Credential of `issuer-b`, signed with `issuer-a`'s key and `kid` |

### D. Payload shape (`accepted: false`, validly signed)

| # | Case id | Variant | Code |
|---|---|---|---|
| D1 | `verifier-vc-wrapper-001` | Credential wrapped as `{"vc": …}` | INVALID_VALUE |
| D2 | `verifier-jwt-claims-001` | Registered JWT claims `iss`, `iat`, `exp`, `nbf` added | INVALID_VALUE |
| D3 | `verifier-payload-duplicate-member-001` | A member twice in the payload | INVALID_VALUE |
| D4 | `verifier-proof-member-001` | An embedded `proof` member | INVALID_VALUE |
| D5 | `verifier-missing-member-001` | `credentialSubject` removed | INVALID_VALUE |
| D6 | `verifier-validity-order-001` | `validUntil` before `validFrom` | INVALID_TIME |

## Acceptance Criteria

**Cases**
- [ ] AC-1: Given `cases/core-verifier/`, then it contains exactly the 41 cases of the tables, each with the listed id, status `active`, and the listed expected result.
- [ ] AC-2: Given any case, then `specRefs` names §8.1 and every further deciding section, and `description` states in one or two sentences which rule the case tests and why the result follows.
- [ ] AC-3: Given every case in groups B, C and D, then its JWS differs from the valid baseline JWS of A1 in exactly the one described respect (checked by a test that decodes both and compares header, payload and signature).
- [ ] AC-4: Given every case in groups A, D and C2/C3, then its signature verifies with `cryptography` under the key that signed it; for every case in group A, under the key the policy lists for its `kid`.
- [ ] AC-5: Given case B24, then the policy contains the `kid`, the header contains a `jwk` that is not the policy's key, and the signature verifies only with that embedded key.
- [ ] AC-6: Given case A8, then its policy lists two keys for `issuer-a` and the report's `kid` is the second.

**Coverage**
- [ ] AC-7: Given a committed list of the §8.1 rejection rules (`alg` `none`, HMAC, unnegotiated algorithms, unknown header members, malformed encodings, duplicate JSON members, payloads outside the credential shape, DER signatures, a key delivered by the report, legacy `vc` wrapper, registered JWT claims, embedded `proof`) and of the verifier items of briefing §4.2, when the test suite runs, then each appears in at least one active case's `specRefs` or description tag, and the test names any uncovered item.

**Protocol and examples**
- [ ] AC-8: Given `docs/adapter-protocol.md`, then the `verify` result's `accepted` no longer lists "times" as checked against a clock; it says that only time fields that must be consistent within the credential are checked (e.g. `validUntil` after `validFrom`), and that expiry relative to an evaluation time is not part of `verify`.
- [ ] AC-9: Given the example verifier case under `tests/examples/` and the examples in `docs/case-format.md` and `docs/generator.md`, then none of them expects a time-dependent code (EXPIRED, NOT_YET_VALID, STALE_ASSESSMENT); `verifier-expired-report-001` is replaced by a clock-free example, and every test that referred to it still passes.

**Suite**
- [ ] AC-10: Given the repository, when `off-conformance generate` and then `off-conformance check` run, then both exit `0`, and no JWS or private key is committed.
- [ ] AC-11: Given the fake adapter of PROJ-5 configured to return exactly the expected results, when `off-conformance run` runs on the suite, then all 41 verifier cases and the 29 evaluator cases pass.
- [ ] AC-12: Given the factory's pull request, then its body contains a table of all 41 cases with id, variant, expected result and deciding section, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: A variant would need two defects to be built (e.g. ES384 needs a header change and keeps the ES256 signature) → the case description names the single rule it tests; the generator's "one defect" rule holds per operation.
- EC-2: A base64url defect cannot be placed in a segment (e.g. no `-` or `_` in the signature for B16) → the case uses a segment where it can be placed, or a nonce label that produces one; the variant must really contain the defect (AC-3).
- EC-3: B24 could also be seen as a trust problem → the expected code is INVALID_SIGNATURE (extra header member, signature not verifying with the policy key); UNTRUSTED_ISSUER may additionally appear and is shown for information.
- EC-4: C3: the signature is valid for `issuer-a`'s key but the credential names `issuer-b` → UNTRUSTED_ISSUER (the policy entry of `issuer-b` does not contain that `kid`), not INVALID_SIGNATURE; INVALID_SIGNATURE is not required and not forbidden.
- EC-5: An implementation reports several codes for one variant (e.g. INVALID_SIGNATURE and INVALID_VALUE for a reformatted payload) → only the expected code is required; the others are shown as additional codes.

## Technical Requirements (optional)
- Expected results come from the specification text only; no implementation is run to obtain or check them.
- Variants are built with the PROJ-4 operations and nonce modes; no JWS or private key is committed.

## Open Questions
- [ ] _none_

## Product Decisions
- 41 cases in four groups: must accept, JOSE level, trust, payload shape (2026-12-02).
- `verify` has no evaluation time; time-dependent codes are evaluator territory, and the protocol document and examples are corrected accordingly (2026-12-02).
- Codes by level as in off-specification#30: JOSE level → INVALID_SIGNATURE, payload outside the credential shape → INVALID_VALUE / INVALID_TIME, issuer or key not in the policy → UNTRUSTED_ISSUER (2026-12-02).
- A key delivered in the report (B24) expects INVALID_SIGNATURE: the extra header member alone is a JOSE-level rejection (2026-12-02).
- The PROJ-6 fixtures are reused; only one new key name (`issuer-a-2`) is added (2026-12-02).
