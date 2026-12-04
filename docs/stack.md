# Stack

> Decided with `/init` on 2026-11-30. The Software Factory reads this file before every architecture, build and QA phase and follows it.

- **Language / runtime:** Python, minimum version 3.12 (`requires-python = ">=3.12"`); CI tests on 3.12 and on the newest stable CPython release on Linux, and on 3.12 on Windows (tests and suite check). The tooling runs on Linux, macOS and Windows; platform-specific code is limited to stopping adapter process trees (`killpg` on POSIX systems, `taskkill /T` on Windows) and opening result files. uv installs Python itself, so the factory job image needs no extra runtime (no `.factory/Dockerfile`).
- **Framework:** none. One Python package `off_conformance` in `src/` with the console command `off-conformance` and the subcommands:
  - `run`: execute an adapter against the cases and write reports;
  - `generate`: derive test keys, sign credentials, copy shared fixtures into case directories, write artifact indexes;
  - `check`: validate the suite itself (schemas, indexes, digests, regeneration is byte-identical);
  - `coverage`: normative-statement coverage report.
- **UI:** none. Non-interactive CLI (`argparse`).
- **Data storage:** none. The suite is files in the repository (`cases/`, `fixtures/`, `schema/`).
- **Login:** none.
- **Libraries (runtime):** exactly three, deliberately different from `off-core`'s Java libraries. Each is added to `pyproject.toml` by the feature that first uses it:
  - `cryptography` (OpenSSL): P-256 keys, ECDSA signing and verification;
  - `rfc8785`: JCS (RFC 8785);
  - `jsonschema`: JSON Schema 2020-12 for `case.json`, `artifacts.json` and the result formats, with remote `$ref` loading off.
