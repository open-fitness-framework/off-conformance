# Design: PROJ-7 Verifier Cases: Signature and JWS Adversarial Set

**Spec:** [spec.md](spec.md)

## A) Components
```
fixtures/                                  shared sources of PROJ-6, reused unchanged
+-- credentials/baseline.credential.json   the credential every verifier case signs (issuer-a)
+-- policies/baseline.json                 the trust policy of every case except A8
+-- definitions/*.json                     needed only because the policy and the credential pin
|                                          their digests (outputs with index false, not inputs)
+-- README.md                              gains the key issuer-a-2 and a short verifier section

cases/core-verifier/<id>/                  41 cases, one defect each
+-- src/manifest.json                      the report: baseline credential, signing key, kid,
|                                          nonce mode and at most one PROJ-4 operation (D2 sets
|                                          the four JWT claims as one defect); the policy
+-- src/case.json                          title, description (the rule and why), specRefs,
|                                          inputs (report, trustPolicy), expected
+-- src/trust-policy.json                  only in A8: issuer-a with key-1 and key-2
+-- case.json, artifacts.json, .gitignore, report.credential.json   generated, committed
+-- report.jwt, trust-policy.json copy, definitions/*                 generated, git-ignored

tests/examples/valid/cases/core-verifier/verifier-invalid-time-001   replaces
                                           verifier-expired-report-001: a credential whose
                                           validUntil is before validFrom, INVALID_TIME (no clock)
docs/adapter-protocol.md                   verify: no clock, only the credential's own time order
docs/case-format.md, docs/generator.md     verifier examples follow the new example case

tests/test_core_verifier_cases.py          the suite-level guarantees of this feature:
                                           41 ids and expected results (AC-1), specRefs and
                                           descriptions (AC-2), one-defect diff against A1 (AC-3),
                                           signatures with cryptography (AC-4, AC-5, AC-6),
                                           rule coverage list (AC-7), fake adapter run (AC-11),
                                           committed outputs not git-ignored, .example names only
```

## B) Data Model
**Every case** has the same two inputs: `report` (the JWS, id `https://issuer-a.example/reports/baseline.jwt`, file `report.jwt`) and `trustPolicy` (`https://policies.example/roads/baseline`, file `trust-policy.json`). A8 pins its own policy id `https://policies.example/roads/issuer-a-two-keys`.

**The baseline (A1)** is the PROJ-6 baseline credential signed by `issuer-a` with `kid` `https://issuer-a.example#key-1`, RFC 6979 nonce, no operation. Every other case changes exactly one thing relative to A1:

| Group | How the defect is built |
|---|---|
| A (accept) | nonce mode (`label:`, `short-r`, `short-s`), `high-s`, literal non-JCS payload bytes, literal header bytes with another member order, key `issuer-a-2` with a two-key policy |
| B (JOSE) | one header operation before signing (the signature stays valid over the changed header), or one signature/segment/base64url operation after signing; B23 and B24 sign with `forger` under issuer-a's `kid` |
| C (trust) | C1 a `kid` the policy does not list; C2 issuer `issuer-x` with its own key; C3 issuer `issuer-b` with issuer-a's key and `kid` |
| D (payload shape) | one payload operation before signing, so the signature is valid |

**Expected results:** A: `{"accepted": true}`. B, C, D: `accepted: false` with exactly the listed code under `mustInclude` and nothing under `mustNotInclude` (EC-3, EC-4, EC-5: further codes are shown for information).

**specRefs:** every case names `8.1`; C adds `8.2` (key and issuer matching); D adds `6.1` (credential shape) and `6.3` (INVALID_VALUE / INVALID_TIME); duplicate members (B14, D3) add `4.1`; A8 adds `8.2`.

**Base64url placement (EC-2):** the header and payload segments encode ASCII JSON without `>`, `?` or `~`, so they never contain `-` or `_`. B16 (standard alphabet) and B17 (non-canonical bits) therefore use the signature segment (86 characters, always with unused bits; the deterministic signature contains both `-` and `_`). B15 pads the header (107 characters), B18 puts a space into the payload.

## C) Technical Decisions
- **One case = baseline + one operation.** The PROJ-4 operations already produce exactly one defect each; no new generator feature is needed. Readable `report.credential.json` files are committed next to each JWS (except A6 and D3, whose payload is literal bytes).
- **C2 and C3 change only the `issuer` of the baseline** (`payload-set`), so the AC-3 test sees one changed payload member plus, for C2, the key and `kid`. A separate credential with other ids would hide the one defect among unrelated differences.
- **Literal payloads (A6, D3)** contain the digest of `completeness-1.json` as text, because placeholders are not replaced in `payload-bytes`. The AC-3 test checks that their JSON equals the A1 payload (A6) or A1 plus one duplicated member (D3), so a changed fixture cannot slip through.
- **B14 and D3 duplicate a member with the same value**: a lenient parser that keeps the last value would see a perfectly valid report, so only duplicate detection rejects it.
- **B22 tampers `validUntil`** (a later end of validity): a realistic attack, and the only change to the payload.
- **B24 uses `forger`'s key** as the foreign `jwk`: it is not in the policy, and no new key name is needed.
- **Coverage (AC-7):** `case.json` has no tag member, so the "description tag" is a fixed phrase. The test module holds the committed list of rules (the twelve §8.1 rules named in AC-7 and the verifier items of briefing §4.2), each with its phrase; a rule is covered when an active `core-verifier` case's description contains the phrase. An uncovered rule is named in the failure. "Invalid key types" (§8.1) is a policy-level rule left to PROJ-8 (approved assumption).
- **Clock-free example:** the example verifier case becomes `verifier-invalid-time-001` (validUntil before validFrom → INVALID_TIME, INVALID_SIGNATURE must not appear). It keeps the shape of the old example (signed report, policy, one required code, one forbidden code), so the tests of PROJ-3 to PROJ-5 that use it only change the id and the code. The evaluator examples keep EXPIRED: they have an `evaluatedAt` (approved assumption: AC-9 covers verifier examples).
- **Sources are written by hand-reviewed files,** not by a committed build script: every `src/case.json` and `src/manifest.json` is readable on its own, like the PROJ-6 cases.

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
- **Decision:** C2/C3 change only `issuer` of the baseline | **Alternative:** separate credentials of issuer-x / issuer-b with their own ids | **Trade-off:** the report id stays under issuer-a.example, but AC-3 can check a single changed member (2026-12-02)
- **Decision:** coverage tags are fixed phrases in descriptions, the rule list lives in the test | **Alternative:** a new `tags` member in `case.json` | **Trade-off:** no schema change; descriptions must use the phrases (2026-12-02)
- **Decision:** base64url defects of B16/B17 on the signature segment | **Alternative:** a nonce label that puts `-`/`_` into another segment | **Trade-off:** header and payload of ASCII JSON can never contain them, so the signature is the only place (2026-12-02)
- **Decision:** expected codes only under `mustInclude` | **Alternative:** forbid INVALID_SIGNATURE in C and D | **Trade-off:** EC-4/EC-5 allow additional codes; a stricter case would go beyond §8.1 (2026-12-02)
