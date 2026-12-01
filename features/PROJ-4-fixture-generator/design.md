# Design: PROJ-4 Fixture Generator

**Spec:** [spec.md](spec.md)

## A) Components
```
src/off_conformance/
+-- jsonio.py        reading sources (duplicates rejected, number text kept), the output format, JCS
+-- keys.py          name-derived P-256 test keys: scalar, public coordinates, private JWK
+-- ecdsa.py         RFC 6979 signing (cryptography), the explicit-nonce routine, nonce modes, verification
+-- operations.py    the catalogue of adversarial operations: stage, parameters, contradicting combinations
+-- jws.py           building one compact JWS: header, JCS payload, signature, operations in order
+-- manifest.py      reading and validating src/manifest.json into a plan of outputs
+-- placeholders.py  finding and replacing @digest:/@key:/@@ in parsed JSON and in raw bytes
+-- generator.py     building a case in memory (dependency order), writing it, stale files, --case, --out
+-- suite_check.py   check extended: regeneration in a temporary directory, comparison, stale files,
|                    committed JWS / private JWK guard; the PROJ-3 rules run on the regenerated cases
+-- cli.py           new subcommand "generate [<suite dir>] [--case <id>]... [--out <dir>]"
docs/generator.md    the generator for case authors (AC-33)
.gitignore           generated JWS and TEST-ONLY keys under any cases/ directory
.gitattributes       cases/** and fixtures/** (also the test suites') byte-exact (-text)
tests/examples/valid/       the four PROJ-3 example cases, converted to the src/manifest model
tests/examples/generator/   example suite: one case per operation and per nonce mode, shared fixtures,
                            raw source, @@ escape, credentialOutput, issuer key output
tests/examples/golden.sha256  SHA-256 of every file generate produces for both example suites (AC-3)
```

How `generate` builds one case:
1. Read `src/manifest.json` and validate it (members, paths, key names, nonce, operations). Errors are collected with their JSON Pointer in the manifest.
2. Plan the outputs: every manifest entry, the `credentialOutput` of a signed entry, `case.json` (always, from `src/case.json`), `artifacts.json` (always) and, if the case copies shared fixtures, a per-case `.gitignore`.
3. Read every source once (case sources from `src/`, shared ones from `fixtures/`) and collect its placeholders. Each `@digest:` target becomes an edge in a dependency graph; an unknown target, a cycle or an invalid key name is an error with the file and pointer of the placeholder.
4. Produce the outputs in dependency order, entirely in memory: replace placeholders, format JSON, sign (and verify) JWS, write the index last.
5. Only if the whole case succeeded: write every file whose bytes differ (atomically, via a temporary file and rename), then remove every file in the case directory that is neither under `src/` nor a planned output, and empty directories. Nothing is written for a case with an error; the other cases continue.

How `check` works now:
1. Regenerate every case of the suite into a temporary directory (removed afterwards); generator errors become findings.
2. Compare: every committed output (`case.json`, `artifacts.json`, readable outputs, credential outputs, `.gitignore`) must exist in the working tree with identical bytes; a git-ignored output (JWS, keys, fixture copies) may be missing, but if present it must be identical. Differences are findings that advise `off-conformance generate`.
3. Stale files in a case directory are findings; a case without `src/manifest.json` is a finding.
4. Every file under `cases/` and `fixtures/` outside the git-ignored outputs is scanned for a JWS compact serialization or a JWK with `d`.
5. The PROJ-3 rules run on the regenerated cases, with the same file names as in the working tree.

## B) Data Model
Nothing is stored beyond the files of the suite.

**Manifest** (`src/manifest.json`): `{"artifacts": [ … ]}`, each entry:
- `id` (absolute URI; required unless `index: false`), `output` (path in the case directory);
- exactly one of `source` (a path under `src/`, or `fixtures:<path>`) or `key` (a key name; the output must be `keys/TEST-ONLY-<name>.private.jwk.json`; only in `core-issuer` cases);
- optional `raw` (boolean), `index` (boolean, default true), `sign` (object, not together with `raw` or `key`).

`sign`: `key`, `kid`, optional `nonce` (`rfc6979` default, `label:<text>`, `short-r`, `short-s`), `operations` (list), `credentialOutput`.

