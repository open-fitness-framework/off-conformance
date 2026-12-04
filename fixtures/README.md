# Shared fixtures

The synthetic fixture world of the core evaluator cases (PROJ-6, PROJ-10), the core verifier cases (PROJ-7), the core validator cases (PROJ-8, PROJ-14) and the core issuer cases (PROJ-9). Every name is under a reserved `.example` domain and every value is made up. A case copies the fixtures it uses into its own directory with `off-conformance generate` (git-ignored copies); `@digest:` and `@key:` placeholders in a fixture are resolved in the context of that case ([`docs/generator.md`](../docs/generator.md)).

## Keys and issuers

Test keys are derived from their names (PROJ-4); no key file is committed. The trust policy carries the public keys of the trusted issuers as `@key:<name>.x` / `@key:<name>.y`.

| Key name | Issuer | `kid` | Role |
|---|---|---|---|
| `issuer-a` | `https://issuer-a.example` | `https://issuer-a.example#key-1` | Trusted; issues the baseline report |
| `issuer-b` | `https://issuer-b.example` | `https://issuer-b.example#key-1` | Trusted; a second source |
| `issuer-x` | `https://issuer-x.example` | `https://issuer-x.example#key-1` | Not in the trust policy |
| `forger` | – | (uses `https://issuer-a.example#key-1`) | Signs the invalidly signed variant |
| `issuer-a-2` | `https://issuer-a.example` | `https://issuer-a.example#key-2` | A second key of issuer-a; listed only in the policy of `verifier-second-policy-key-001`, signs `issuer-second-key-001` |

## Verifier cases

Every `core-verifier` case signs `credentials/baseline.credential.json` (A1 is the valid baseline JWS) and pins `policies/baseline.json`; each other case changes exactly one thing with one operation of the generator ([`docs/generator.md`](../docs/generator.md) section 6). The definitions are copied only because the policy and the credential pin their digests; they are not inputs of `verify`.

## Issuer cases

Every `core-issuer` case gives `sign` a report body, the report id, issuer, validity times, a `kid` and the private key of the key name in the table above, written by `off-conformance generate` to the git-ignored `keys/TEST-ONLY-<name>.private.jwk.json` (artifact id `https://keys.example/test-only/<name>`). The baseline `issuer-baseline-001` signs `report-bodies/baseline.json` as `https://issuer-a.example/reports/baseline` with `issuer-a`; its expected payload is `credentials/baseline.credential.json`, so the issuer, verifier and validator cases share one reference credential. Every other case changes one place: the inputs (no `validUntil`, issuer-b, key-2, a report id with a query), or the body (`report-bodies/full.json` or a case-specific variant of the baseline body), and its expected credential, a case source, differs from the baseline credential only where §6.1 makes that change visible.

## Validator cases

The `core-validator` cases of §4.1 and §4.2 use five carrier objects: the baseline profile, the baseline report body (`report-bodies/baseline.json`), the baseline trust policy, the baseline request and the baseline credential (its JSON payload). The cases `validator-carrier-*-001` validate them unchanged; every other case changes one carrier in exactly one place, either in a case-specific source or, for byte-level defects, in a `raw` source. Outputs the carrier pins with `@digest:` (definitions; for the request also the profile, the policy and the signed baseline report) are built with `index: false`.

### Object validity per type (PROJ-14)

The cases of PROJ-14 add the two definitions as carriers (`completeness-1` as the measurement, `schema-conformity-1` as the test), two hand-written decision carriers and one full variant per type that uses every optional core member, so a validator that rejects a legal optional member fails. The cases `validator-carrier-definition-*`, `validator-carrier-decision-*` and `validator-full-*` validate them unchanged; every other case changes one of them, or a PROJ-8 carrier, in exactly one place. A decision pins the baseline request by digest, so its case also builds the request and what the request pins (`index: false`).

