# Fixture Generator

> How case authors write a case of the OFF conformance suite as readable sources, and how `off-conformance generate` builds every derived file from them (PROJ-4). The case format the generator writes is in [`case-format.md`](case-format.md). The notation follows the example build of `off-specification` (`src/manifest.json`, `@digest:` / `@key:` placeholders).

## 1. Overview

A case author never computes a digest or a signature by hand. They write:

- `src/manifest.json`: what to build;
- `src/case.json`: the `case.json` of the case, with placeholders for digests;
- further sources in `src/`, or shared sources in `fixtures/`.

`off-conformance generate` then writes `case.json`, `artifacts.json`, every output of the manifest (readable inputs, signed reports, test keys, copies of shared fixtures) and removes everything else from the case directory. Generation is byte-reproducible: signatures are deterministic, test keys are derived from their names, and nothing depends on the clock, the locale or the platform. `off-conformance check` regenerates every case and fails if a committed file differs, so a committed digest can only change together with the source that causes it.

```
cases/<class>/<id>/
  src/manifest.json          what to build (committed)
  src/case.json              case.json with placeholders (committed)
  src/...                    case-specific sources (committed)
  case.json                  generated, committed
  artifacts.json             generated, committed
  <readable outputs>         generated, committed (e.g. request.json, report.credential.json)
  .gitignore                 generated, committed: lists the copies of shared fixtures
  <signed reports>.jwt       generated, not committed
  keys/TEST-ONLY-<name>.private.jwk.json   generated, not committed (core-issuer only)
  <copies of shared fixtures>              generated, not committed
fixtures/                    shared sources (committed)
```

## 2. Manifest

`src/manifest.json` is a JSON object with one member, `artifacts`: an array with one entry per artifact of the case.

| Member | Meaning |
|---|---|
| `id` | The artifact URI; it goes into `artifacts.json`. Required unless `index` is `false`. |
| `output` | The path of the generated file in the case directory. |
| `source` | A path below `src/` (e.g. `request.json` for `src/request.json`), or `fixtures:<path>` for a shared fixture below `fixtures/`. |
| `key` | Instead of `source`: the name of a test key. The output is its private key file and must be `keys/TEST-ONLY-<name>.private.jwk.json`. Only in `core-issuer` cases. |
| `raw` | Optional, default `false`. `true`: the source is copied byte for byte (for byte-level cases: duplicate members, odd numbers, a byte order mark, invalid UTF-8); only placeholder tokens are replaced, as text. |
| `index` | Optional, default `true`. `false`: the output is not an input of the case and is not listed in `artifacts.json`. It can still be a `@digest:` target. |
| `sign` | Optional: the output is a JWS of the source credential (section 5). Not together with `raw` or `key`. |

`sign` has the members:

| Member | Meaning |
|---|---|
| `key` | The name of the signing key. |
| `kid` | The JWS `kid`, independent of `key` (a case can sign with another key than the one the `kid` names). |
| `nonce` | Optional: `rfc6979` (default), `label:<text>`, `short-r` or `short-s` (section 4). |
| `operations` | Optional: adversarial operations, applied in the listed order (section 6). |
| `credentialOutput` | Optional: where the readable credential is written, i.e. the JWS payload in the output format. Committed. |

`case.json` and `artifacts.json` are always generated and are not listed: `case.json` comes from `src/case.json`, `artifacts.json` lists every output with `index` not `false`, in manifest order, with its `id`, SHA-256 and `path`.

**Output paths** are relative paths with `/`; each segment uses only `A-Z a-z 0-9 . _ -` and does not start with a dot. An output must not lie under `src/`, must not be `case.json`, `artifacts.json` or `.gitignore`, and must not collide with another output, also when letter case is ignored or when one output would be a directory of another. Signed outputs end in `.jws` or `.jwt`, and no other output does; only key entries write `keys/TEST-ONLY-*`.

Example (`cases/core-verifier/verifier-invalid-time-001/src/manifest.json`):

```json
{
  "artifacts": [
    {
      "id": "https://validator.example/reports/2026-0042",
      "source": "fixtures:credentials/invalid-time-report.credential.json",
      "output": "report.jws",
      "sign": {
        "key": "issuer-a",
        "kid": "https://validator.example/issuer#key-1",
        "credentialOutput": "report.credential.json"
      }
    },
    {
      "id": "https://verifier.example/policies/default",
      "source": "fixtures:policies/trust-policy.json",
      "output": "trust-policy.json"
    }
  ]
}
```

