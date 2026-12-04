# Case Format

> Format of the OFF conformance suite's cases, version `0.3-draft` (the case format is versioned by the suite's release tag; there is no `formatVersion` member). This document is enough to read, write and execute the cases without the suite's Python code. Feature spec: [PROJ-3](../features/PROJ-3-case-format/spec.md); accepted proposals [#2](https://github.com/open-fitness-framework/off-conformance/issues/2) (artifact index, self-contained cases) and [#3](https://github.com/open-fitness-framework/off-conformance/issues/3) (adapter inputs).

## 1. Overview

A **case** is a directory with a `case.json` (what is tested, the inputs, the expected result) and the input files it needs. An **artifact index** (`artifacts.json`) lists every input file with its `id`, its SHA-256 digest and its path, so that every reference in `case.json` resolves to exact bytes. Cases are **self-contained**: nothing outside the case directory is needed to run a case.

`off-conformance check` (section 10) validates every case against this document. Expected results come from the OFF specification, never from an implementation. Section numbers (`§`) refer to the OFF specification.

### Schemas

| File | Describes |
|---|---|
| [`schema/case.schema.json`](../schema/case.schema.json) | `case.json` |
| [`schema/artifacts.schema.json`](../schema/artifacts.schema.json) | the artifact index |

- Both are **JSON Schema 2020-12** and use only local references (`#/$defs/...`); a validator never needs network access.
- They express the structure: members, types, allowed values, per-class `inputs` and `expected`, and the `status` rules. Rules that need the file system or several files (directory names, digests, references to index entries, uniqueness) are described below and enforced by `check`; the schemas alone do not cover them.
- Schema parts carry two annotations that JSON Schema 2020-12 ignores: `x-rule` names the `check` rule (section 11) and `x-message` its message.

### License

- Cases (everything under `cases/`), shared fixtures (`fixtures/`) and every file generated from them are licensed under **CC BY-SA 4.0** ([`LICENSE-DATA`](../LICENSE-DATA)). The license applies by directory; JSON files carry no license headers.
- The schemas, this document's tooling and the rest of the repository are licensed under **Apache-2.0** ([`LICENSE`](../LICENSE)).

## 2. Directory layout

```
cases/
  core-evaluator/<id>/case.json
  core-verifier/<id>/case.json
  core-validator/<id>/case.json
  core-issuer/<id>/case.json
```

- Under `cases/` there are only the four **class directories** `core-evaluator`, `core-verifier`, `core-validator` and `core-issuer`.
- A class directory contains only **case directories**; the name of a case directory is the case `id`.
- A case directory contains `case.json`, its artifact index (`artifacts.json` by default, see `inputs.artifacts`) and the indexed files, in any subdirectory structure. In this suite every case directory is built by `off-conformance generate` from its sources in `src/` (`src/manifest.json`, see [`generator.md`](generator.md)); a file that is neither under `src/` nor an output of the manifest is a `stale-file` finding (this replaces the earlier "files the index does not list are allowed").
- Hidden entries (names starting with `.`, such as `.DS_Store`) are ignored in `cases/` and in class directories. Inside a case directory, the only hidden file is the `.gitignore` that `generate` writes for copies of shared fixtures.
- Some indexed files are **generated, not committed**: signed reports (JWS), test-only private keys and copies of shared fixtures are produced by `off-conformance generate` and are git-ignored. Their bytes are still fixed by the committed digests, because signing is deterministic (RFC 6979) and test keys are derived from their names.

## 3. Reading `case.json` and `artifacts.json`

Both files are read strictly, as an OFF parser reads OFF objects (§4.1):

- UTF-8 without a byte order mark;
- valid JSON whose top-level value is an object;
- no member name twice in one object;
- no non-finite numbers (`NaN`, `Infinity`, `-Infinity`) and no unpaired surrogate escapes (`"\ud800"`).

### Limits

Every `case.json` and every artifact index stays within these limits, so that no case fails on an adapter's own limits:

| Limit | Value |
|---|---|
| File size | at most 256 KiB (262144 bytes) |
| Nesting depth | at most 16 (the top-level object is depth 1; every nested object or array adds 1) |
| String length | at most 8 KiB (8192 bytes) in UTF-8 after unescaping; member names included |
| Number literal | at most 40 characters |

A case that tests resource limits carries the large object as an indexed input file; the limits above apply only to `case.json` and the index.