The decisions are written by hand from §11, not produced by an implementation. Their `decidedAt` equals the baseline `evaluatedAt`, and their traces name the baseline report by its credential `id` (or, in the full decision's excluded entry, by the `id` of its `reportResources` entry).

The policy key of `validator-policy-key-private-001` carries a private member `d`. The fixture `policies/private-key-member.json` writes it as the placeholder `@key:issuer-a.d`, which the generator allows only in shared fixtures ([`docs/generator.md`](../docs/generator.md) section 3); the case's copy is git-ignored, so the private scalar of the test key is never committed.

## Time, matching, admission and inventory cases (PROJ-10)

Each of the 42 `core-evaluator` cases of PROJ-10 changes the PROJ-6 baseline case `evaluator-threshold-pass-001` in one described place (the table in [`features/PROJ-10-time-matching-admission-inventory/design.md`](../features/PROJ-10-time-matching-admission-inventory/design.md)). Like PROJ-6, every case has its own request, and a changed profile, policy or report gets its own id named after the case; the changes are case sources, not shared fixtures. The only new fixture is `definitions/completeness-nulls-1.json`, the definition with an optional parameter of the cases `evaluator-parameters-member-order-001` and `evaluator-parameters-omitted-vs-explicit-001`. Further conventions of these cases:

- A pin that the index cannot satisfy is built, not invented: a report, profile or policy that is "not in the index" is generated with `index: false`, so the request pins its real digest; a pin "with a digest other than its bytes'" uses the illustrative digest of `report digest mismatch` or `profile digest mismatch`.
- The forged variant with the baseline report's own id (`evaluator-forged-same-id-001`) is the baseline credential with the value `0.95`, signed by `forger` and pinned as `https://issuer-a.example/reports/baseline-forged.jwt`.
- Another assessment method is `https://methods.example/roads-quality/2` with the illustrative digest of `roads quality method 2`.

## Core coverage gaps (PROJ-15)

The five cases of PROJ-15 add no fixture; each changes one PROJ-14 carrier or the PROJ-6 baseline evaluation in one place:

- `validator-decision-without-request-001`: the full decision without `request`; `validator-profile-import-member-001`: the baseline profile with a last member `imports`, an array with one ArtifactRef to `profiles/schema-conformity.json` (built `index: false`).
- `evaluator-undeclared-extension-report-001`: the baseline credential as `https://issuer-a.example/reports/undeclared-extension`, whose body has the E1 `coverage` of the PROJ-14 validator case (sampled, with a `samplingPlan`) and no `requiredExtensions`.
- `evaluator-profile-reformatted-001`: the request pins the baseline profile bytes (`profile.json`, `index: false`); the index lists the profile id only for `profile-reformatted.json`, a `raw` source with other whitespace and member order (JCS-equal).
- `evaluator-decision-as-report-001`: `decisions/baseline-fit.json`, signed by `issuer-a` like a report, is the only report resource. Its source pins the case's copy of the baseline request, `baseline-request.json` (`index: false`, with the baseline report it pins), because the case's own `request.json` pins the signed decision.

## Subject

Every request and every report binds this snapshot, unless a case changes it (§4.4):

| Field | Value |
|---|---|
| `assetId` | `https://data.example/roads` |
| `representationId` | `https://data.example/roads/geopackage` |
| `snapshotId` | `https://data.example/roads/snapshots/2026-06-01` |
| `digestKind` | `content` |
| `digest` | `1ac17d79b91559dcde75730baf275cb3ac2a8f05ea28365d44c0846b79a5d437` |

## Times

- `evaluatedAt` is `2026-06-15T12:00:00Z` in every request; every other time is set relative to it.
- Baseline report: assessment from `2026-06-10T08:00:00Z` to `2026-06-10T09:00:00Z`, issued and valid from `2026-06-10T10:00:00Z`, valid until `2027-06-10T10:00:00Z`.
- Trust policy: `maxAssessmentAgeSeconds` 2592000 (30 days).

## Files

| File | Content |
|---|---|
| `definitions/completeness-1.json` | `https://definitions.example/completeness/1`: measurement, `decimal`, unit `http://qudt.org/vocab/unit/UNITLESS`, range 0–1, parameter `attribute`. Only the generic checks of §7.1. |
| `definitions/schema-conformity-1.json` | `https://definitions.example/schema-conformity/1`: test, parameter `schema` (an ArtifactRef). |
| `definitions/schema-conformity-2.json` | `https://definitions.example/schema-conformity/2`: the same criterion as a separately pinned definition (row "Schema version differs"). |
| `profiles/height-completeness.json` | Baseline profile: one requirement `completeness`, parameters `{"attribute": "height"}`, condition `gte 0.98`. |
| `profiles/schema-conformity.json` | One requirement `schema-conformity`, parameter `schema`, condition `eq true`. |
| `policies/baseline.json` | Baseline trust policy: `issuer-a` and `issuer-b`, all three definitions allowed for both, 30 days maximum age, `evidenceAccess` `summary`. |
| `credentials/baseline.credential.json` | Baseline report `https://issuer-a.example/reports/baseline`: record `height-completeness`, completed measurement `0.987`. |
| `report-bodies/baseline.json` | The report body (`offReport`) of `credentials/baseline.credential.json` as its own file, the `FitnessReport` carrier of the validator cases; a test keeps both identical. |
| `credentials/forged-fail.credential.json` | Report `https://issuer-a.example/reports/forged-fail`: `0.95`, signed by `forger` under issuer-a's `kid`. |
| `requests/baseline.json` | Baseline request: the subject, `evaluatedAt`, the baseline profile, policy and report. |
| `definitions/completeness-nulls-1.json` | `https://definitions.example/completeness-nulls/1`: the measurement of `completeness-1` whose `parameterSchema` adds an optional boolean `countNulls`. It specifies no default and no normalization, so omitting `countNulls` and stating it are different parameters (§4.1). Used only by PROJ-10. |
| `definitions/completeness-full-1.json` | Full variant of a definition: `https://definitions.example/completeness-detailed/1`, the measurement of `completeness-1` with `requiredDetails`, `dependencies` (an illustrative schema reference) and `dimension`. |
| `profiles/height-completeness-full.json` | Full variant of a profile: `https://profiles.example/roads/height-completeness-full`, the baseline profile with `classification` and a requirement `evidence` object (`allowedIssuers` issuer-a, `allowedMethods` the baseline method, `maxAssessmentAgeSeconds` one year, `allowedCoverage` `["complete"]`, `evidenceAccess` `summary`). |
| `policies/full.json` | Full variant of a trust policy: `https://policies.example/roads/full`, the baseline policy with `allowedMethods` (the baseline method) and `allowedCoverage` `["complete"]`. |
| `policies/private-key-member.json` | The baseline policy whose issuer-a key has a private member `d`, written as `@key:issuer-a.d` (only used by `validator-policy-key-private-001`). |
| `report-bodies/full.json` | Full variant of a report body: the baseline body with `assessment.configuration`, `corrects`, the measurement record with `assertedBy`, `details` and a reference to the evidence item `run-log`, a test record `earl:cantTell` with reason EXECUTION_ERROR, an `inconclusive` measurement without a value and an evidence item with `description`. |
| `decisions/baseline-fit.json` | Completed FIT decision `https://evaluator.example/decisions/baseline-fit` for the baseline request: requirement `completeness` PASS with PREDICATE_SATISFIED and an `acceptedTrace` entry for the baseline report. |
| `decisions/baseline-error.json` | Error decision `https://evaluator.example/decisions/baseline-error` for the baseline request: `result` null, one error INVALID_PROFILE with a message. |
| `decisions/full.json` | Full variant of a decision: completed NOT_ASSESSABLE, requirement `completeness` UNKNOWN with NO_ADMISSIBLE_EVIDENCE and `X_NO_TRUSTED_REPORT`, an `excludedTrace` entry without `assertion` with UNTRUSTED_ISSUER, two `limitations`. |

Requests pin signed reports as `<report id>.jwt` (two variants of one report id, as in `evaluator-report-id-equivocation-001`, add `-pass` and `-fail`, because entries of `reportResources` with the same id must have the same digest, §9); decision traces use the report id itself.

## Illustrative digests

Digests of artifacts that do not exist (the snapshot, the road schema, the assessment method, an evidence log) are the SHA-256 of the UTF-8 text `off-conformance illustrative: <label>`, for example `off-conformance illustrative: roads geopackage snapshot 2026-06-01` for the subject digest above. No case depends on these bytes.