## 3. Placeholders

A placeholder is a whole JSON string value:

- `@digest:<output>`: the SHA-256 (64 lower-case hexadecimal characters) of another output of the same case, e.g. `"value": "@digest:report.jws"` inside an ArtifactRef of `src/case.json`. The target can be any output, also one with `index: false`, a git-ignored one, `case.json` or `artifacts.json`.
- `@key:<name>.x`, `@key:<name>.y`: the base64url public coordinate of the name-derived key (section 4), e.g. in a trust policy.
- `@key:<name>.d`: the base64url private scalar of the name-derived key (32 bytes, big-endian). Allowed only in a shared fixture that a case copies without signing: the copy is git-ignored, so the private scalar never reaches Git (used by the validator case of a trust policy whose key has a private member). Anywhere else, in a case source, a signed source or an operation value, it is an error. `check` does not count a `d` member whose value is this placeholder as private key material.
- `@@` at the start of a string escapes a literal `@`: `"@@digest:x"` becomes `"@digest:x"`.
- Any other string of the form `@<word>:...` is an error, so a misspelt placeholder never passes silently. Other strings that start with `@` stay as they are.

Placeholders work in case sources, in shared fixtures and in the `value` of the operations `header-set`, `payload-set` and `tamper-payload`. A shared fixture is resolved in the context of the case that uses it: its `@digest:` targets are outputs of that case. In a `raw` source the tokens are replaced as text, including their quotes (`"@digest:x"`); all other bytes stay as they are.

The generator builds the outputs in the order the `@digest:` placeholders require. A target that is no output of the case and a cycle (`a.json` names `b.json`, which names `a.json`) are errors.

## 4. Keys and nonces

**Key names** consist of lower-case letters, digits and hyphens, e.g. `issuer-a`. Every valid name defines a P-256 key; a name with other characters is an error.

**Key derivation:** the private scalar is `d = int(SHA-256("off-conformance test key: " + name)) mod n` (n is the order of the P-256 base point; the hash is read as a big-endian integer). If `d` is 0, which practically never happens, the string gets the suffix `/1`, `/2`, ... (`"off-conformance test key: issuer-a/1"`) until `d` is not 0. The public key is `d·G`. Private keys only exist as generated, git-ignored files `keys/TEST-ONLY-<name>.private.jwk.json`: a P-256 JWK with `kty`, `crv`, `x`, `y`, `d`.

**Nonce modes** of `sign.nonce`:

| Mode | Nonce |
|---|---|
| `rfc6979` (default) | Deterministic ECDSA per RFC 6979 (HMAC-DRBG with SHA-256), from `cryptography`. |
| `label:<text>` | `k = int(HMAC-SHA-256(key = "off-conformance nonce: " + name, message = <text>)) mod n`. Not RFC 6979, but identical on every run. The text must not be empty. |
| `short-r` | Candidates `k_i = int(HMAC-SHA-256(key = "off-conformance nonce: " + name, message = "short-r:" + i)) mod n` for i = 0, 1, 2, ...; the first whose `r` is below 2²⁴⁸ (first byte of its 32-byte encoding is zero) wins. |
| `short-s` | The same with `"short-s:" + i`, until `s` is below 2²⁴⁸. |

`label:` and `short-*` signatures are produced by the generator's explicit-nonce routine (`r` = x coordinate of `k·G` mod n, `s = k⁻¹ (z + r·d) mod n`). A candidate of 0, or one that gives `r` or `s` of 0, is skipped (for `label:` the next candidate uses the message `<text>/1`, `<text>/2`, ...). Every signature, from any mode, is verified with `cryptography` before it is written; a signature that does not verify is a generator error, never a case. Both signing paths reproduce the P-256 / SHA-256 vectors of RFC 6979 A.2.5.

## 5. Signed reports

The JWS of a signed output is the compact serialization

```
BASE64URL(header) . BASE64URL(payload) . BASE64URL(R || S)
```

- **Header:** `{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":<kid>}`, serialized compactly in this member order, UTF-8 without escaping non-ASCII characters.
- **Payload:** the JCS form (RFC 8785) of the credential source after placeholders and payload operations.
- **Signature:** ES256 (ECDSA P-256 with SHA-256) over `header.payload`, 64 bytes `R || S` (32 bytes each, big-endian).
- The file contains the ASCII compact serialization **without a final newline**.