**Operations**: an operation is a string (no parameters) or an object `{"op": <name>, …parameters}`:
- `header-set` (`member`, `value`), `header-remove` (`member`), `header-bytes` (`value`: the literal header text);
- `payload-set` (`member`, `value`), `payload-remove` (`member`), `payload-bytes` (`value`: the literal payload text), `payload-wrap-vc`, `embed-jwk`;
- `tamper-payload` (`member`, `value`): the payload segment is re-encoded with that top-level member changed;
- `b64-padding`, `b64-standard-alphabet`, `b64-noncanonical-bits`, `b64-whitespace` (`segment`: `header`, `payload` or `signature`);
- `segments` (`count`: 2 or 4); the others take no parameters.

**Output paths**: relative, `/`-separated, segments of `A-Z a-z 0-9 . _ -` not starting with a dot; not under `src/`; not `case.json`, `artifacts.json` or `.gitignore`; unique also when letter case is ignored, and no output is a directory of another. Signed outputs end in `.jws` or `.jwt`; no other output does; only key entries write `keys/TEST-ONLY-*`.

**Errors and findings** use the `check` line format `<case id>: <file>#<pointer>: <rule>: <message>` with new rules (`manifest-missing`, `manifest-invalid`, `source-missing`, `source-invalid`, `fixture-unknown`, `output-path`, `placeholder-invalid`, `placeholder-target`, `placeholder-cycle`, `key-name`, `operation-invalid`, `operations-conflict`, `signature-invalid`, `generated-missing`, `generated-differs`, `stale-file`, `committed-jws`, `committed-private-jwk`).

## C) Technical Decisions
- **Placeholders like `off-specification`.** A string value `@digest:<output>` or `@key:<name>.x|.y` is replaced; `@@…` becomes `@…`; another string of the form `@<word>:…` is an error (a typo never passes silently); any other string is kept. In raw sources the same tokens are replaced as text, including their quotes, on the bytes, so invalid UTF-8 or a BOM stays as it is.
- **Number text is kept.** Sources are parsed with the number literals kept as text, so `1.50` stays `1.50` in every readable output. Only JCS converts numbers, as RFC 8785 requires.
- **Output format** is written by our own small serializer (2-space indentation, LF, final newline, non-ASCII unescaped, source member order), so it does not depend on Python's `json` formatting of numbers.
- **RFC 6979 from `cryptography`** (`deterministic_signing`, available in the locked version 50). The explicit-nonce routine computes `r` from the point `k·G` that `cryptography` derives, and `s = k⁻¹(z + r·d) mod n`; it is only used for `label:`, `short-r` and `short-s`, and both paths are tested against RFC 6979 A.2.5.
- **Nonce derivation.** `label:<text>`: `k = int(HMAC-SHA-256(key = "off-conformance nonce: " + name, text)) mod n`. `short-r` / `short-s`: candidates `k_i = int(HMAC-SHA-256(key = "off-conformance nonce: " + name, "short-r:" + i)) mod n` (or `"short-s:" + i`) for i = 0, 1, …, the first that gives a short `r` (`s`) wins. A candidate of 0 (or `r`/`s` of 0) is skipped.
- **Key derivation.** `d = int(SHA-256("off-conformance test key: " + name)) mod n`; if 0, the string gets the suffix `/1`, `/2`, … until it is not.
- **JWS.** Protected header serialized compactly in the order `alg`, `typ`, `cty`, `kid` (UTF-8, no escaping of non-ASCII); payload is JCS; signature `R‖S` (32 + 32 bytes); the file holds the ASCII compact serialization without a final newline (a newline would be part of the JWS for strict readers).
- **One defect per operation.** `high-s` makes `s` the larger of `s` and `n − s`, so it is always high. `alg-none`, `hmac`, `der-signature`, `high-s`, `truncate-signature`, `extend-signature` all replace the signature and exclude each other; `header-bytes` excludes other header operations, `payload-bytes` other payload operations and `credentialOutput`; `reformat-payload` and `tamper-payload` exclude each other; `segments` with 2 excludes signature operations; a non-RFC 6979 nonce excludes `alg-none`/`hmac`, `short-s` excludes `high-s`; a parameterless operation twice, or a "before" operation listed after an "after" operation, is rejected. A `b64-*` operation that would not change the segment (no padding needed, no `-`/`_`, no unused bits) is an error, so an example never silently lacks its defect.
- **Fixture copies out of Git.** Root `.gitignore` covers `**/cases/**/*.jws`, `*.jwt` and `keys/TEST-ONLY-*`; copies of shared fixtures are listed in a per-case `.gitignore` that `generate` writes and that is committed (it is compared by `check` like every committed output).
- **Writing is idempotent and atomic per file.** Unchanged bytes are not rewritten, so the modification time stays (AC-2). An interrupted run leaves files that `check` reports; the next `generate` completes them (EC-10).
- **`--out`** copies `src/` of every case plus all generated files (including JWS and keys), `fixtures/`, `schema/`, `LICENSE` and `LICENSE-DATA` to an empty or new directory; the working tree is not touched.
- **`check` keeps the PROJ-3 rules separate.** The PROJ-3 rule set becomes `check_format` on a given tree; `check` runs it on the regenerated tree. The PROJ-3 tests keep testing the rules directly.
- **The guard does not ask Git.** "Git-ignored" means the patterns the generator itself defines (signed outputs, `keys/TEST-ONLY-*`, fixture copies of the manifest); a test keeps `.gitignore` in line with them. A JWS is three base64url segments whose first decodes to a JSON object; a private JWK is a JSON object with `kty` and `d`.