## 4. `case.json` metadata

Unknown members are not allowed anywhere in `case.json`, with one exception: the content of the issuer's `expected.protectedHeader`, which is an expected JSON object of its own.

| Member | Presence | Rule |
|---|---|---|
| `id` | Required | `<evaluator\|verifier\|validator\|issuer>-<topic>-<nnn>`: lower-case letters, digits and single hyphens, a three-digit number at the end, e.g. `verifier-alg-none-001`. The prefix matches `class` (`core-verifier` → `verifier`). Equal to the name of the case directory. Unique in the whole suite. Ids are immutable once released. |
| `title` | Required | One sentence of 1–200 characters that says what is tested. |
| `description` | Optional | Longer explanation, e.g. why the expected result follows from the specification. |
| `class` | Required | `core-evaluator`, `core-verifier`, `core-validator` or `core-issuer`. Equal to the name of the parent directory. |
| `specRefs` | Required | Nonempty array of `{"section": "<n>[.<n>…]"}` (digits separated by dots, no leading zeros, e.g. `"8.1"`). For Section 15.1 optionally `{"section": "15.1", "row": "<'Case and scope' text exactly as in the spec table>"}`; `row` is only allowed with section `15.1`. No other members. |
| `statements` | Optional | Nonempty array of ids of the normative statements in `inventory/statements.json` (e.g. `"8.1-6"`, `"15.1-14"`) whose rule the expected result follows from, without duplicates. The section of every named statement, or a parent section of it, is in `specRefs`. A case that tests only descriptive text (no sentence with an uppercase BCP 14 keyword, no §15.1 row) has none. See [`coverage.md`](coverage.md) (PROJ-12). |
| `extensions` | Required | Array of extension URIs. `[]` in every core class (all four classes are core classes). |
| `status` | Required | `active`, `disputed` or `withdrawn` (section 4.1). |
| `issue` | With `disputed` only, then required | URL `https://github.com/open-fitness-framework/off-specification/issues/<n>`. |
| `withdrawnReason` | With `withdrawn` only, then required | Nonempty text. |
| `replacedBy` | With `withdrawn` only, optional | Id of another existing case of the same class. |
| `requiresDomainSupport` | Optional, `core-evaluator` only | Array of ArtifactRefs: the definitions of `inputs.supportedDefinitions` that need more than the generic checks of §7.1 (a domain plug-in). Each entry must also appear in `inputs.supportedDefinitions` (same `id` and digest) and resolve to an index entry. A runner skips such a case for an adapter that lacks the plug-in (PROJ-5). |
| `inputs` | Required | Adapter inputs of the class (section 5). |
| `expected` | Required | Expected result of the class (section 7). |

### 4.1 Status

- `active`: the case counts.
- `disputed`: the specification is ambiguous for this case; `issue` links the issue on the specification repository. A runner lists disputed cases separately; they never fail a run.
- `withdrawn`: the case is no longer valid; `withdrawnReason` says why and `replacedBy` may name the corrected case. A correction always gets a new id.
- The status never excuses a malformed case: disputed and withdrawn cases must pass `check` like any other.

## 5. `inputs`

| Class | Members |
|---|---|
| all | optional `artifacts`: path of the artifact index inside the case directory, default `artifacts.json`; the same path rules as index paths apply (section 6) |
| `core-evaluator` | `request` (ArtifactRef); optional `authorizedTrustPolicies` (array of ArtifactRef); optional `supportedDefinitions` (array of ArtifactRef) |
| `core-verifier` | `report` (ArtifactRef of the JWS), `trustPolicy` (ArtifactRef) |
| `core-validator` | `object` (ArtifactRef), `type`: one of `FitnessProfile`, `AssertionDefinition`, `TrustPolicy`, `EvaluationRequest`, `FitnessDecision`, `FitnessReport`, `FitnessReportCredential` |
| `core-issuer` | `reportBody` (ArtifactRef), `id`, `issuer`, `validFrom`, optional `validUntil`, `kid` (nonempty strings), `privateKey` (ArtifactRef of a test-only private P-256 JWK) |

A member of another class's inputs is an unknown member.

