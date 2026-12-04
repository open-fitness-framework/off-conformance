# Design: PROJ-9 Issuer Cases

**Spec:** [spec.md](spec.md)

## A) Components
```
fixtures/                                     shared sources of PROJ-6 and PROJ-14, reused unchanged
+-- report-bodies/baseline.json               the body A1, A2, A3, A4 and C2 sign
+-- report-bodies/full.json                   the body B1 signs
+-- credentials/baseline.credential.json      A1's expected credential
+-- definitions/*.json                        copied only because a body pins their digests
|                                             (outputs with index false, not inputs of sign)
+-- README.md                                 gains a short "Issuer cases" section

cases/core-issuer/<id>/                       11 cases, one change each against A1
+-- src/manifest.json                         the report body, the private test key (generated,
|                                             git-ignored), the expected credential
+-- src/case.json                             title, description (the rule and why), specRefs,
|                                             the sign inputs, expected header and payload
+-- src/report-body.json                      only where the body changes (B2-B5, C1)
+-- src/expected-credential.json              every case except A1
+-- case.json, artifacts.json, .gitignore, committed readable outputs   generated, committed
+-- keys/TEST-ONLY-<name>.private.jwk.json, copies of fixtures          generated, git-ignored

tests/test_core_issuer_cases.py               the suite-level guarantees of this feature:
                                              11 ids and inputs (AC-1), specRefs and
                                              descriptions (AC-2), A1 bytes (AC-3), one-place
                                              diff against A1 (AC-4), §6.1 assembly (AC-5),
                                              header and kid-key binding (AC-6), body validity
                                              (AC-7), B2 bytes (AC-8), keys git-ignored (AC-9),
                                              fake adapter run on a generated copy (AC-11)
tests/test_core_{evaluator,verifier,validator}_cases.py
                                              their fake adapter runs move to a generated copy:
                                              signing needs the git-ignored keys
```

## B) Data Model
**Every case** has the same `sign` inputs:
- `reportBody`: ArtifactRef with the report id, file `report-body.json`;
- `id`, `issuer`, `validFrom`, `validUntil` (absent in A2), `kid`;
- `privateKey`: ArtifactRef `https://keys.example/test-only/<key name>`, file `keys/TEST-ONLY-<key name>.private.jwk.json`, produced by a `key` entry of the manifest.

**Expected:** `protectedHeader` `{"alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": <input kid>}` and `payload`, an ArtifactRef with the report id, file `expected-credential.json`.

**The baseline (A1)** signs the baseline body as `https://issuer-a.example/reports/baseline` with key `issuer-a`; its body and expected credential are copies of the shared fixtures, so their bytes are those of the fixtures (after the definition digest placeholder is resolved).

| Group | What changes against A1 | Body source | Credential source |
|---|---|---|---|
| A2 | `validUntil` input removed | shared baseline | case: no `validUntil` |
| A3 | issuer, `kid`, key `issuer-b`, report id under issuer-b | shared baseline | case: `id`, `issuer` |
| A4 | `kid` key-2, key `issuer-a-2` | shared baseline | shared baseline credential |
| B1 | full body | shared full body | case: `offReport` = full body |
| B2-B5 | one change in the body | case | case: `offReport` = that body |
| C1 | body `subject.snapshotId` | case | case: `credentialSubject.id` and `offReport` |
| C2 | report `id` input | shared baseline | case: `id` |

The body changes: B2 one string in the measurement record's `limitations`; B3 `details` with the three integers on the measurement record; B4 the measurement value `"0.980"`; B5 mode `earl:manual`, `tools` `[]`, `parameters` `{}` and `details` `{}` on the existing record (`evidence` and `limitations` are already `[]` in the baseline).

**specRefs:** every case names `6.1` and `8.1`; B3, C1 and C2 add `4.1` (integers, identifiers as exact strings), B4 adds `4.2` (decimal text kept), B2 adds `4.1` (strings in JSON).

## C) Technical Decisions
- **No new tooling.** The PROJ-4 generator already writes name-derived private keys (`key` entries, `core-issuer` only) and the PROJ-5 runner already compares header and payload; the fake adapter already signs with the case's key and expected payload.
- **A4 reuses the shared baseline credential.** Changing the key and `kid` does not change the credential (§6.1 does not put the `kid` into it), so A4's expected payload is the same file as A1's.
- **Case-specific sources are hand-reviewed files,** derived from the baseline fixtures and committed as `src/` files like the PROJ-7 and PROJ-14 cases, not produced by a committed build script. The tests re-derive each of them from A1 and the one described change, so a drifting file fails.
- **Artifact ids:** body and credential carry the report id, like the documented `core-issuer` example; they are distinct entries by digest. Keys get `https://keys.example/test-only/<name>`.
- **Fake adapter runs on a generated copy.** The runs of PROJ-6, PROJ-7 and PROJ-8 used the working tree, whose git-ignored files are absent on a fresh checkout. Signing needs the private keys, so every suite-wide fake adapter run now uses a generated copy (one shared helper).
- **Key-to-kid binding (AC-6)** is read from the key table in `fixtures/README.md`, so the test fails when a case uses a `kid` the fixture world does not give that key.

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
- **Decision:** B5 changes the existing measurement record (`parameters` `{}`, `details` `{}`) and the assessment (manual, `tools` `[]`) | **Alternative:** a second, separate record | **Trade-off:** one place changes, as approved in the check (2026-12-04)
- **Decision:** A3 keeps the body unchanged (`assessment.operator` stays issuer-a) | **Alternative:** move the operator to issuer-b too | **Trade-off:** the case changes only who signs, as approved in the check (2026-12-04)
- **Decision:** same artifact id for body and credential | **Alternative:** invented ids such as `…/body` | **Trade-off:** follows the documented example; entries are told apart by digest (2026-12-04)
- **Decision:** move the existing fake adapter runs to a generated copy | **Alternative:** skip issuer cases in those runs | **Trade-off:** slightly slower tests, but AC-11 asks for every case to pass together (2026-12-04)
