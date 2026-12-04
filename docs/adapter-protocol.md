# Adapter Protocol

> **Protocol version 1.** How the OFF conformance suite talks to an implementation under test. This document is enough to build an adapter without reading the suite's code. It is the reading of the accepted proposal [#3](https://github.com/open-fitness-framework/off-conformance/issues/3) plus `protocolVersion` in `info`. Feature spec: [PROJ-5](../features/PROJ-5-adapter-protocol-runner/spec.md). The case format is in [`case-format.md`](case-format.md); section numbers (`§`) refer to the OFF specification `0.3-draft`.

## 1. Overview

An **adapter** is a command-line program that wraps one OFF implementation. The runner (`off-conformance run`, section 8) starts it once with `info` and then once per case, with the case directory as input and a file path for the result. The adapter reads only `inputs` of `case.json` and the files of the case's artifact index; it never reads `expected`.

| Class | Command | Result written to `--out` |
|---|---|---|
| — | `info --out <file>` | `info` object (section 6.5) |
| `core-evaluator` | `evaluate --case <dir> --out <file>` | `FitnessDecision` (section 6.1) |
| `core-verifier` | `verify --case <dir> --out <file>` | `verify` result (section 6.2) |
| `core-validator` | `validate --case <dir> --out <file>` | `validate` result (section 6.3) |
| `core-issuer` | `sign --case <dir> --out <file>` | the JWS bytes (section 6.4) |

## 2. Process

- **Arguments:** the adapter command (for example `java -jar off-adapter.jar`) followed by the command and its options exactly as in the table above. `--case` is an absolute path to a directory; `--out` is an absolute path to a file that does not exist yet, in a directory of its own.
- **Working directory:** the directory of `--out`. The environment is passed through unchanged. stdin is empty.
- **Case directory:** every call gets its own copy of the case directory. The adapter may write into it; the next call does not see that.
- **stdout** stays empty; diagnostics go to **stderr**. Output on stdout is a protocol warning (section 7).
- **No network.** An adapter must not access the network: every input is in the case directory, pinned by its digest (OFF §4.3). The runner cannot enforce this; a result that depends on the network is not a conformance result.
- **Timeout:** each adapter process has a time limit from start to exit (runner default 60 seconds, `--timeout`). When it expires, the runner kills the process and all its child processes (the whole process group; the adapter is started in a new session) and records a harness failure.

## 3. Exit codes

| Exit code | Meaning |
|---|---|
| `0` | A result was written to `--out`. The result decides the case, also when it says "rejected" or "invalid". |
| any other | Harness failure: the case counts as failed, whatever was written. Adapters use `2` for a usage error or invalid case content (a missing `inputs` member, an input not in the index, a digest mismatch of an input file) and `3` for an internal error. |

Artifacts that a **request** pins (profile, policies, reports) are part of the evaluation: if they are missing or do not match their digest, the result is an evaluation error or an exclusion in the `FitnessDecision`, not a harness failure.

## 4. Inputs

The adapter reads `inputs` of `case.json` (strict JSON, see [`case-format.md`](case-format.md) section 3). Every `ArtifactRef` (`id` + `digest`) refers to an entry of the case's **artifact index** with the same `id` and digest; the entry's `path` is relative to the case directory.