**ArtifactRef** (§4.3): `{"id": "<absolute URI>", "digest": {"algorithm": "sha-256", "value": "<64 lower-case hex>"}}`, no other members. Every ArtifactRef in `inputs`, in `requiresDomainSupport` and in the issuer's `expected.payload` must have an entry in the case's artifact index with the same `id` and the same digest. Requests pin their profile, policies and reports themselves; such indirectly used index entries need no reference in `case.json`.

## 6. Artifact index (`artifacts.json`)

```json
{
  "artifacts": [
    { "id": "https://validator.example/reports/2026-0042", "digest": { "algorithm": "sha-256", "value": "…64 hex…" }, "path": "report.jws" }
  ]
}
```

- The top-level object has exactly the member `artifacts`, an array of entries. An empty array is a valid index (then every ArtifactRef of the case fails to resolve).
- An entry has exactly `id` (absolute URI), `digest` (`sha-256`, 64 lower-case hexadecimal characters) and `path`.
- `path` is relative to the case directory and uses `/` as separator. It must not be empty, absolute, contain `.`, `..` or empty segments, a backslash, a colon (no drive letters, no URIs) or control characters, and it must stay inside the case directory after resolving symbolic links. A file whose path breaks these rules is not read.
- Every segment of `path` must match the name on disk **exactly**, including letter case, so a case behaves the same on case-sensitive and case-insensitive file systems.
- The file must exist, be a regular file, and its SHA-256 over the exact bytes on disk must equal `digest`.
- The same (`id`, digest) pair must not be listed twice. The same `id` with two different digests is valid (e.g. a report body and the credential with the same id), and so is the same file under two different `id`s.

## 7. `expected` and how it is compared

The comparison is implemented by the runner (PROJ-5, [`adapter-protocol.md`](adapter-protocol.md)); any other harness compares the same way. An `excludedTrace` entry without `assertion` matches an actual exclusion of that report with any assertion or none, as a validator entry without `pointer` matches any pointer.

### 7.1 Code sets

A **code set** is `{"mustInclude": [...], "mustNotInclude": [...]}`; both members are optional and default to `[]`.

- Every code in `mustInclude` has to appear in the actual result; a missing one fails the case.
- No code in `mustNotInclude` may appear.
- Any other code an implementation reports is allowed and shown for information.
- A code must not be in both lists of one code set.
- Codes come from the **core code list** of §11 (families Core input, Core authentication, Core applicability, Core time, Core observation, Core outcome, Core generic). The specification declares the list closed; extension codes (such as `REVOKED`) are not allowed in core cases:

`INVALID_REQUEST`, `INVALID_PROFILE`, `POLICY_UNAVAILABLE`, `UNSUPPORTED_EXTENSION`, `RESOURCE_LIMIT`, `REPORT_UNAVAILABLE`, `INVALID_SIGNATURE`, `UNTRUSTED_ISSUER`, `UNAUTHORIZED_DEFINITION`, `REPORT_ID_EQUIVOCATION`, `SUBJECT_MISMATCH`, `SCOPE_MISMATCH`, `DEFINITION_MISMATCH`, `PARAMETERS_MISMATCH`, `METHOD_NOT_ALLOWED`, `COVERAGE_NOT_ALLOWED`, `UNSUPPORTED_DEFINITION`, `INVALID_TIME`, `NOT_YET_VALID`, `EXPIRED`, `STALE_ASSESSMENT`, `EXECUTION_ERROR`, `INCONCLUSIVE`, `NOT_EXECUTED`, `INAPPLICABLE`, `INVALID_VALUE`, `UNIT_MISMATCH`, `DIGEST_MISMATCH`, `NO_ADMISSIBLE_EVIDENCE`, `PREDICATE_SATISFIED`, `PREDICATE_VIOLATED`, `CONFLICTING_EVIDENCE`, `UNSPECIFIED`.
- `UNSPECIFIED` is allowed only under `mustNotInclude`. §11 allows it only when no listed code describes the situation, so a case can never require it; `UNSPECIFIED` under `mustInclude` is a `code-unspecified` finding.

### 7.2 `core-evaluator`

Member names are those of the `FitnessDecision` (§11).