With `credentialOutput`, the signed payload is also written in the output format (section 7); its JCS form equals the decoded JWS payload.

## 6. Adversarial operations

Each operation produces exactly one defect. Operations of stage **before** change the header or the payload before signing, so the signature over the changed bytes is valid. Operations of stage **after** change the signed JWS. An operation is a string (no parameters) or an object `{"op": <name>, ...parameters}`; `value` parameters are JSON values.

| Stage | Operation | Parameters | Effect |
|---|---|---|---|
| before | `header-set` | `member`, `value` | Set a protected header member (replaced in place, or added at the end): wrong `typ`/`cty`, changed `alg`, an unknown member, `crit`, `b64: false`. |
| before | `header-remove` | `member` | Remove a protected header member (it must exist). |
| before | `header-bytes` | `value` (string) | Use these literal header bytes (UTF-8), e.g. duplicate members or odd formatting. |
| before | `payload-wrap-vc` | – | Wrap the credential as `{"vc": <credential>}`. |
| before | `payload-set` | `member`, `value` | Set a top-level payload member (`iss`, `iat`, `exp`, `nbf`, ...). |
| before | `payload-remove` | `member` | Remove a top-level payload member (it must exist). |
| before | `payload-bytes` | `value` (string) | Sign these literal payload bytes as they are (duplicate members, a non-JCS payload). |
| before | `embed-jwk` | – | Add a `jwk` header member with the public key of the signing key. |
| after | `alg-none` | – | Header `alg` becomes `none`, the signature segment is empty. |
| after | `hmac` | – | Header `alg` becomes `HS256`; the signature is HMAC-SHA-256 of the new signing input, keyed with the signing key's public key bytes (uncompressed point `0x04 || X || Y`). |
| after | `der-signature` | – | The signature in ASN.1 DER instead of `R || S`. |
| after | `high-s` | – | `s` becomes the larger of `s` and `n − s`, so it is always above n/2; the signature stays valid (verifiers must accept it). |
| after | `reformat-payload` | – | The payload segment is replaced by the same JSON in the indented output format. |
| after | `tamper-payload` | `member`, `value` | The payload segment is re-encoded (JCS) with one top-level member changed; the value must differ. |
| after | `truncate-signature` | – | 63 signature bytes (the last byte removed). |
| after | `extend-signature` | – | 65 signature bytes (a zero byte appended). |
| after | `b64-padding` | `segment` | Base64 `=` padding appended to the segment; an error if its length is a multiple of 4. |
| after | `b64-standard-alphabet` | `segment` | `-` and `_` replaced by `+` and `/`; an error if the segment has neither. |
| after | `b64-noncanonical-bits` | `segment` | The unused low bits of the last character set to nonzero (same bytes, non-canonical encoding); an error if there are no unused bits. |
| after | `b64-whitespace` | `segment` | A space inserted in the middle of the segment. |
| after | `segments` | `count` (2 or 4) | Two segments (`header.payload`) or four (the signature segment repeated). |

`segment` is `header`, `payload` or `signature`.

Operations are applied in the listed order. Contradicting combinations are errors:

- more than one operation that replaces the signature (`alg-none`, `hmac`, `der-signature`, `high-s`, `truncate-signature`, `extend-signature`);
- `header-bytes` with another header change (`header-set`, `header-remove`, `embed-jwk`, `alg-none`, `hmac`); `payload-bytes` with another payload change or with `credentialOutput`; `reformat-payload` with `tamper-payload`;
- `segments` with count 2 and an operation that needs the signature; a `b64-*` operation on the signature with `alg-none`;
- a non-RFC 6979 nonce with `alg-none` or `hmac`; `short-s` with `high-s`; `short-r` and `short-s` together;
- the same parameterless operation (or `header-bytes`, `payload-bytes`, `tamper-payload`, `segments`) twice, the same `b64-*` operation on the same segment twice;
- a "before" operation listed after an "after" operation.

Example: a report whose signature is DER-encoded:

```json
"sign": {
  "key": "issuer-a",
  "kid": "https://validator.example/issuer#key-1",
  "operations": ["der-signature"]
}
```

and one with an unknown critical header member, signed with a nonce whose `s` is short:

```json
"sign": {
  "key": "issuer-a",
  "kid": "https://validator.example/issuer#key-1",
  "nonce": "short-s",
  "operations": [
    {"op": "header-set", "member": "crit", "value": ["exp"]},
    {"op": "b64-whitespace", "segment": "payload"}
  ]
}
```

## 7. Output format

JSON outputs that are not `raw`: UTF-8 without escaping non-ASCII characters, two-space indentation, LF line endings, one final newline, members in source order. Number literals keep their source text (`1.50` stays `1.50`); only JCS converts numbers. Sources are read strictly: UTF-8 without byte order mark, no duplicate members, no `NaN` or `Infinity`. A source that needs any of these is marked `raw`.

## 8. Committed and generated

| File | Committed |
|---|---|
| everything under `src/` and `fixtures/` | yes |
| `case.json`, `artifacts.json`, readable outputs, `credentialOutput` files, the case's `.gitignore` | yes, generated |
| signed reports (`*.jws`, `*.jwt`) | no (git-ignored by the root `.gitignore`) |
| `keys/TEST-ONLY-<name>.private.jwk.json` | no (git-ignored by the root `.gitignore`) |
| copies of shared fixtures | no (git-ignored by the case's `.gitignore`, which `generate` writes) |

The bytes of the files that are not committed are still fixed by the committed digests. `cases/**` and `fixtures/**` are marked `-text` in `.gitattributes`, so Git never changes their line endings. No JWS and no private key is ever committed, so secret scanners need no exceptions; `check` also guards against it.

## 9. Commands

### `off-conformance generate`

```
off-conformance generate [<suite dir>] [--case <id>]... [--out <dir>]
```

- Builds every case under `<suite dir>/cases` (default: the current directory) and makes each case directory exactly match its manifest: files whose bytes changed are written (unchanged files are not touched, so their modification time stays), files that are neither under `src/` nor outputs are removed.
- `--case <id>` (repeatable) builds only these cases; an unknown id exits `2`.
- `--out <dir>` writes a complete generated copy of the suite instead (`cases/` with `src/` and every generated file including JWS and keys, `fixtures/`, `schema/`, `LICENSE`, `LICENSE-DATA`) to a new or empty directory; the working tree is not touched. A non-empty directory exits `2`.
- A case with an error is not written at all; the others are built. Errors use the line format of `check` (`<case id>: <file>#<JSON Pointer>: <rule>: <message>`, rules in [`case-format.md`](case-format.md) section 11) and exit `1`.
- stdout: the errors, one line `removed <path>` per removed file, then per class the number of cases built, files written and files removed, and the total. Exit `0` on success, `1` with errors, `2` on a usage error, `3` on an internal error.

```
$ off-conformance generate
removed cases/core-verifier/verifier-invalid-time-001/old-report.jws
core-evaluator: 1 case built, 0 files written, 0 files removed
core-verifier: 1 case built, 2 files written, 1 file removed
core-validator: 1 case built, 0 files written, 0 files removed
core-issuer: 1 case built, 0 files written, 0 files removed
4 cases built, 2 files written, 1 file removed
```

An interrupted run leaves files that `check` reports as different; the next `generate` completes them.

### `off-conformance check`

```
off-conformance check [<suite dir>] [--case <id>]...
```

`check` regenerates every case in a temporary directory, which it removes; it writes nothing to the working tree, so it also works on a fresh checkout without generated files. Beyond the rules of [`case-format.md`](case-format.md), which it applies to the regenerated cases, it reports:

- generator errors of a case (the same lines as `generate`);
- a committed output that is missing (`generated-missing`) or whose bytes differ from the regenerated ones (`generated-differs`), with the advice to run `off-conformance generate`; a git-ignored output may be missing, but if present it must be identical too;
- a file in a case directory that is neither under `src/` nor an output (`stale-file`);
- a file outside the git-ignored outputs, in `cases/` or `fixtures/`, that contains a JWS compact serialization (`committed-jws`) or a JWK with a `d` member (`committed-private-jwk`);
- a case directory without `src/manifest.json` (`manifest-missing`).

```
$ off-conformance check --case verifier-invalid-time-001
verifier-invalid-time-001: cases/core-verifier/verifier-invalid-time-001/case.json#: generated-differs: case.json differs from the bytes regenerated from the sources; run off-conformance generate
```

If a new version of `cryptography` or `rfc8785` ever changed RFC 6979 or JCS output, `check` would fail on every signed output; see the runbook in [`operations.md`](operations.md).