- **ES256 / JWS:** no JOSE library. The generator must build deliberately broken JWS (DER signatures, `alg: none`, duplicate or extra header members, reformatted payloads), which JOSE libraries refuse. The runner validates `core-issuer` output with its own minimal strict JWS check (raw `R‖S` signature, strict base64url, exact protected header).
- **Deterministic signing:** ECDSA with RFC 6979 nonces, so that signed fixtures are reproducible byte for byte (#2). Use `cryptography`'s deterministic ECDSA if the installed version provides it (verify during the build of PROJ-4); otherwise implement RFC 6979 (HMAC-DRBG with SHA-256) in the generator and test it against the P-256/SHA-256 vectors of RFC 6979 A.2.5. Verifiers must also accept signatures whose nonces are not RFC 6979; those cases use deterministic non-RFC 6979 nonces (`label:`, `short-r`, `short-s`, PROJ-4), signed by a small explicit-nonce ECDSA routine of the generator, so their bytes are reproducible as well. Every signature is verified with `cryptography` before it is written.
- **Strict JSON:** the standard library `json`, always reading raw bytes, with duplicate-member detection (`object_pairs_hook`) and rejection of non-finite numbers (`parse_constant`). Numbers that matter for typed values are kept as their source text, never converted through `float`.
- **Reports:** JSON summary and text report with the standard library, JUnit XML with `xml.etree.ElementTree`.
- **Tests:** pytest, coverage with pytest-cov (`--cov-fail-under=90`, branch coverage measured).
- **Quality:**
  - `ruff format` and `ruff check` (rule sets `E`, `W`, `F`, `I`, `B`, `UP`, `SIM`, `RUF`, `S`);
  - `mypy --strict`;
  - `actionlint` for workflows (from PROJ-2);
  - `off-conformance check` over all cases as a gate (from PROJ-3).
- **Package manager / build:** uv (`uv.lock` committed, `uv sync --locked`), build backend `uv_build`. Nothing is published to a package index.
- **Dependency updates:** Dependabot (uv and GitHub Actions).
- **Hosting:** none. Released as Git tags with a GitHub Release (PROJ-13). The version is one PEP 440 string for the tag, `version` in `pyproject.toml` (`off-conformance --version`, `runner.version`), the archive's `VERSION` file (`suite.version`) and the archive names: `0.3.0.devN` while the specification is `0.3-draft`, then `0.3.0` and `0.3.0.postN`; no `v` prefix. `scripts/release.py set-version` sets it; `CHANGELOG.md` (Keep a Changelog) has a section per version.
- **License:** Apache-2.0 for code, schemas and tooling (`LICENSE`); CC-BY-SA-4.0 for `cases/`, `fixtures/` and everything generated from them (`LICENSE-DATA`).
- **Stack packs:** none (the factory has packs only for `nextjs`, `postgres` and `supabase`). The key conventions are below.

## Conventions

**Layout**
```
pyproject.toml, uv.lock, .python-version
src/off_conformance/        tooling: strict JSON, JCS, JWS, keys, generator, runner, reports, CLI
tests/                      pytest tests of the tooling (including a fake adapter for the runner)
schema/                     JSON Schemas: case.json, artifacts.json, adapter result formats
fixtures/                   shared sources: key names, definitions, profiles, policies, *.credential.json
vendor/off-specification/  the specification's worked examples (PROJ-11, Apache-2.0) and text (PROJ-12), vendored unchanged
scripts/                    sync_examples.py: the only command that downloads (the vendored examples and spec text);
                            release.py: set-version, guard, immutability, archive, notes (PROJ-13)
inventory/                  statements.json: the normative statements of the spec text (PROJ-12)
cases/<class>/<id>/         one directory per case: case.json and its inputs
docs/                       briefing, PRD, stack, operations, design system, case format, adapter protocol
```

**Committed versus generated**
- Committed: everything a human writes or reviews, and everything that pins bytes: `case.json`, readable inputs, `*.credential.json` sources, artifact indexes and digests.
- Generated by `off-conformance generate`, git-ignored: JWS files, private key files, copies of shared fixtures inside case directories. They are fixed by the committed digests; `off-conformance check` fails if regeneration changes any byte.
- Secret scanners flag every JWS and every JWK with a `d` member. Neither is committed, so the repository needs no scanner exceptions.
- The single exception: the published TEST-ONLY keys of the vendored `off-specification` examples (`vendor/off-specification/examples/*/src/keys/TEST-ONLY-*.private.jwk.json`, PROJ-11) are committed unchanged, because the examples' signed reports can only be reproduced with them. `off-conformance check` allows a private JWK only there; anywhere else it is a finding, and no JWS is committed anywhere. gitleaks with its default rules flags none of these files, so there is still no scanner exception.

**Test keys**
- A test key is identified by a name, e.g. `issuer-a`. Its private scalar is derived from the name: `int(SHA-256("off-conformance test key: " + name)) mod n` (retry with a counter suffix in the unlikely case of 0). Generated private key files are named `keys/TEST-ONLY-<name>.private.jwk.json` and are git-ignored (PROJ-4).
- The keys of the vendored examples are not derived from names: they are the specification's published TEST-ONLY keys, read from the vendored folder (PROJ-11). Their copies inside case directories are git-ignored like every generated key.

**Code rules**
- Package `off_conformance`, modules in snake_case, full type hints, frozen dataclasses for data, no global mutable state.
- No network access anywhere in the tooling. The runner starts the adapter as a subprocess with a timeout per case and never passes it anything but the case directory and the output path.
- No clock in generated content: every timestamp in a fixture is written in the source files.
- Names follow the specification exactly (`evaluatedAt`, `reasonCode`, `FitnessDecision`). Reason and error codes are the specification's codes.
- Every case cites its spec section in `specRefs`; every tooling test that implements a spec rule names the section in its test id or docstring.
- Spec ambiguities: open an issue against `open-fitness-framework/off-specification`, mark the case `disputed` and link the issue. Do not decide silently.

**Commits:** `type(PROJ-X): description` in English.

## Commands

They are in `.factory/setup.json` (install, checks). CI (`.github/workflows/ci.yml`, from PROJ-2) runs every check from `.factory/setup.json` on Python 3.12 and the newest stable release. The release workflow (`.github/workflows/release.yml`, PROJ-13) runs them again for a tag, plus the immutability check and the double build, before publishing (`docs/operations.md`, section 10).