| Member | Presence | Rule and comparison |
|---|---|---|
| `evaluationStatus` | Required | `completed` or `error`; compared exactly. |
| `result` | Required | `FIT`, `NOT_FIT`, `NOT_ASSESSABLE` or `null`; compared exactly. Not `null` with `completed`; `null` with `error`. |
| `errors` | Optional with `completed`, required with `error` | Code set of the evaluation errors. `mustInclude` is empty with `completed` and nonempty with `error`. |
| `requirementResults` | Required with `completed`, optional with `error` | Array of requirement results, ids unique. For `completed`: one entry for every requirement of the profile, matched by `id`. For `error`: only the listed requirements are compared (§11 lets error responses keep partial results). |

A **requirement result** has:

| Member | Presence | Rule and comparison |
|---|---|---|
| `id` | Required | The requirement id; matched with the actual result. |
| `outcome` | Required | `PASS`, `FAIL`, `UNKNOWN` or `CONFLICT`; compared exactly. |
| `reasons` | Optional | Code set of the requirement's reason codes. |
| `acceptedTrace` | Required | Array of `{"report": "<report id, absolute URI>", "assertion": "<assertion id>", "predicate": "PASS" \| "FAIL"}`. Compared as an **exact set**: no missing and no extra entry. `[]` states that no evidence is accepted. |
| `excludedTrace` | Optional | Array of `{"report", optional "assertion", optional "reasons" (code set)}`: exclusions that **must** appear in the actual result, with their codes. Further exclusions are allowed and shown for information (§11 lets an implementation record a report rejected before matching against the requirements it chooses). |

Never compared: the decision `id`, `evaluator`, `limitations` and error `message`s.

**Checks on every evaluator case.** Besides `expected`, the runner applies two rules of OFF §11 to the result of every evaluator case, whatever the case expects. The request is the file the case's index lists for `inputs.request`; it counts only if it is a strict JSON object. A failed check fails the case (never a harness failure) with a message naming the statement:

- **11-1:** `decidedAt` is a valid §4.2 timestamp and does not precede the request's `evaluatedAt` (equal is allowed). Applied whenever the request has an `evaluatedAt` that is a valid §4.2 timestamp, also for error decisions and for requests that are invalid for another reason; otherwise skipped.
- **11-6:** the decision contains no code of the E2 rows (MISSING_EVIDENCE, EVIDENCE_UNAVAILABLE) or E4 rows (REVOKED, SUSPENDED, STATUS_UNAVAILABLE, STALE_STATUS, STATUS_REQUIRED) of §11, in `errors`, requirement `reasons` or `excludedTrace` `reasons`, unless the request's `requiredExtensions` declares that extension (`https://www.open-fitness-framework.org/spec/0.3/extensions/E2` or `…/E4`). `X_` codes are no extension codes.

The cases `evaluator-threshold-pass-001` and `evaluator-e2e-appendix-a-request-001` name 11-1 and 11-6 in `statements` as representatives; the checks run on all of them.

### 7.3 `core-verifier`

- `{"accepted": true}`: the report must be accepted, and any reported reason fails the case. `reasons` is not allowed.
- `{"accepted": false, "reasons": <code set>}`: the report must be rejected; `reasons` is required. A case lists a code under `mustInclude` only where the specification ties that code to the failure; otherwise the code set stays empty and only the rejection is expected.

### 7.4 `core-validator`

- `{"valid": true}`: the object must be valid, and any reported error fails the case. `errors` is not allowed.
- `{"valid": false, "errors": {"mustInclude": [<entry>…], "mustNotInclude": [<entry>…]}}`: `errors` is required. An entry is `{"code": "<core code>", "pointer": "<JSON Pointer>"}` with `pointer` optional. An entry is matched by an actual error with the same `code` and, if the entry has a `pointer`, the same pointer. A case fixes a pointer only where it is unambiguous (the offending member or value itself). The same entry must not be in both lists. Implementation `detail` codes are never compared.

### 7.5 `core-issuer`

```json
"expected": {
  "protectedHeader": { "alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": "https://validator.example/issuer#key-1" },
  "payload": { "id": "<credential id>", "digest": { "algorithm": "sha-256", "value": "…" } }
}
```

- `protectedHeader` (required, a JSON object) is compared as an exact JSON object with the decoded protected header: no missing, extra or duplicate members. Its bytes are not compared, because §8.1 does not fix the member order.
- `payload` (required) is an ArtifactRef to the expected credential in the case's index. It is compared with the decoded JWS payload as JSON, after JCS canonicalisation (RFC 8785) of both.
- Every issuer case also requires, without a member of its own (§8.1): compact serialization with three segments, strict unpadded base64url, a 64-byte `R‖S` signature that verifies with the public key of `inputs.privateKey`, and no `vc` wrapper.
- Issuer cases are positive only: the adapter protocol defines no refusal result.

