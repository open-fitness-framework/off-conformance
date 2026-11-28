# Briefing: OFF Conformance Suite (`off-conformance`)

**Status:** draft for `/init` · **Specification:** [Open Fitness Framework (OFF) 0.3 draft](https://github.com/open-fitness-framework/off-specification/blob/main/spec/0.3/open-fitness-framework-spec.md)

## 1 Context

The Open Fitness Framework (OFF) defines fitness profiles, signed fitness reports (VC 2.0 credentials secured as ES256 JWS), trust policies, evaluation requests and a deterministic evaluation procedure that produces fitness decisions. Its value depends on independent implementations reaching the same decision from the same inputs. The specification's own TODOs ask for "at least two independent producers and evaluators against the same positive and adversarial cases".

`off-conformance` provides those cases. It is a language-neutral test suite: test cases stored as files, a fixture generator that produces the signed artifacts, and a runner that executes any implementation through a small command-line adapter protocol and reports the results.

The first implementation under test is `off-core`, the Java reference library (separate repository). The suite must not depend on it, and its expected results must never be produced by it.

## 2 Users

- **`off-core` and the reference components** (OFE, OVA), which run the suite in CI.
- **Third-party implementers** in any language, who want to claim OFF conformance.
- **Specification editors**, who use failing or disputed cases to find ambiguities in the specification.

## 3 Principles

1. **Expected results come from the specification, not from an implementation.** Each case's expectations are written by hand from the specification text and reviewed. Every case cites the section and, where one exists, the Section 15.1 row it tests.
2. **The suite is data first.** Cases are plain JSON files and committed signed bytes, readable without the runner. The runner is a convenience; another harness can execute the same cases.
3. **The tooling is independent of `off-core`.** The fixture generator and runner use a different language and different cryptographic libraries than the reference library, so that a bug shared by both is unlikely.
4. **Signed fixtures are frozen.** ES256 signatures are randomised, and evaluation requests pin report bytes by digest. Generated JWS files are therefore committed and only regenerated deliberately, together with every digest that pins them.
5. **Disputes go to the specification.** If an implementation and a case disagree and the specification is ambiguous, the outcome is an issue against the specification. Neither the case nor the code is quietly changed.

## 4 Scope of the first version: OFF core

### 4.1 Conformance classes

| Class | What the implementation must do | How the suite checks it |
| --- | --- | --- |
| `core-evaluator` | Evaluate a request against supplied artifacts and return a `FitnessDecision` (Sections 10, 11). | Compares the decision with the case's expectations. |
| `core-verifier` | Authenticate a secured report under a trust policy (Sections 6.1, 8.1, 8.2). | Expects accept, or reject with the expected reason code. |
| `core-validator` | Accept valid and reject invalid OFF objects: profiles, policies, definitions, report bodies, requests (Sections 4, 5, 7.1, 9). | Expects valid, or invalid with an expected error code. |
| `core-issuer` | Produce a secured report from a given report body, issuer and test key (Sections 6, 8.1). | Validates the output: exact protected header, payload shape, JOSE signature encoding, signature verifiable with the test key. |

An implementation declares which classes it supports. Extension classes (`e1` to `e5`) follow in later versions.

### 4.2 Case coverage

- **Every core case of Section 15.1** as at least one evaluator case.
- **Signature and JWS adversarial cases (Section 8.1):**
  - `alg` `none` and HMAC algorithms;
  - DER-encoded signatures and unknown header members;
  - a missing or wrong `typ` or `cty`;
  - legacy `vc` wrappers and registered JWT claims;
  - payloads that were reformatted after signing;
  - keys delivered in the report instead of the policy;
  - malformed base64url and duplicate JSON members in the header or payload.
- **Strict JSON and typed values (Sections 4.1, 4.2):**
  - duplicate members and non-finite numbers;
  - out-of-range integers in parameters and details;
  - invalid decimal and integer grammars, negative zero and exponent notation;
  - trailing zeros, unit mismatches and type mismatches;
  - invalid timestamps, relative URIs and HTTP where HTTPS is required.
- **Time boundaries (Sections 6.2, 10.2):**
  - `evaluatedAt` equal to `validFrom` (valid) and to `validUntil` (expired);
  - assessment age equal to the maximum (fresh) and one second over (stale);
  - reissued old assessments;
  - timestamp ordering violations.
- **Matching and admission (Sections 5.2, 5.3, 10.3):**
  - exact parameter equality under JCS, including member order and an omitted versus an explicit parameter;
  - PARAMETERS_MISMATCH tracing, including the exception for records that exactly match another requirement;
  - issuer and definition authorisation;
  - intersection of profile and policy constraints;
  - negative evidence that must not be discarded.
- **Report inventory (Sections 10.1, 10.2, 11):**
  - order independence: the same case with permuted `reportResources`;
  - identical duplicates;
  - REPORT_ID_EQUIVOCATION;
  - an invalidly signed variant that must not poison a valid report;
  - every input report accounted for.
- **Evaluation errors:** invalid profiles, unsupported extensions, operator–type mismatches, and unresolvable or digest-mismatched inputs. In each case `result` is `null` and the expected error code appears.
- **End-to-end cases from the published guides:**
  - tree-vitality orthoimagery and INSPIRE road network: all decisions as documented;
  - clinical trial submission: UNSUPPORTED_EXTENSION in the core class;
  - Appendix A of the specification.

### 4.3 Case format

Each case is a directory with a `case.json` manifest:

- `id`, `title`, `class`, `specRefs` (sections and Section 15.1 rows), `extensions` (empty in the core), `status` (`active` or `disputed`).
- `inputs`: the request or object under test, and an `artifacts` index mapping each artifact URI to a file path and its SHA-256 digest. The index format matches what a local-directory resolver needs, so an adapter can serve artifacts without network access.
- `expected`: what must hold, not a byte-exact decision. Implementation-specific fields such as the decision `id`, `decidedAt`, the evaluator identity and free-text limitations cannot be predicted. Expectations cover:
  - `evaluationStatus`, `result`, and error codes that must appear;
  - per requirement: `outcome`, reason codes that must appear (and optionally must not), accepted trace entries (report, assertion, predicate) as a set, and excluded trace entries with their required reason codes;
  - accounting of every input report.

Shared fixtures (test issuers and keys, definitions, profiles, policies) live in a `fixtures/` tree and are referenced by many cases. A JSON Schema for `case.json` is part of the suite.

### 4.4 Adapter protocol

An implementation provides one executable, the adapter, that the runner calls once per case:

```
<adapter> evaluate --case <dir> --out <decision.json>
<adapter> verify   --case <dir> --out <result.json>
<adapter> validate --case <dir> --out <result.json>
<adapter> sign     --case <dir> --out <report.jwt>
<adapter> info     --out <info.json>
```

- **`info`** reports the implementation name, version, supported classes and supported definitions. Definitions matter because an unsupported definition legitimately yields UNSUPPORTED_DEFINITION.
- **Inputs:** the adapter reads only the case directory and resolves artifacts through the case's index. It must not access the network.
- **Exit codes:** 0 means a result was written. Any other exit code is a harness failure, not a test outcome.
- **Time limits:** the runner enforces a timeout per case.

The protocol is versioned. The reference adapter for `off-core` lives in the `off-core` repository.

### 4.5 Fixture generator

- Generates P-256 test keys and committed, clearly labelled **test-only** private keys.
- Builds and signs report credentials, computes digests and writes artifact indexes.
- Produces adversarial variants deliberately: wrong encodings, extra header members, reformatted payloads.
- Deterministic apart from the signatures; regenerating a case rewrites its JWS files and every digest that pins them.

### 4.6 Runner and reports

- `off-conformance run --adapter "<command>" [--class ...] [--case ...]`
- Writes a JSON summary, JUnit XML for CI and a human-readable report per class.
- Disputed cases are reported separately and do not count as failures.

### 4.7 Traceability

- An inventory of the specification's normative statements (MUST, MUST NOT, SHOULD) for the core, each with an id and section.
- A coverage report listing which statements have cases and which do not.

## 5 Out of scope for the first version

- Extensions E1 to E5. They follow as conformance classes in the same priority as in `off-core`: E4, E2, E1, E3, E5.
- Catalogue (OFC) or service APIs. The specification defines no such API.
- Network behaviour, discovery and agent behaviour.
- Performance and load testing.
- Domain definitions beyond the illustrative ones used in fixtures.
- Certification or a public results registry.

## 6 Constraints

- **Tooling language:** Python with uv, which runs natively in the Software Factory image. It uses `cryptography` (or `joserfc`) for ES256 and the `rfc8785` package for JCS, deliberately different from the Java libraries in `off-core`. The stack details are for `/init`.
- **No personal data.** All fixtures are synthetic.
- **Test keys** are committed and labelled; no real key ever enters the repository.
- **Versioning:** the suite tracks `0.3-draft` and is tagged per release (for example `0.3-draft.1`). Released cases are immutable. Corrections get new case ids, and the old case is marked `withdrawn`.

## 7 Success criteria

- Every Section 15.1 core case and every adversarial case listed in [Section 4.2](#42-case-coverage) has at least one active case.
- The normative-statement coverage report shows every core MUST covered or justified as untestable.
- `off-core` runs the suite in CI through its adapter. Disagreements are resolved as bugs in `off-core`, case corrections, or specification issues.
- A second, independent implementation can run the suite using only this repository's documentation.

## 8 Candidate feature map

Proposal for `/init`, in build order:

| # | Feature | Depends on |
| --- | --- | --- |
| 1 | Case format: `case.json` schema, artifact index, directory layout | — |
| 2 | Fixture generator: keys, credential building and signing, digests, adversarial variants | 1 |
| 3 | Adapter protocol specification and runner with JSON, JUnit and text reports | 1 |
| 4 | Core evaluator cases from Section 15.1 | 2, 3 |
| 5 | Verifier cases: signature and JWS adversarial set | 2, 3 |
| 6 | Validator cases: strict JSON, typed values, object validity | 1, 3 |
| 7 | Issuer cases and output validation | 2, 3 |
| 8 | Time, matching, admission and inventory cases | 4 |
| 9 | End-to-end cases from Appendix A and the guides | 4 |
| 10 | Normative-statement inventory and coverage report | 4–9 |

## 9 Open questions for `/init`

- License for code and for test data (for example Apache-2.0 for code and CC0 for fixtures). The specification's own license is not yet decided.
- Whether the runner is also published as a package (PyPI) or used from a checkout only.
- Whether `expected` should allow implementation-defined extra reason codes beyond those required (Section 11 lets extensions refine codes). Recommendation: allow extras unless the case lists them under must-not.
