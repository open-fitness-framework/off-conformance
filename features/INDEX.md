# Features

> Central overview. `/init` created the feature map, `/write-spec` writes the specs, the factory maintains the status.

Next free ID: PROJ-16

| ID | Feature | Type | Status | Folder |
|----|---------|------|--------|--------|
| PROJ-1 | Conventions check | Platform | Deployed | [PROJ-1-conventions-check](PROJ-1-conventions-check/) |
| PROJ-2 | CI (uv, Python 3.12 and newest) | Platform | Deployed | [PROJ-2-ci-test](PROJ-2-ci-test/) |
| PROJ-3 | Case format: `case.json` schema, `artifacts.json`, layout, `off-conformance check` | Product | Deployed | [PROJ-3-case-format](PROJ-3-case-format/) |
| PROJ-4 | Fixture generator: name-derived test keys, RFC 6979 signing, digests, case materialisation, adversarial variants | Product | Deployed | [PROJ-4-fixture-generator](PROJ-4-fixture-generator/) |
| PROJ-5 | Adapter protocol (versioned document) and runner with JSON, JUnit and text reports | Product | Deployed | [PROJ-5-adapter-protocol-runner](PROJ-5-adapter-protocol-runner/) |
| PROJ-6 | Core evaluator cases from Section 15.1 | Product | Deployed | [PROJ-6-core-evaluator-cases](PROJ-6-core-evaluator-cases/) |
| PROJ-7 | Verifier cases: signature and JWS adversarial set | Product | Deployed | [PROJ-7-verifier-cases](PROJ-7-verifier-cases/) |
| PROJ-8 | Validator cases: strict JSON, typed values, times and URIs | Product | Deployed | [PROJ-8-validator-json-values](PROJ-8-validator-json-values/) |
| PROJ-9 | Issuer cases and output validation | Product | Deployed | [PROJ-9-issuer-cases](PROJ-9-issuer-cases/) |
| PROJ-10 | Time, matching, admission and inventory cases | Product | Deployed | [PROJ-10-time-matching-admission-inventory](PROJ-10-time-matching-admission-inventory/) |
| PROJ-11 | End-to-end cases: Appendix A and the guides | Product | Deployed | [PROJ-11-end-to-end-examples](PROJ-11-end-to-end-examples/) |
| PROJ-12 | Normative-statement inventory and coverage report | Product | Deployed | [PROJ-12-statement-inventory-coverage](PROJ-12-statement-inventory-coverage/) |
| PROJ-13 | Release: version tag, `release` approval, GitHub Release with the generated archive and `SHA256SUMS` | Product | In Progress | [PROJ-13-release](PROJ-13-release/) |
| PROJ-14 | Validator cases: object validity per type (valid examples, members, extensions, type-specific rules) | Product | Deployed | [PROJ-14-validator-object-validity](PROJ-14-validator-object-validity/) |
| PROJ-15 | Cases for the core coverage gaps (gate 100) | Product | Deployed | [PROJ-15-core-coverage-gaps](PROJ-15-core-coverage-gaps/) |

**Build order:**
```
P0: PROJ-1 → PROJ-2 → PROJ-3 → PROJ-4 ∥ PROJ-5 → PROJ-6 → PROJ-7 ∥ PROJ-8 ∥ PROJ-14 ∥ PROJ-9
P1: PROJ-10 ∥ PROJ-11 (need PROJ-6) → PROJ-12 → PROJ-15 · PROJ-13 (needs PROJ-4, PROJ-5; first release once the P0 cases exist)
Product features start as soon as PROJ-2 is done.
```

Dependencies in detail: PROJ-3 ← 2 · PROJ-4 ← 3 · PROJ-5 ← 3 · PROJ-6 ← 4, 5 · PROJ-7 ← 6 (fixtures) · PROJ-8 ← 6 (fixtures) · PROJ-9 ← 4, 5 · PROJ-10 ← 6 · PROJ-11 ← 6 · PROJ-12 ← 6–11, 14 · PROJ-13 ← 4, 5 · PROJ-14 ← 6 (fixtures) · PROJ-15 ← 12

**Status:** Roadmap (planned) → Planned (spec done) → Architected → In Progress → In Review → Approved (QA passed) → Deployed