## 8. Examples

One complete `case.json` per class. They are the example cases of the tooling's tests (`tests/examples/valid/`) and pass `check` together with their input files. Their input files are illustrative stand-ins, and the section numbers are illustrative. Each `case.json` is generated from `src/case.json` (the digests are `@digest:` placeholders there); `report.jws`, `trust-policy.json` and `keys/TEST-ONLY-issuer-a.private.jwk.json` are generated and not committed.

### 8.1 Example: `core-evaluator`

`cases/core-evaluator/evaluator-expired-report-001/case.json`:

```json
{
  "id": "evaluator-expired-report-001",
  "title": "An expired report is excluded and the requirement stays UNKNOWN.",
  "description": "The only report for the requirement has expired at evaluatedAt, so no admissible evidence remains.",
  "class": "core-evaluator",
  "specRefs": [
    {
      "section": "11"
    }
  ],
  "extensions": [],
  "status": "active",
  "requiresDomainSupport": [
    {
      "id": "https://definitions.example/height",
      "digest": {
        "algorithm": "sha-256",
        "value": "a89c1b81844d15db996bb8a586bfd11f6bde1dc8393e36b2399d40a2173cd316"
      }
    }
  ],
  "inputs": {
    "request": {
      "id": "https://evaluator.example/requests/expired-report",
      "digest": {
        "algorithm": "sha-256",
        "value": "79e7655f09f4640ec1d686215aaa458d212605a6daadb507e86fd323b8cf6991"
      }
    },
    "authorizedTrustPolicies": [
      {
        "id": "https://evaluator.example/policies/default",
        "digest": {
          "algorithm": "sha-256",
          "value": "f69dbe83182fdec9701e26e2664b91e43f4d9074dbc48a1e55670b8115b4d66f"
        }
      }
    ],
    "supportedDefinitions": [
      {
        "id": "https://definitions.example/height",
        "digest": {
          "algorithm": "sha-256",
          "value": "a89c1b81844d15db996bb8a586bfd11f6bde1dc8393e36b2399d40a2173cd316"
        }
      }
    ]
  },
  "expected": {
    "evaluationStatus": "completed",
    "result": "NOT_ASSESSABLE",
    "errors": {
      "mustInclude": [],
      "mustNotInclude": []
    },
    "requirementResults": [
      {
        "id": "height-completeness",
        "outcome": "UNKNOWN",
        "reasons": {
          "mustInclude": [
            "NO_ADMISSIBLE_EVIDENCE"
          ]
        },
        "acceptedTrace": [],
        "excludedTrace": [
          {
            "report": "https://validator.example/reports/2026-0042",
            "assertion": "a1",
            "reasons": {
              "mustInclude": [
                "EXPIRED"
              ]
            }
          }
        ]
      }
    ]
  }
}
```

### 8.2 Example: `core-verifier`

`cases/core-verifier/verifier-invalid-time-001/case.json`:

```json
{
  "id": "verifier-invalid-time-001",
  "title": "Rejects a report whose validUntil is before its validFrom.",
  "class": "core-verifier",
  "specRefs": [
    {
      "section": "8.1"
    }
  ],
  "extensions": [],
  "status": "active",
  "inputs": {
    "report": {
      "id": "https://validator.example/reports/2026-0042",
      "digest": {
        "algorithm": "sha-256",
        "value": "1e3cdd99b95537777aa0536f0468dad7a5a6c38625432d6ff829815870ef8b44"
      }
    },
    "trustPolicy": {
      "id": "https://verifier.example/policies/default",
      "digest": {
        "algorithm": "sha-256",
        "value": "f69dbe83182fdec9701e26e2664b91e43f4d9074dbc48a1e55670b8115b4d66f"
      }
    }
  },
  "expected": {
    "accepted": false,
    "reasons": {
      "mustInclude": [
        "INVALID_TIME"
      ],
      "mustNotInclude": [
        "INVALID_SIGNATURE"
      ]
    }
  }
}
```

### 8.3 Example: `core-validator`

`cases/core-validator/validator-profile-unknown-member-001/case.json`:

```json
{
  "id": "validator-profile-unknown-member-001",
  "title": "Rejects a profile with a member the specification does not define.",
  "class": "core-validator",
  "specRefs": [
    {
      "section": "4.1"
    }
  ],
  "extensions": [],
  "status": "active",
  "inputs": {
    "object": {
      "id": "https://evaluator.example/profiles/unknown-member",
      "digest": {
        "algorithm": "sha-256",
        "value": "c8978fc5e312cfbc7dbc326715f097cc17ecb8dd0e0fae65daeba1eba03e5f25"
      }
    },
    "type": "FitnessProfile"
  },
  "expected": {
    "valid": false,
    "errors": {
      "mustInclude": [
        {
          "code": "INVALID_PROFILE",
          "pointer": "/unexpected"
        }
      ],
      "mustNotInclude": []
    }
  }
}
```

### 8.4 Example: `core-issuer`

`cases/core-issuer/issuer-report-credential-001/case.json`:

```json
{
  "id": "issuer-report-credential-001",
  "title": "Signs a report body as a FitnessReportCredential with ES256.",
  "class": "core-issuer",
  "specRefs": [
    {
      "section": "8.1"
    }
  ],
  "extensions": [],
  "status": "active",
  "inputs": {
    "reportBody": {
      "id": "https://validator.example/reports/2026-0042",
      "digest": {
        "algorithm": "sha-256",
        "value": "bcf75b74c79ee1b9e50e89d046db5f33feda3a9c26c7ff3cee0e09439f276a13"
      }
    },
    "id": "https://validator.example/reports/2026-0042",
    "issuer": "https://validator.example/issuer",
    "validFrom": "2026-01-01T00:00:00Z",
    "validUntil": "2026-12-31T23:59:59Z",
    "kid": "https://validator.example/issuer#key-1",
    "privateKey": {
      "id": "https://validator.example/keys/issuer-a",
      "digest": {
        "algorithm": "sha-256",
        "value": "3f1927638ecd7fad7e9d7aeb7040b23c92bbfb36f09ee89d795d2297e33ca7fc"
      }
    }
  },
  "expected": {
    "protectedHeader": {
      "alg": "ES256",
      "typ": "vc+jwt",
      "cty": "vc",
      "kid": "https://validator.example/issuer#key-1"
    },
    "payload": {
      "id": "https://validator.example/reports/2026-0042",
      "digest": {
        "algorithm": "sha-256",
        "value": "90cdf122d623a1969e91d58e53ad15b38695f30fb7222b8a6ab88d1c1f938745"
      }
    }
  }
}
```

## 9. Writing a case

1. Pick the class and a new id; create `cases/<class>/<id>/src/`.
2. Put the sources of the inputs into `src/` (or use shared ones from `fixtures/`) and list every artifact in `src/manifest.json` ([`generator.md`](generator.md)).
3. Write `src/case.json`: title, `specRefs` to the sections the expected result follows from, `statements` naming the inventory statements it tests ([`coverage.md`](coverage.md)), `inputs` as ArtifactRefs whose digests are `@digest:<output>` placeholders, `expected` per section 7.
4. Run `off-conformance generate --case <id>`, then `off-conformance check --case <id>` until it reports no findings. Commit `src/` and the generated files that are not git-ignored.
5. If the specification is ambiguous for the case, open an issue on the specification repository, set `status` to `disputed` and link the issue.

## 10. `off-conformance check`

```
off-conformance check [<suite dir>] [--case <id>]...
```