| Command | `inputs` |
|---|---|
| all | optional `artifacts`: path of the index inside the case directory, default `artifacts.json` |
| `evaluate` | `request` (ArtifactRef); optional `authorizedTrustPolicies` (array of ArtifactRef; default: the request's `trustPolicy`); optional `supportedDefinitions` (array of ArtifactRef, section 5) |
| `verify` | `report` (ArtifactRef of the JWS), `trustPolicy` (ArtifactRef) |
| `validate` | `object` (ArtifactRef), `type`: `FitnessProfile`, `AssertionDefinition`, `TrustPolicy`, `EvaluationRequest`, `FitnessDecision`, `FitnessReport` (the report body), `FitnessReportCredential` |
| `sign` | `reportBody` (ArtifactRef), `id`, `issuer`, `validFrom`, optional `validUntil`, `kid`, `privateKey` (ArtifactRef of a test-only private P-256 JWK) |

## 5. Definition support

A definition the evaluator does not support legitimately yields `UNSUPPORTED_DEFINITION` (OFF §7.1), so support is controlled per case:

- `inputs.supportedDefinitions` of an evaluator case lists the definitions the case expects to be supported. A case that tests `UNSUPPORTED_DEFINITION` omits the definition.
- An implementation that implements the generic checks of §7.1 supports the listed definitions "generically" and reports `"genericSupport": "case-declared"` in `info`; otherwise `"none"`.
- Definitions that need domain checks (for example the consistency rule of §7.3) need an implementation-specific plug-in. `info.supportedDefinitions` lists the definitions an adapter has a plug-in for, as ArtifactRefs. A case names such definitions in `requiresDomainSupport`.
- The runner runs an evaluator case only if every definition of its `requiresDomainSupport` is in `info.supportedDefinitions` (same `id` **and** digest) and every other definition of `inputs.supportedDefinitions` is either listed there too or the adapter reports `"genericSupport": "case-declared"`. Otherwise the case is skipped ("definition support").

## 6. Results

**JSON results** are RFC 8785 JCS: UTF-8 without byte order mark, no insignificant whitespace, members sorted, no trailing newline. They must be strict JSON (no duplicate members, no `NaN` or `Infinity`, valid UTF-8). Members this protocol does not define are allowed in `verify`, `validate` and `info` results; the runner ignores them and lists them for information. The schemas are in [`schema/`](../schema/) (JSON Schema 2020-12, local references only); a result that breaks its schema (a missing or mistyped member) is a harness failure. Results are limited to 16 MiB.

### 6.1 `evaluate`: `FitnessDecision`

The result is the `FitnessDecision` of OFF §11. The runner checks it against the minimal schema [`fitness-decision.schema.json`](../schema/fitness-decision.schema.json) (the required members of §11 and their JSON types) and then compares it with the case ([`case-format.md`](case-format.md) section 7.2). It always requires `type` `FitnessDecision`, `specVersion` `0.3-draft` and `request` equal to the case's `inputs.request`, because §11 fixes them. Members the suite cannot predict (decision `id`, `decidedAt`, `evaluator`, `limitations`, error `message`s) should be set deterministically, but are never compared with an expected value. Two rules of §11 are checked on every evaluator case ([`case-format.md`](case-format.md) section 7.2): **11-1**, `decidedAt` is a valid timestamp that does not precede the request's `evaluatedAt` (skipped when the request has no valid `evaluatedAt`), and **11-6**, an E2 or E4 code appears only when the request declares that extension in `requiredExtensions`. A failed check fails the case with a message naming the statement; it is not a harness failure.

<!-- example: fitness-decision.schema.json -->
```json
{"decidedAt":"2026-11-28T12:00:03Z","errors":[],"evaluationStatus":"completed","evaluator":{"id":"https://city.example/off-evaluator","version":"0.3.0"},"id":"https://city.example/decisions/2026-11-28-1","limitations":[],"request":{"digest":{"algorithm":"sha-256","value":"e059464a7f97c0e33f6837c2059c31982dc8cfd18fc2c8b0caffe9a45298c9b2"},"id":"https://city.example/evaluations/2026-11-28-1.json"},"requirementResults":[{"acceptedTrace":[],"excludedTrace":[{"assertion":"a1","reasons":["EXPIRED"],"report":"https://validator.example/reports/2026-0042"}],"id":"height-completeness","outcome":"UNKNOWN","reasons":["NO_ADMISSIBLE_EVIDENCE"]}],"result":"NOT_ASSESSABLE","specVersion":"0.3-draft","type":"FitnessDecision"}
```

### 6.2 `verify`

| Member | Presence | Content |
|---|---|---|
| `accepted` | Required | `true` if the report credential is accepted (signature, header, payload shape, trust policy; OFF §8.1, §8.2), else `false`. Of the time fields, only those that must be consistent within the credential itself are checked (e.g. `validUntil` later than `validFrom`, OFF §6.1). |
| `reasons` | Required with `accepted: false` | Array of the specification's reason codes (OFF §11). Compared with the case. |
| `details` | Optional | Array of `{"code": <implementation code>, "pointer": <JSON Pointer or "">}` for diagnosis. Never compared. |

`verify` has no evaluation time and the adapter has no clock: expiry or validity relative to an evaluation time (EXPIRED, NOT_YET_VALID, STALE_ASSESSMENT) is not part of `verify`. It is checked by `evaluate` against the request's `evaluatedAt` (OFF §10.2).

<!-- example: verify-result.schema.json -->
```json
{"accepted":false,"details":[{"code":"credential.validity-order","pointer":"/validUntil"}],"reasons":["INVALID_TIME"]}
```

<!-- example: verify-result.schema.json -->
```json
{"accepted":true}
```

### 6.3 `validate`

| Member | Presence | Content |
|---|---|---|
| `valid` | Required | `true` if the object is a valid object of `inputs.type`, else `false`. |
| `errors` | Required with `valid: false` | Array of `{"code": <reason code of OFF §11>, "pointer": <JSON Pointer of the offending member or value>, "detail": <implementation code>}`. `code` is required; `pointer` and `detail` are optional. Cases compare `code` and, where they say so, `pointer`; `detail` is never compared. |

<!-- example: validate-result.schema.json -->
```json
{"errors":[{"code":"INVALID_PROFILE","detail":"unknown-member","pointer":"/unexpected"}],"valid":false}
```

### 6.4 `sign`

The adapter signs the report body as a `FitnessReportCredential` with the private key of `inputs.privateKey` and writes the **JWS compact serialization** as bytes (ASCII, no trailing newline) to `--out`:

- three segments `BASE64URL(protected header) . BASE64URL(payload) . BASE64URL(signature)`, strict unpadded base64url;
- the protected header is exactly `{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":<inputs.kid>}` (member order free);
- the payload is the complete credential (no `vc` wrapper), compared with the case's expected credential after JCS;
- the signature is the 64-byte `R‖S` ES256 signature, verifiable with the public key of `inputs.privateKey` (OFF §8.1).

A JWS that breaks one of these rules fails the case; it is not a harness failure. There is no refusal result: issuer cases are positive only.

### 6.5 `info`

| Member | Presence | Content |
|---|---|---|
| `protocolVersion` | Required from version 1 | The protocol version the adapter implements, an integer. Without it the runner assumes version 0 and warns. |
| `name` | Required | Name of the implementation or adapter. |
| `version` | Required | Its version. |
| `specVersion` | Required | The OFF version it implements, `0.3-draft`. |
| `classes` | Required | The classes it supports: `core-evaluator`, `core-verifier`, `core-validator`, `core-issuer`. Only cases of these classes run; unknown names are ignored with a warning. |
| `supportedDefinitions` | Required | ArtifactRefs of the definitions with a domain plug-in (section 5). |
| `genericSupport` | Required | `case-declared` or `none` (section 5). |
| `extensions` | Required | Extension URIs it supports; `[]` for the core. |

<!-- example: info.schema.json -->
```json
{"classes":["core-evaluator","core-verifier","core-validator","core-issuer"],"extensions":[],"genericSupport":"case-declared","name":"off-core","protocolVersion":1,"specVersion":"0.3-draft","supportedDefinitions":[{"digest":{"algorithm":"sha-256","value":"a89c1b81844d15db996bb8a586bfd11f6bde1dc8393e36b2399d40a2173cd316"},"id":"https://definitions.example/height"}],"version":"0.3.0"}
```

## 7. Harness failures and warnings

| Situation | Effect |
|---|---|
| Exit code other than `0`, killed by a signal, timeout | Harness failure (counts as a failure of the case). |
| No result file, a symbolic link instead of a file, a result over 16 MiB | Harness failure; the runner never follows the link and never reads beyond the limit. |
| A JSON result that is not strict JSON (duplicate member, `NaN`, invalid UTF-8, byte order mark) | Harness failure. |
| A missing or mistyped protocol member; a decision that fails the minimal `FitnessDecision` schema | Harness failure. |
| A malformed JWS from `sign` | The case **fails** (not a harness failure). |
| A valid JSON result that is not in JCS form; output on stdout | Protocol warning; the case is compared normally. |
| Members the protocol does not define | Ignored and listed for information. |
| `info` cannot be started, fails, times out, is invalid, or declares a higher `protocolVersion` than the runner supports | The run stops with exit `2` before any case runs. |

## 8. The runner: `off-conformance run`

```
off-conformance run --adapter "<command>" [<suite dir>] [--class <class>]... [--case <id>]...
                    [--report-dir <dir>] [--timeout <seconds>] [--jobs <n>]
```

- `--adapter` is split into arguments by POSIX shell rules (quotes and backslashes group and escape) and **never run through a shell**: `|`, `$VAR`, `*` reach the adapter literally. On Windows this means a backslash is an escape character too: write paths with forward slashes (`java -jar C:/tools/adapter.jar`) or in single quotes (`java -jar 'C:	oolsdapter.jar'`).
- The runner applies `off-conformance check` to the suite (an invalid suite stops the run with exit `2` before the adapter is called) and runs against a freshly generated copy of it in a temporary directory, so it works on a fresh checkout and never changes the working tree.
- **Selection:** only classes in `info.classes` run (others are skipped, "class not supported"); `--class` and `--case` narrow the selection (unknown values: exit `2`). `active` cases run and count; `disputed` cases run but are reported apart and never change the exit code; `withdrawn` cases do not run and are listed with `replacedBy`. Evaluator cases need definition support (section 5). If no `active` case of the selection can run, the run stops with exit `2` ("nothing to run").
- `--jobs` runs that many adapter calls at the same time; reports do not depend on it.
- **stdout:** one line per class and a total line; progress and diagnostics go to stderr.
- **Exit codes:** `0` every selected active case passed; `1` at least one active case failed or had a harness failure; `2` usage error, invalid suite, unusable `info`, incompatible protocol, or nothing to run; `3` internal error or interruption (Ctrl-C terminates the running adapter processes and writes no reports).

## 9. Reports

With `--report-dir <dir>` (created if missing) the runner writes, replacing the reports of an earlier run and leaving other files alone:

- `summary.json` ([`summary.schema.json`](../schema/summary.schema.json)): `suite` (`version` from a `VERSION` file in the suite directory, `"dev"` without one; `specVersion`), `runner` (version, protocol version), `adapter` (`info` as returned, the effective `protocolVersion`, warnings, undefined `info` members; never the command line), `totals` and `classes` (passed, failed, harness failures, skipped, withdrawn, disputed passed, disputed failed), and `cases` sorted by id with `id`, `class`, `status`, `outcome` (`passed`, `failed`, `harness-failure`, `skipped`, `withdrawn`), failure messages, additional codes, notes, protocol warnings, undefined members, skip reason, `issue` and `replacedBy`.
- `junit.xml`: one `testsuite` per class, one `testcase` per case (`name` = id, `classname` = class); failed → `<failure>`, harness failure → `<error>`, skipped and withdrawn → `<skipped>`, disputed → `<skipped>` with "disputed: passed/failed, see <issue>". Only this file has durations (`time`).
- `report-<class>.txt`: header (suite, runner, adapter name, version and protocol version, warnings, counts), `PASS <id>` and `FAIL <id> (§x.y): <expectation>; got <actual>` lines, then the sections Disputed, Skipped and Withdrawn.
- `cases/<id>/` for every failed case and harness failure: `stdout.txt` and `stderr.txt` of the adapter (each truncated to 64 KiB) and the result file (`result.json` or `result.jws`).

`summary.json` and the text reports contain no timestamps, durations or temporary paths: two runs of the same adapter on the same suite give byte-identical files. Without `--report-dir` nothing is written.

## 10. Versioning

- The protocol version is an integer. A change an existing adapter or runner could misread (a new required member, a changed meaning, a new command) raises it. Purely additive **optional** members in adapter results do not.
- An adapter declares the version it implements in `info.protocolVersion`. The runner accepts every version up to its own; for a higher version it stops with exit `2`, naming both versions. An `info` without `protocolVersion` is version 0; the run continues with the warning "adapter does not declare protocolVersion; treated as 0" in every report.

## History

| Version | Changes |
|---|---|
| 0 | The reading of the accepted proposal [#3](https://github.com/open-fitness-framework/off-conformance/issues/3): commands, inputs, exit codes, JCS results, the `verify`, `validate` and `info` result formats, definition support with `supportedDefinitions` and `genericSupport`. `info` has no `protocolVersion`. |
| 1 | This document. `info` contains `"protocolVersion": 1`. Published as a standalone, versioned document with schemas, the timeout and no-network rules, and the versioning rule. |
