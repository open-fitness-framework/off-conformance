# PROJ-4: Fixture Generator

**Status:** Planned
**Created:** 2026-11-30

## Dependencies
- PROJ-3 (Case format and suite check): `generate` writes cases in that format, and `check` is extended here.
- Accepted proposal [#2](https://github.com/open-fitness-framework/off-conformance/issues/2): signed fixtures are reproducible rather than committed; cases are self-contained.
- Model: the example build of `off-specification` (`spec/0.3/examples/build.py`, `src/manifest.json`, `@digest:` / `@key:` placeholders). Same placeholder syntax, so case authors learn one notation.

## User Stories
- As a **case author** I want to write readable sources and a manifest and get every derived file (digests, signatures, keys, index, copies of shared fixtures) generated, so that I never compute a digest or a signature by hand.
- As a **case author** I want to produce JWS with exactly one deliberate defect, so that each verifier case tests one rule of OFF §8.1.
- As a **reviewer** I want generation to be byte-reproducible and checked in CI, so that a committed digest can only change together with the source that causes it.
- As a **third-party implementer** I want a complete generated copy of the suite, so that I can run the cases without the Python tooling or after a fresh checkout.
- As the **maintainer** I want no JWS and no private key material in Git, so that secret scanners stay quiet without exceptions.

## Out of Scope
- Real cases in `cases/` and the content of `fixtures/` (PROJ-6 onwards; each case feature adds the fixtures it needs).
- Adapter protocol, runner and the comparison of results against `expected` (PROJ-5).
- The release archive (PROJ-13); it uses `generate --out`.
- Reusing the `off-specification` examples as cases (PROJ-11 decides).
- Signing anything other than report credentials (no signed decisions, no other JOSE objects).
- Keys other than P-256, and key material from outside the suite.

## Source Model

### Case layout
```
cases/<class>/<id>/
  src/manifest.json          what to build (committed)
  src/case.json              case.json with placeholders (committed)
  src/…                      case-specific sources (committed)
  case.json                  generated, committed
  artifacts.json             generated, committed
  <outputs from src/>        generated, committed (e.g. request.json, readable credentials)
  <signed reports>.jwt       generated, not committed
  keys/TEST-ONLY-<name>.private.jwk.json   generated, not committed (sign cases only)
  <copies of shared fixtures>              generated, not committed
fixtures/                    shared sources (committed), referenced by many cases
```

### Manifest (`src/manifest.json`)
Lists every artifact of the case:
- `id`: the artifact URI (goes into `artifacts.json`).
- `source`: a path in `src/`, or `fixtures:<path>` for a shared fixture.
- `output`: a path in the case directory.
- optional `raw: true`: the source is copied byte for byte (for byte-level cases: duplicate members, odd numbers, BOM); placeholder tokens in it are still replaced as text.
- optional `index: false`: the output is not an input and is not listed in `artifacts.json`.
- optional `sign`: the output is a JWS of the source credential, with
  - `key`: name of the signing key;
  - `kid`: the JWS `kid` (independent of `key`, so a case can sign with a key other than the one the `kid` names);
  - optional `nonce`: `rfc6979` (default), `label:<text>`, `short-r` or `short-s`;
  - optional `operations`: list of adversarial operations, applied in order;
  - optional `credentialOutput`: where the readable credential (the JWS payload, formatted) is written; committed.
- optional key outputs: a private test key `keys/TEST-ONLY-<name>.private.jwk.json` for `core-issuer` cases.

`case.json` is generated from `src/case.json` like any other source.

### Placeholders
- `@digest:<output>`: the SHA-256 (64 lower-case hex) of another output of the same case.
- `@key:<name>.x`, `@key:<name>.y`: the base64url public coordinates of a name-derived key.
- A placeholder is a whole JSON string value. `@@` at the start of a string escapes a literal `@`.
- They work in case sources and in shared fixtures; a shared fixture is resolved in the context of the case that uses it.

### Keys
- A key name is lower-case letters, digits and hyphens (e.g. `issuer-a`).
- The private scalar is `int(SHA-256("off-conformance test key: " + name)) mod n`, retried with a counter suffix if it is 0 (`docs/stack.md`).
- Private keys exist only as generated, git-ignored files named `TEST-ONLY-…`.

### Signatures
- The JWS payload is always the JCS form of the credential source (after placeholders and payload operations).
- Nonces:
  - `rfc6979` (default): deterministic ECDSA per RFC 6979.
  - `label:<text>`: the nonce is derived from the key name and the label (HMAC-SHA-256, reduced mod n). Not RFC 6979, but identical on every run.
  - `short-r` / `short-s`: derived nonces tried in a fixed order until `r` (or `s`) is below 2²⁴⁸, i.e. its first byte is zero.
- Every signature, from any nonce mode, is verified with `cryptography` before it is written; a signature that does not verify is a generator error, never a case.

### Adversarial operations
Each variant has exactly one defect. Operations on header or payload run **before** signing (the signature over the changed bytes is valid); operations on the signature or the segments run **after** signing.

| Stage | Operation | Effect |
|---|---|---|
| before | `header-set` / `header-remove` | set or remove a header member (wrong or missing `typ`/`cty`, changed `alg`, unknown member, `crit`, `b64: false`) |
| before | `header-bytes` | literal header bytes (duplicate members, odd formatting) |
| before | `payload-wrap-vc` | wrap the credential as `{"vc": …}` |
| before | `payload-set` / `payload-remove` | change payload members (`iss`, `iat`, `exp`, `nbf`; remove required members) |
| before | `payload-bytes` | literal payload bytes (duplicate members, a non-JCS payload signed as it is) |
| before | `embed-jwk` | add a `jwk` header member with the public key of the signing key |
| after | `alg-none` | header `alg: none`, empty signature segment |
| after | `hmac` | header `alg: HS256`, HMAC over the issuer's public key bytes |
| after | `der-signature` | signature in ASN.1 DER instead of `R‖S` |
| after | `high-s` | `s` replaced by `n − s` (valid; verifiers must accept it) |
| after | `reformat-payload` | payload segment replaced by an indented form of the same JSON |
| after | `tamper-payload` | one payload value changed after signing |
| after | `truncate-signature` / `extend-signature` | 63 or 65 signature bytes |
| after | `b64-padding`, `b64-standard-alphabet`, `b64-noncanonical-bits`, `b64-whitespace` | malformed base64url in a chosen segment |
| after | `segments` | two or four segments instead of three |

Contradicting combinations (e.g. `alg-none` with `der-signature`) are rejected by the generator.

### Output format
JSON outputs (not `raw`): UTF-8 without escaping non-ASCII characters, two-space indentation, LF, one final newline, members in source order.

## Acceptance Criteria

**`generate`**
- [ ] AC-1: Given a case with a manifest, sources and placeholders, when `off-conformance generate` runs, then every output of the manifest exists, every placeholder is replaced, `artifacts.json` lists every output except those with `index: false` with its `id`, SHA-256 and path, and the generated case passes `check`.
- [ ] AC-2: Given a clean checkout, when `generate` runs twice, then the second run changes no file (same bytes, same modification time).
- [ ] AC-3: Given the example cases under `tests/` with committed SHA-256 values of every generated file (golden digests), when `generate` runs, then every generated file matches its golden digest, so a run on another platform (e.g. Windows) produces the same bytes; path separators, line endings and locale do not affect any output.
- [ ] AC-4: Given a file in a case directory that is neither under `src/` nor an output of the manifest, when `generate` runs, then the file is removed and listed in the summary.
- [ ] AC-5: Given `--case <id>` (repeatable), when `generate` runs, then only those cases are built; an unknown id exits `2`.
- [ ] AC-6: Given `--out <dir>`, when `generate` runs, then `<dir>` contains a complete generated copy of the suite (`cases/` with all generated files including JWS and keys, `fixtures/`, `schema/`, `LICENSE`, `LICENSE-DATA`) and the working tree is unchanged.
- [ ] AC-7: Given one case with an error (unknown placeholder target, placeholder cycle, unknown key name, unknown fixture, invalid manifest, contradicting operations), when `generate` runs, then the error is reported with case id, file and JSON Pointer, nothing is written for that case, the other cases are built, and the exit code is `1`.
- [ ] AC-8: Given a successful run, then stdout shows per class the number of cases built, files written and files removed; exit `0`. Usage errors exit `2`, internal errors `3`.
- [ ] AC-9: Given a source marked `raw`, when `generate` runs, then the output equals the source byte for byte except for replaced placeholder tokens.
- [ ] AC-10: Given a source with a string `@@digest:x`, when `generate` runs, then the output contains the literal string `@digest:x`.
- [ ] AC-11: Given a shared fixture with `@key:issuer-a.x` used by two cases, when `generate` runs, then both copies contain the same coordinate, and each copy is resolved in its own case.

**Keys**
- [ ] AC-12: Given the key name `issuer-a`, when the key is derived, then its private scalar equals `int(SHA-256("off-conformance test key: issuer-a")) mod n` and the public coordinates from `@key:issuer-a.x` / `.y` belong to it (checked against `cryptography`).
- [ ] AC-13: Given an issuer case, when `generate` runs, then the private key is written to `keys/TEST-ONLY-<name>.private.jwk.json` as a P-256 JWK with `kty`, `crv`, `x`, `y`, `d`, and the file is git-ignored.
- [ ] AC-14: Given a key name with characters outside lower-case letters, digits and hyphens, when `generate` runs, then it is an error.

**Signatures**
- [ ] AC-15: Given the RFC 6979 test vectors for P-256 with SHA-256 (RFC 6979 A.2.5), when the generator signs with nonce `rfc6979`, then the signatures equal the vectors.
- [ ] AC-16: Given the same vectors, when the generator's explicit-nonce signing routine is given the vectors' nonces, then it produces the same signatures (cross-check of both signing paths).
- [ ] AC-17: Given a signed artifact, then its JWS has the protected header `{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":<kid>}` unless an operation changes it, its payload is the JCS form of the credential, its signature is 64 bytes `R‖S`, and it verifies with `cryptography` under the key's public key.
- [ ] AC-18: Given nonce `label:<text>`, when the artifact is generated twice, then both signatures are identical and differ from the RFC 6979 signature of the same payload.
- [ ] AC-19: Given nonce `short-r` (`short-s`), when the artifact is generated, then the first byte of `r` (`s`) is zero and the signature verifies.
- [ ] AC-20: Given the explicit-nonce routine produces a signature that does not verify (simulated in a test), when `generate` runs, then it is a generator error and no file is written for that case.
- [ ] AC-21: Given `credentialOutput`, when `generate` runs, then the readable credential is written in the output format and its JCS form equals the decoded JWS payload.

**Adversarial operations**
- [ ] AC-22: Given each operation of the catalogue applied alone to a valid credential, when the JWS is generated, then the result shows exactly the described defect and nothing else: for every "before" operation the signature verifies over the changed segments; for every "after" operation except `high-s` the JWS differs from the valid one only in the described part.
- [ ] AC-23: Given `high-s`, when the JWS is generated, then `s` is greater than n/2 and the signature verifies.
- [ ] AC-24: Given `hmac`, when the JWS is generated, then the header has `alg: HS256` and the signature is the HMAC-SHA-256 of the signing input keyed with the issuer's public key bytes (the uncompressed point encoding).
- [ ] AC-25: Given `embed-jwk`, when the JWS is generated, then the header contains a `jwk` member with the public key of the signing key and the signature verifies under that key.
- [ ] AC-26: Given several operations, when the JWS is generated, then they are applied in the listed order; a contradicting combination is an error (AC-7).

**`check` extended**
- [ ] AC-27: Given a fresh checkout without generated files, when `off-conformance check` runs, then it regenerates every case in a temporary directory and applies the PROJ-3 rules to the regenerated cases; with valid sources it exits `0`, and it writes nothing to the working tree.
- [ ] AC-28: Given a committed output (e.g. `case.json`, `request.json`, a readable credential, `artifacts.json`) whose bytes differ from the regenerated ones, when `check` runs, then it is a finding naming the file and advising `off-conformance generate`.
- [ ] AC-29: Given a file in a case directory that is neither under `src/` nor an output of the manifest, when `check` runs, then it is a finding (this replaces "no finding" in PROJ-3 EC-5).
- [ ] AC-30: Given a file outside the git-ignored patterns (in `cases/` or `fixtures/`) that contains a JWS compact serialization or a JWK with a `d` member, when `check` runs, then it is a finding.
- [ ] AC-31: Given a case directory without `src/manifest.json`, when `check` or `generate` runs, then it is a finding or error for that case.

**Repository and documentation**
- [ ] AC-32: Given `.gitignore`, then generated JWS, `keys/TEST-ONLY-*` and copies of shared fixtures in case directories are ignored; given `.gitattributes`, then `cases/**` and `fixtures/**` are `-text`.
- [ ] AC-33: Given `docs/generator.md`, then it describes the manifest, placeholders, key derivation, nonce modes, every operation with its stage and effect, the output format, what is committed and what is generated, and the commands `generate` and `check`, each with an example.
- [ ] AC-34: Given the test suite, then it contains example cases under `tests/` for each class, including at least one per operation and per nonce mode, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: Two outputs of a case reference each other's digest (`@digest` cycle) → error naming the cycle; nothing written for the case.
- EC-2: A `@digest` target is an output with `index: false` → allowed (e.g. a credential's digest inside a request).
- EC-3: A shared fixture is used by a case but changed afterwards → `check` reports the case's committed outputs that pin it as different until `generate` runs.
- EC-4: `short-r` and `short-s` both requested for one signature → error (contradicting combination).
- EC-5: `label:` with an empty text → error.
- EC-6: The derived scalar is 0 for a name → retried with the counter suffix; documented in `docs/generator.md` (practically never happens; tested by forcing it).
- EC-7: An output path in the manifest that leaves the case directory, collides with another output, or lies under `src/` → error.
- EC-8: `raw` source with invalid UTF-8 or a BOM → copied as it is (that may be the point of the case); only placeholder tokens are replaced.
- EC-9: `--out` pointing to an existing non-empty directory → exit `2` without writing, unless it is empty.
- EC-10: `generate` interrupted halfway → the next run produces the complete, correct state; a case is never left with a mix of old and new outputs that `check` would accept.
- EC-11: A new `cryptography` version changes nothing in RFC 6979 or JCS output → `check` stays green; if it ever did, `check` fails on every signed output (runbook in `docs/operations.md`).

## Technical Requirements (optional)
- No network access, no clock: every timestamp in a generated file comes from a source.
- `cryptography` for keys, RFC 6979 signing and every verification; `rfc8785` for JCS (`docs/stack.md`). The explicit-nonce routine is used only for `label:`, `short-r` and `short-s`.
- Output and exit codes follow `docs/design-system.md`.

## Open Questions
- [ ] _none_

## Product Decisions
- Source model of `off-specification`'s example build, with keys derived from names instead of committed and shared fixtures copied per case (2026-11-30).
- `case.json` is generated from `src/case.json`, so its pins are filled like every other digest (2026-11-30).
- Committed: everything under `src/`, every generated JSON that is readable and pins bytes (`case.json`, `artifacts.json`, requests, readable credentials). Not committed: JWS, private keys, copies of shared fixtures (2026-11-30).
- Non-RFC 6979 signatures are deterministic too (`label:`, `short-r`, `short-s`); "signed fresh in each run" is dropped, because the cases pin report digests (2026-11-30).
- Own explicit-nonce ECDSA routine for test signatures only; every signature verified with `cryptography` before it is written (2026-11-30).
- One defect per variant: header and payload operations before signing, signature and segment operations after (2026-11-30).
- `generate` makes the case directory exactly match the manifest (removes stale files); `check` flags stale files instead of ignoring them (PROJ-3 EC-5 superseded) (2026-11-30).
- `generate --out` for a complete generated copy, used by the release (PROJ-13) and by implementers (2026-11-30).
- `check` guards against committed JWS and private JWKs, independent of the secret scanner (2026-11-30).
- `cases/**` and `fixtures/**` are byte-exact in Git (`-text`), as in `off-specification` (2026-11-30).