- `<suite dir>` is the directory that contains `cases/`; default: the current directory. A missing or empty `cases/` directory means `0 cases`.
- `check` first regenerates every case from its sources in a temporary directory and applies the rules of this document to the regenerated cases; it also compares the working tree with them, reports stale files and committed JWS or private keys ([`generator.md`](generator.md), "check"). It writes nothing, so it works on a fresh checkout without generated files.
- `--case <id>` (repeatable) checks only the named case directories. The suite-wide rules that involve them (duplicate ids, the `replacedBy` target) still consider every case.
- When the suite has `inventory/statements.json`, the vendored spec text or a case with `statements`, `check` also checks the inventory against the vendored spec text and the `statements` of every case (PROJ-12, [`coverage.md`](coverage.md)). Findings about the inventory use `inventory` as case id; they are reported only when the whole suite is checked.
- **No findings:** stdout lists the number of checked cases per class and the total, e.g. `core-verifier: 12 cases` and `40 cases checked, no findings`; exit `0`.
- **Findings:** stdout has every finding, one per line, and nothing else; a count goes to stderr; exit `1`. Every finding is reported, not only the first, and a broken case never stops the check of the others.

  ```
  <case id>: <file>#<JSON Pointer>: <rule>: <message>
  ```

  - `<case id>`: the name of the case directory; for an entry that is not inside a case directory (an unknown class directory, a stray file), the entry's name.
  - `<file>`: the path relative to the suite directory, e.g. `cases/core-verifier/verifier-alg-none-001/case.json`.
  - `<JSON Pointer>` (RFC 6901): the offending member or value; empty for the whole file. For a missing member, the object that lacks it.
  - `<rule>`: one of the rules in section 11.
  - Lines are sorted by case id, file, pointer (array indices numerically), rule and message, so two runs over the same suite give byte-identical output. Characters outside printable ASCII are written as escapes.
  - When `case.json` or an index breaks a reading rule or a limit (section 3), only those findings are reported for that file.
- **Usage error** (unknown option, missing suite directory, `--case` naming no case directory): message on stderr, nothing on stdout, exit `2`.
- **Internal error:** message on stderr, exit `3`; no findings are reported, because the check did not complete.

## 11. Rules

The rules from `manifest-missing` on come from the generator (PROJ-4, [`generator.md`](generator.md)); `generate` reports the same rules as errors.

