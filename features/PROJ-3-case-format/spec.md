# PROJ-3: Case Format and Suite Check

**Status:** Planned
**Created:** 2026-11-30

## Dependencies
- PROJ-2 (CI): the check `cases` added here runs in CI.
- Accepted proposals [#2](https://github.com/open-fitness-framework/off-conformance/issues/2) (artifact index, self-contained cases) and [#3](https://github.com/open-fitness-framework/off-conformance/issues/3) (adapter inputs per command). This spec builds on them and does not change them.

## User Stories
- As a **case author** I want a precise format for `case.json` and `artifacts.json` and a command that tells me every mistake in my case, so that I can write cases by hand and trust that they are well-formed.
- As a **third-party implementer** I want a readable description of the case format, so that I can write my own harness or adapter without reading the suite's Python code.
- As a **reviewer** I want structural mistakes caught by CI, so that a review can focus on whether the expected result follows from the specification.
- As the **runner** (PROJ-5) and **generator** (PROJ-4) I want one schema and one validation that every case has passed, so that I never have to handle malformed cases.

## Out of Scope
- How the generator knows what to copy and sign, where generator sources live, and the check that regeneration is byte-identical (PROJ-4). `check` in PROJ-3 expects every file named in an index to exist.
- Adapter result formats as schemas, the versioned protocol document, the runner and the comparison of adapter results against `expected` (PROJ-5). This spec defines what `expected` **means**; PROJ-5 implements the comparison.
- Real cases in `cases/` (PROJ-6 onwards). Examples for tests live under `tests/`.
- Negative issuer cases (an adapter refusing to sign): the protocol in #3 defines no refusal result.
- Extension classes and extension codes (E1–E5).
- Checking that a `specRefs` section or Section 15.1 row exists in the specification (no network, and the specification text is not part of this repository).
- Following references inside OFF objects (a request pinning its profile, policy and reports): `check` does not parse OFF objects.
- Enforcing the layout of committed JSON (indentation, member order): a style matter for the generator (PROJ-4) and review.
- A `formatVersion` member: the case format is versioned by the suite's release tag.

## Format

### Directory layout
- `cases/<class>/<id>/case.json`, where `<class>` is `core-evaluator`, `core-verifier`, `core-validator` or `core-issuer`.
- The case's artifact index is `artifacts.json` in the case directory, or the path given in `inputs.artifacts`. Every path in it stays inside the case directory (#2).

### `case.json` metadata

| Member | Presence | Rule |
|---|---|---|
| `id` | Required | `<evaluator\|verifier\|validator\|issuer>-<topic>-<nnn>`: lower-case letters, digits and single hyphens, three-digit number at the end. The prefix matches `class`. Equal to the name of the case directory. Unique in the whole suite. |
| `title` | Required | One sentence, 1–200 characters. |
| `description` | Optional | Longer explanation, e.g. why the expected result follows from the specification. |
| `class` | Required | `core-evaluator`, `core-verifier`, `core-validator` or `core-issuer`. Equal to the name of the parent directory. |
| `specRefs` | Required | Nonempty array of `{"section": "<n>[.<n>…]"}`; for Section 15.1 optionally `{"section": "15.1", "row": "<'Case and scope' text exactly as in the spec table>"}`. `row` is only allowed with section `15.1`. |
| `extensions` | Required | Array of extension URIs; `[]` in every core class. |
| `status` | Required | `active`, `disputed` or `withdrawn`. |
| `issue` | With `disputed` only, then required | URL `https://github.com/open-fitness-framework/off-specification/issues/<n>`. |
| `withdrawnReason` | With `withdrawn` only, then required | Text. |
| `replacedBy` | With `withdrawn` only, optional | Id of an existing case of the same class, not the case itself. |
| `requiresDomainSupport` | Optional, `core-evaluator` only | Array of ArtifactRefs: the definitions of `inputs.supportedDefinitions` that need more than the generic checks of OFF §7.1 (a domain plug-in). Each must also appear in `inputs.supportedDefinitions`. The runner uses it to skip cases an adapter cannot support (PROJ-5). |
| `inputs` | Required | As in #3 (below). |
| `expected` | Required | Per class (below). |

Unknown members are not allowed anywhere in `case.json`.

### `inputs` (from #3)

| Class | Members |
|---|---|
| all | optional `artifacts`: path of the index, default `artifacts.json` |
| `core-evaluator` | `request` (ArtifactRef); optional `authorizedTrustPolicies` (array of ArtifactRef); optional `supportedDefinitions` (array of ArtifactRef) |
| `core-verifier` | `report` (ArtifactRef of the JWS), `trustPolicy` (ArtifactRef) |
| `core-validator` | `object` (ArtifactRef), `type`: `FitnessProfile`, `AssertionDefinition`, `TrustPolicy`, `EvaluationRequest`, `FitnessDecision`, `FitnessReport`, `FitnessReportCredential` |
| `core-issuer` | `reportBody` (ArtifactRef), `id`, `issuer`, `validFrom`, optional `validUntil`, `kid`, `privateKey` (ArtifactRef of a test-only private P-256 JWK) |

An ArtifactRef is `{"id": "<absolute URI>", "digest": {"algorithm": "sha-256", "value": "<64 lower-case hex>"}}` (OFF §4.3).

### `expected` per class

**Code sets** are used throughout: `{"mustInclude": [...], "mustNotInclude": [...]}`, both optional, default `[]`. A code in `mustInclude` has to appear; a code in `mustNotInclude` must not appear; any other code an implementation reports is allowed and shown for information.

**`core-evaluator`**, member names from the `FitnessDecision` (OFF §11):
```json
"expected": {
  "evaluationStatus": "completed",
  "result": "NOT_ASSESSABLE",
  "errors": { "mustInclude": [], "mustNotInclude": [] },
  "requirementResults": [
    {
      "id": "height-completeness",
      "outcome": "UNKNOWN",
      "reasons": { "mustInclude": ["NO_ADMISSIBLE_EVIDENCE"] },
      "acceptedTrace": [],
      "excludedTrace": [
        { "report": "https://validator.example/reports/2026-0042", "assertion": "a1", "reasons": { "mustInclude": ["EXPIRED"] } }
      ]
    }
  ]
}
```
- `evaluationStatus` (`completed` or `error`) and `result` (`FIT`, `NOT_FIT`, `NOT_ASSESSABLE` or `null`) are compared exactly.
- `requirementResults`: for `completed`, one entry for every requirement of the profile, matched by `id`; `outcome` (`PASS`, `FAIL`, `UNKNOWN`, `CONFLICT`) is compared exactly. For `error` the member is optional, and only the listed requirements are compared (OFF §11 lets error responses keep partial results).
- `acceptedTrace` is compared as an **exact set** of `{report, assertion, predicate}` (`predicate` `PASS` or `FAIL`): no missing and no extra entry.
- `excludedTrace` lists the exclusions that **must** appear: `report`, optional `assertion`, and a code set. Further exclusions in the actual result are allowed and shown for information (OFF §11 lets an implementation record a report rejected before matching against the requirements it chooses).
- Decision `id`, `decidedAt`, `evaluator`, `limitations` and error `message`s are never compared.

**`core-verifier`**: `{"accepted": true}`, or `{"accepted": false, "reasons": <code set>}`. With `accepted: true` any reported reason fails the case.

**`core-validator`**: `{"valid": true}`, or `{"valid": false, "errors": {"mustInclude": [<entry>…], "mustNotInclude": [<entry>…]}}` with entries `{"code": "<code>", "pointer": "<JSON Pointer>"}`, `pointer` optional. An entry is matched by an actual error with the same `code` and, if the entry has a `pointer`, the same pointer. Implementation `detail` codes are never compared. With `valid: true` any reported error fails the case.

**`core-issuer`**:
```json
"expected": {
  "protectedHeader": { "alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": "https://validator.example/issuer#key-1" },
  "payload": { "id": "<credential id>", "digest": { "algorithm": "sha-256", "value": "…" } }
}
```
- `protectedHeader` is compared as an exact JSON object (no missing, extra or duplicate members); its bytes are not compared, because OFF §8.1 does not fix the member order.
- `payload` is an ArtifactRef to the expected credential in the case's index. It is compared with the decoded JWS payload as JSON, after JCS canonicalisation of both.
- Every issuer case also requires, without a member of its own (OFF §8.1): compact serialization with three segments, strict unpadded base64url, a 64-byte `R‖S` signature that verifies with the public key of `inputs.privateKey`, and no `vc` wrapper.

### Codes
Codes in code sets come from the core code families of OFF §11 (Core input, Core authentication, Core applicability, Core time, Core observation, Core outcome):
INVALID_REQUEST, INVALID_PROFILE, POLICY_UNAVAILABLE, UNSUPPORTED_EXTENSION, RESOURCE_LIMIT, INVALID_SIGNATURE, UNTRUSTED_ISSUER, UNAUTHORIZED_DEFINITION, REPORT_ID_EQUIVOCATION, SUBJECT_MISMATCH, SCOPE_MISMATCH, DEFINITION_MISMATCH, PARAMETERS_MISMATCH, METHOD_NOT_ALLOWED, UNSUPPORTED_DEFINITION, INVALID_TIME, NOT_YET_VALID, EXPIRED, STALE_ASSESSMENT, EXECUTION_ERROR, INCONCLUSIVE, NOT_EXECUTED, INAPPLICABLE, INVALID_VALUE, UNIT_MISMATCH, DIGEST_MISMATCH, NO_ADMISSIBLE_EVIDENCE, PREDICATE_SATISFIED, PREDICATE_VIOLATED, CONFLICTING_EVIDENCE.

### Limits
Every `case.json` and `artifacts.json`: at most 256 KiB, nesting depth at most 16, strings at most 8 KiB (UTF-8, after unescaping), number literals at most 40 characters. Cases that test resource limits carry the large object as an indexed input file.

## Acceptance Criteria

**Schemas and documentation**
- [ ] AC-1: Given the repository, when the schemas `schema/case.schema.json` and `schema/artifacts.schema.json` are checked against the JSON Schema 2020-12 metaschema, then both are valid, and they contain no `$ref` to a remote URI.
- [ ] AC-2: Given `docs/case-format.md`, then it describes every member, rule and limit of the "Format" section above, including the meaning of `expected` and of code sets, and contains one complete example `case.json` per class; each example passes `check` (as a test).
- [ ] AC-3: Given a third party reads only `docs/case-format.md` and `LICENSE-DATA`, then the document names the schemas, the directory layout, the comparison rules per class, the limits and the license of cases.

**Command behaviour**
- [ ] AC-4: Given a suite directory without findings, when `off-conformance check <suite dir>` runs, then it exits `0` and prints the number of checked cases per class.
- [ ] AC-5: Given a suite directory with an empty or missing `cases/` directory, when `check` runs, then it exits `0` and reports `0 cases`.
- [ ] AC-6: Given no suite directory argument, when `check` runs, then it checks the current directory.
- [ ] AC-7: Given a suite with findings in several cases, when `check` runs, then it reports **every** finding (not only the first), sorted by case id, file and JSON Pointer, each as one line `<case id>: <file>#<pointer>: <rule>: <message>` on stdout, and exits `1`.
- [ ] AC-8: Given the same suite, when `check` runs twice, then the output is byte-identical.
- [ ] AC-9: Given `--case <id>` (repeatable), when `check` runs, then only those cases are checked, plus the suite-wide rules that involve them (id uniqueness, `replacedBy` target); an id that does not exist exits `2` with a message on stderr.
- [ ] AC-10: Given a suite directory that does not exist or an unknown option, when `check` runs, then it exits `2` with a usage message on stderr and nothing on stdout.
- [ ] AC-11: Given `.factory/setup.json`, then it contains the check `cases` (`off-conformance check`) and it is green on the repository.

**Strict JSON and limits**
- [ ] AC-12: Given a `case.json` or `artifacts.json` with a duplicate member, a non-finite number (`NaN`, `Infinity`), a byte order mark, invalid UTF-8, or a top-level value that is not an object, when `check` runs, then each is a finding and the remaining cases are still checked.
- [ ] AC-13: Given a `case.json` or `artifacts.json` over one of the limits (256 KiB, depth 16, string 8 KiB, number literal 40 characters), when `check` runs, then it is a finding naming the limit.

**Metadata and layout**
- [ ] AC-14: Given a case whose `id` does not match the pattern, whose prefix does not match `class`, or which differs from its directory name, when `check` runs, then each is a finding.
- [ ] AC-15: Given a case whose `class` differs from its parent directory, a directory under `cases/` that is not one of the four class names, a class directory containing a plain file, or a case directory without `case.json`, when `check` runs, then each is a finding.
- [ ] AC-16: Given two cases with the same `id` (in different class directories), when `check` runs, then both are reported.
- [ ] AC-17: Given a member that is not defined by the format, anywhere in `case.json`, when `check` runs, then it is a finding with the pointer of that member.
- [ ] AC-18: Given `specRefs` that is empty, has a malformed `section`, or has a `row` with a section other than `15.1`, when `check` runs, then each is a finding.
- [ ] AC-19: Given a core case with a nonempty `extensions` array, when `check` runs, then it is a finding.
- [ ] AC-20: Given `status: disputed` without `issue` or with a URL not of the form `https://github.com/open-fitness-framework/off-specification/issues/<n>`, `status: withdrawn` without `withdrawnReason`, or `issue`, `withdrawnReason` or `replacedBy` with another status, when `check` runs, then each is a finding.
- [ ] AC-21: Given `replacedBy` naming a case that does not exist, a case of another class, or the case itself, when `check` runs, then it is a finding.

**Inputs and artifact index (#2, #3)**
- [ ] AC-22: Given a case missing a required input of its class, or containing an input of another class, when `check` runs, then it is a finding.
- [ ] AC-23: Given a validator case with a `type` outside the seven allowed types, when `check` runs, then it is a finding.
- [ ] AC-24: Given an index with a member other than `artifacts`, an entry with a member other than `id`, `digest` and `path`, a relative `id`, or a digest that is not `sha-256` with 64 lower-case hex characters, when `check` runs, then each is a finding.
- [ ] AC-25: Given an index `path` that is absolute, contains `.`, `..` or empty segments, a backslash, a drive letter or a colon, or resolves (after symbolic links) outside the case directory, when `check` runs, then each is a finding, and the file is not read.
- [ ] AC-26: Given `inputs.artifacts` pointing outside the case directory, when `check` runs, then it is a finding.
- [ ] AC-27: Given an index entry whose file is missing, or whose name differs from the file on disk only in letter case, when `check` runs, then it is a finding, also on case-insensitive file systems.
- [ ] AC-28: Given an index entry whose file's SHA-256 differs from the entry's digest, when `check` runs, then it is a finding naming both digests.
- [ ] AC-29: Given an index with the same (`id`, digest) pair twice, when `check` runs, then it is a finding; the same `id` with two different digests is valid.
- [ ] AC-30: Given an ArtifactRef in `inputs` or in the issuer's `expected.payload` without an index entry of the same `id` and digest, when `check` runs, then it is a finding with the pointer of the reference.

**Expectations**
- [ ] AC-31: Given an evaluator case with `evaluationStatus: completed` and `result: null` or a nonempty `errors.mustInclude`, or with `evaluationStatus: error` and a non-null `result` or an empty `errors.mustInclude`, when `check` runs, then it is a finding.
- [ ] AC-32: Given an evaluator case with two `requirementResults` of the same `id`, or `completed` without `requirementResults`, when `check` runs, then it is a finding.
- [ ] AC-33: Given an `outcome`, `result`, `evaluationStatus` or `predicate` value outside the values allowed above, when `check` runs, then it is a finding.
- [ ] AC-34: Given a verifier case with `accepted: true` and `reasons`, or a validator case with `valid: true` and `errors`, or `accepted: false` / `valid: false` without them, when `check` runs, then it is a finding.
- [ ] AC-35: Given a code in any code set that is not in the core code list, including extension codes such as `REVOKED`, when `check` runs, then it is a finding.
- [ ] AC-36: Given the same code (or validator entry) in both `mustInclude` and `mustNotInclude` of one code set, when `check` runs, then it is a finding.
- [ ] AC-37: Given an issuer case whose `protectedHeader` is missing or not an object, or whose `payload` is not an ArtifactRef, when `check` runs, then it is a finding.

**Domain support (added 2026-11-30 with PROJ-5)**
- [ ] AC-39: Given `requiresDomainSupport` in a case of a class other than `core-evaluator`, or an entry in it that is not also in `inputs.supportedDefinitions` (same `id` and digest), or that has no index entry, when `check` runs, then each is a finding.

**Tests**
- [ ] AC-38: Given the test suite, then it contains valid example cases for each class and at least one invalid example for every finding rule in AC-12 to AC-37 and AC-39, under `tests/`, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: `case.json` is a symbolic link to a file outside the case directory → finding; the target is not read.
- EC-2: A case directory or file cannot be read (permissions) → finding for that case; the other cases are still checked; exit `1`, not `3`.
- EC-3: An index with an empty `artifacts` array → the index itself is valid; every input that refers to it is then a finding under AC-30.
- EC-4: The same artifact file is listed under two different `id`s → valid; each entry is checked on its own.
- EC-5: Files in the case directory that the index does not list → no finding (PROJ-4 decides where generator sources live).
- EC-6: Index entries that no input names directly → no finding (requests pin their profile, policy and reports themselves).
- EC-7: A case file over the size limit → `check` stops reading after the limit and reports the limit, without loading the whole file.
- EC-8: `cases/` contains hidden entries such as `.DS_Store` → ignored, not a finding.
- EC-9: A `disputed` or `withdrawn` case otherwise has findings → reported like any other case; status never excuses a malformed case.
- EC-10: `check` hits an unexpected internal error → exit `3`, with the error on stderr; findings reported so far are not presented as complete.

## Technical Requirements (optional)
- No network access. JSON Schema validation runs without any remote retrieval.
- Strict JSON parsing as in `docs/stack.md` (raw bytes, duplicate members and non-finite numbers rejected); `case.json` is valid under OFF §4.1, because adapters parse it with their strict OFF parser.
- Output and exit codes follow `docs/design-system.md` ("Other commands").

## Open Questions
- [ ] OFF §11 requires every input report to be accounted for "in the retained evaluation record", but the `FitnessDecision` carries no place for duplicates or irrelevant reports. Should the specification make the accounting visible in the decision (e.g. a report inventory)? → raise as an issue on `off-specification`; the format gets an expectation for it once decided.
- [ ] OFF §11 calls the listed reason codes "Examples". Is the core code list closed? Until decided, the suite treats it as closed (Product Decisions) → raise as an issue on `off-specification`.
- [ ] Which spec code must a validator report for an invalid object of each type (e.g. an unknown member in a profile)? → decided per case in PROJ-8; a spec issue where the specification gives no code.

## Product Decisions
- Scope: schemas, documentation and `check`; generator sources, regeneration, protocol, runner and real cases are later features (2026-11-30).
- Case metadata as in the table, with `title` required and `description` optional; spec version per suite, not per case; no `formatVersion` (2026-11-30).
- `specRefs` cite Section 15.1 rows by their exact "Case and scope" text, because the rows have no numbers (2026-11-30).
- Code sets with `mustInclude` / `mustNotInclude`; other codes allowed and shown for information (#3, 2026-11-30).
- Evaluator: `acceptedTrace` compared as an exact set, `excludedTrace` as "must appear", no report-accounting expectation (OFF §11 does not put duplicates or irrelevant reports into the decision) (2026-11-30).
- Evaluator error cases: `requirementResults` optional and compared only where listed (2026-11-30).
- Validator: entries with `code` and optional `pointer`; a case fixes a pointer only where it is unambiguous (the offending member or value itself), because the specification defines no pointers (2026-11-30).
- Verifier: a case lists a code under `mustInclude` only where the specification ties that code to the failure; otherwise it expects only `accepted: false` (guidance for PROJ-7, 2026-11-30).
- Issuer: header compared as a JSON object, payload compared after JCS, fixed §8.1 checks for every case; positive cases only (2026-11-30).
- The core code list of OFF §11 is treated as closed; extension codes are not allowed in core cases (2026-11-30).
- Conservative limits for `case.json` and `artifacts.json` (256 KiB, depth 16, string 8 KiB, number 40 characters), so that no case fails on an adapter's own limits (2026-11-30).
- `check` reports every finding, sorted and deterministic; exit `0` / `1` / `2` / `3` (2026-11-30).
- Compatible with off-core's adapter: it reads only `inputs`, which are unchanged from #3; the new members are ignored there (2026-11-30).
- Revision with PROJ-5: optional `requiresDomainSupport` for evaluator cases (AC-39), because OFF §7.1 gives no way to tell from a definition whether it needs a domain plug-in, and the runner must skip rather than fail such cases for adapters without the plug-in. AC-38 now also covers AC-39 (2026-11-30).