## D) Dependencies
- `cryptography` (runtime, `docs/stack.md`): P-256 keys, RFC 6979 signing, every verification.
- `rfc8785` (runtime, `docs/stack.md`): JCS for JWS payloads.

## E) Backend Needed?
No. A command-line tool over files.

## F) Operations
- **New dependencies → health check:** none (no service).
- **New state → `state`:** none; `generate` writes only reproducible files into the working tree, `check` only into a temporary directory.
- **New secrets (names only):** none. Test keys are derived from names and never committed.
- **Feature flag:** none.

## Decision Log
- **`case.json` and `artifacts.json` are implicit outputs, not manifest entries** | **Alternative:** list them in the manifest | **Trade-off:** less to write per case; both names are reserved (2026-12-01)
- **Key outputs are manifest entries with `key` and an `id`** | **Alternative:** a separate `keys` list | **Trade-off:** the issuer's `privateKey` ArtifactRef needs an index entry with an id anyway (2026-12-01)
- **"Unknown key name" means a name outside the key syntax** | **Alternative:** a registry of key names | **Trade-off:** every valid name defines a key (spec: keys are derived from names); no registry to maintain (2026-12-01)
- **Placeholders also in operation values** (`header-set`, `payload-set`, `tamper-payload`) | **Alternative:** literal values only | **Trade-off:** one notation everywhere; their errors point into the manifest (2026-12-01)
- **Per-case `.gitignore` for fixture copies** | **Alternative:** a naming convention for copies | **Trade-off:** one more committed generated file, but outputs keep the names the case needs (2026-12-01)
- **Generator errors printed like findings on stdout** | **Alternative:** stderr | **Trade-off:** the same line format in `generate` and `check`, so a case author sees the same message in both (2026-12-01)

## Implementation
- Built as planned: the modules `jsonio`, `keys`, `ecdsa`, `operations`, `jws`, `manifest`, `placeholders`, `generator`, `layout` (case discovery, moved out of `suite_check` so that `generate` and `check` share it), the subcommand `generate`, the extended `check`, `docs/generator.md`, `.gitignore` and `.gitattributes`.
- `cryptography` 50 provides RFC 6979 (`deterministic_signing=True`); it reproduces RFC 6979 A.2.5, so no own HMAC-DRBG was needed (the question `docs/stack.md` left open for PROJ-4).
- The PROJ-3 rule set is `check_format` on a tree as it is; `check_suite` regenerates into a temporary directory and runs `check_format`'s rules there. The PROJ-3 tests keep testing the rules directly on a generated copy of the example suite.
- 18 new rules (`manifest-missing` … `committed-private-jwk`), listed in `docs/case-format.md` section 11 and described in `docs/generator.md`.
- The four PROJ-3 example cases under `tests/examples/valid/` now have `src/` sources and shared fixtures (`fixtures/credentials`, `fixtures/policies`); their `case.json` changed digests because `report.jws` and the key file are now real generated files instead of placeholders. `docs/case-format.md` section 8 shows the new `case.json` files. The validator example's `profile.json` is a `raw` source.
- `tests/examples/generator/` has 26 verifier cases: one per operation (both `segments` counts) and one per nonce mode. Their expected results are placeholders that only illustrate the generator, not readings of the specification (PROJ-7 writes the real verifier cases).
- Golden digests are stored as `tests/examples/golden.sha256` (the `sha256sum` format) instead of JSON: in JSON, `"…/report.credential.json": "<hex>"` looks like a credential assignment to the secret scanner. `tests/update_golden.py` rewrites the file after a deliberate change.
- A source that is a symbolic link out of `src/` (or `fixtures/`) is not read; the error says so.