| Rule | Finding |
|---|---|
| `unreadable` | A file or directory cannot be read. |
| `json-bom` | The file starts with a byte order mark. |
| `json-utf8` | The file is not valid UTF-8. |
| `json-syntax` | The file is not valid JSON. |
| `json-duplicate-member` | An object has the same member name twice. |
| `json-non-finite` | A non-finite number (NaN, Infinity, -Infinity). |
| `json-lone-surrogate` | A string contains an unpaired UTF-16 surrogate escape. |
| `json-top-level` | The top-level value is not an object. |
| `limit-size` | The file is larger than 256 KiB. |
| `limit-depth` | Objects and arrays are nested deeper than 16 levels. |
| `limit-string` | A string or member name is longer than 8 KiB in UTF-8. |
| `limit-number` | A number literal is longer than 40 characters. |
| `layout-class-directory` | An entry under cases/ is not one of the four class directories. |
| `layout-stray-file` | A class directory contains a plain file. |
| `layout-missing-case-json` | A case directory has no case.json. |
| `layout-outside` | case.json resolves outside its case directory. |
| `unknown-member` | A member that the format does not define. |
| `missing-member` | A required member is missing. |
| `type` | A value has the wrong JSON type. |
| `value` | A value is outside the allowed values. |
| `absolute-uri` | A value that must be an absolute URI is not one. |
| `json-pointer` | A validator pointer is not a JSON Pointer. |
| `id-pattern` | A case id does not match <evaluator\|verifier\|validator\|issuer>-<topic>-<nnn>. |
| `id-class-prefix` | The id prefix does not match class. |
| `id-directory` | The id differs from the name of the case directory. |
| `id-duplicate` | Two cases have the same id. |
| `title` | title is not a string of 1 to 200 characters. |
| `class-value` | class is not one of the four core classes. |
| `class-directory` | class differs from the name of the parent directory. |
| `spec-refs` | specRefs is not a nonempty array. |
| `spec-ref-section` | A specRefs section is not of the form <n>[.<n>...]. |
| `spec-ref-row` | A specRefs row is empty or used with a section other than 15.1. |
| `extensions-core` | A core case has a nonempty extensions array. |
| `status-value` | status is not active, disputed or withdrawn. |
| `status-issue` | issue is missing for a disputed case, malformed, or used with another status. |
| `status-withdrawn-reason` | withdrawnReason is missing when withdrawn, or used otherwise. |
| `status-replaced-by` | replacedBy is used with a status other than withdrawn. |
| `replaced-by-target` | replacedBy does not name another existing case of the same class. |
| `domain-support-class` | requiresDomainSupport in a class other than core-evaluator. |
| `domain-support-unsupported` | A requiresDomainSupport entry is not in supportedDefinitions. |
| `inputs` | inputs is not an object or lacks a required input of the class. |
| `validator-type` | A validator case names a type outside the seven allowed types. |
| `artifact-ref` | A value is not an ArtifactRef (id and digest). |
| `digest` | A digest is not sha-256 with 64 lower-case hexadecimal characters. |
| `index-location` | inputs.artifacts is not a path inside the case directory. |
| `index-missing` | The artifact index does not exist. |
| `index-id` | An index entry id is not an absolute URI. |
| `index-path` | An index path is not confined to the case directory. |
| `index-file-missing` | The file of an index entry does not exist or is not a regular file. |
| `index-file-case` | A path differs from the name on disk only in letter case. |
| `index-digest-mismatch` | The SHA-256 of a file differs from its index entry. |
| `index-duplicate-entry` | The index lists the same id and digest twice. |
| `artifact-ref-unresolved` | An ArtifactRef has no index entry with the same id and digest. |
| `evaluation-status-value` | evaluationStatus is not completed or error. |
| `result-value` | result is not FIT, NOT_FIT, NOT_ASSESSABLE or null. |
| `evaluation-coherence` | result and errors do not fit evaluationStatus. |
| `requirement-results-required` | A completed evaluator case has no requirementResults. |
| `requirement-id-duplicate` | Two requirementResults have the same id. |
| `outcome-value` | outcome is not PASS, FAIL, UNKNOWN or CONFLICT. |
| `predicate-value` | predicate is not PASS or FAIL. |
| `verifier-reasons` | reasons does not fit accepted. |
| `validator-errors` | errors does not fit valid. |
| `code-unknown` | A code is not in the core code list of OFF §11. |
| `code-set-conflict` | The same code or entry is in both mustInclude and mustNotInclude. |
| `code-unspecified` | UNSPECIFIED is listed under mustInclude. |
| `issuer-protected-header` | protectedHeader is missing or not an object. |
| `issuer-payload` | payload is missing. |
| `statements` | statements is not a nonempty array of statement ids without duplicates. |
| `statement-unknown` | A case names a statement id that is not in the inventory. |
| `statement-spec-ref` | A named statement's section (or a parent section) is not in specRefs. |
| `inventory-missing` | The inventory or the vendored spec text is missing. |
| `inventory-commit` | specCommit differs from the commit of the vendored spec text. |
| `statement-id` | A statement id is not <section>-<n> of its own section, or is used twice. |
| `statement-section` | A statement's section is not a section 1 to 15 of the spec text. |
| `statement-text` | A statement's text is not found verbatim in its section of the spec text. |
| `statement-keyword` | A BCP 14 keyword of sections 1 to 15 lies in no statement or in several. |
| `statement-level` | A statement's level is not the strongest keyword of its text. |
| `statement-class` | An extension-section statement or a 15.1 row has the wrong class. |
| `statement-row` | A row of the section 15.1 table has no statement or more than one. |
| `statement-justification` | A justification has an unknown category, is not one sentence, or belongs to a statement that a case names. |
| `manifest-missing` | A case directory has no src/manifest.json. |
| `manifest-invalid` | src/manifest.json is not a valid manifest. |
| `source-missing` | A source file under src/ does not exist. |
| `source-invalid` | A source is not strict JSON or has no output or JCS form. |
| `fixture-unknown` | A fixtures: source names no file under fixtures/. |
| `example-unknown` | An examples: source names no vendored example file or signed report. |
| `example-report` | An example's signed report cannot be rebuilt with its pinned digest. |
| `output-path` | An output path is not allowed or collides with another output. |
| `placeholder-invalid` | A string looks like a placeholder but is malformed. |
| `placeholder-target` | A @digest: placeholder names no output of the case. |
| `placeholder-cycle` | @digest: placeholders form a cycle. |
| `key-name` | A key name has characters other than lower-case letters, digits and hyphens. |
| `operation-invalid` | An adversarial operation is malformed or cannot produce its defect. |
| `operations-conflict` | Operations or the nonce mode of a signature contradict each other. |
| `signature-invalid` | A generated signature does not verify (generator error). |
| `generated-missing` | A committed generated file is missing. |
| `generated-differs` | A generated file differs from the regenerated bytes. |
| `stale-file` | A file in a case directory is neither under src/ nor a generated output. |
| `committed-jws` | A file outside the git-ignored outputs contains a JWS. |
| `committed-private-jwk` | A file outside the git-ignored outputs contains a JWK with d (except the published TEST-ONLY keys of the vendored examples). |
