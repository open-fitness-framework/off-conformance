# Shared fixtures

The synthetic fixture world of the core evaluator cases (PROJ-6), the core verifier cases (PROJ-7) and the core validator cases (PROJ-8). Every name is under a reserved `.example` domain and every value is made up. A case copies the fixtures it uses into its own directory with `off-conformance generate` (git-ignored copies); `@digest:` and `@key:` placeholders in a fixture are resolved in the context of that case ([`docs/generator.md`](../docs/generator.md)).

## Keys and issuers

Test keys are derived from their names (PROJ-4); no key file is committed. The trust policy carries the public keys of the trusted issuers as `@key:<name>.x` / `@key:<name>.y`.

| Key name | Issuer | `kid` | Role |
|---|---|---|---|
| `issuer-a` | `https://issuer-a.example` | `https://issuer-a.example#key-1` | Trusted; issues the baseline report |
| `issuer-b` | `https://issuer-b.example` | `https://issuer-b.example#key-1` | Trusted; a second source |
| `issuer-x` | `https://issuer-x.example` | `https://issuer-x.example#key-1` | Not in the trust policy |
| `forger` | – | (uses `https://issuer-a.example#key-1`) | Signs the invalidly signed variant |
| `issuer-a-2` | `https://issuer-a.example` | `https://issuer-a.example#key-2` | A second key of issuer-a; listed only in the policy of `verifier-second-policy-key-001` |

## Verifier cases

Every `core-verifier` case signs `credentials/baseline.credential.json` (A1 is the valid baseline JWS) and pins `policies/baseline.json`; each other case changes exactly one thing with one operation of the generator ([`docs/generator.md`](../docs/generator.md) section 6). The definitions are copied only because the policy and the credential pin their digests; they are not inputs of `verify`.

## Validator cases

The `core-validator` cases of §4.1 and §4.2 use five carrier objects: the baseline profile, the baseline report body (`report-bodies/baseline.json`), the baseline trust policy, the baseline request and the baseline credential (its JSON payload). The cases `validator-carrier-*-001` validate them unchanged; every other case changes one carrier in exactly one place, either in a case-specific source or, for byte-level defects, in a `raw` source. Outputs the carrier pins with `@digest:` (definitions; for the request also the profile, the policy and the signed baseline report) are built with `index: false`.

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

Requests pin signed reports as `<report id>.jwt`; decision traces use the report id itself.

## Illustrative digests

Digests of artifacts that do not exist (the snapshot, the road schema, the assessment method, an evidence log) are the SHA-256 of the UTF-8 text `off-conformance illustrative: <label>`, for example `off-conformance illustrative: roads geopackage snapshot 2026-06-01` for the subject digest above. No case depends on these bytes.
