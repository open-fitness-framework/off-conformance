# Design: PROJ-11 End-to-End Cases: Appendix A and the Guides

**Spec:** [spec.md](spec.md)

## A) Components
```
vendor/off-specification/                  the vendored worked examples (Apache-2.0), never edited by hand
+-- SOURCE.md                              source note: repository, commit, path, commit date, sync date,
|                                          license statement; written by the sync script
+-- LICENSE                                the Apache License 2.0 text
+-- SHA256SUMS                             committed list of the SHA-256 of every vendored file
+-- examples/                              byte-identical copy of off-specification spec/0.3/examples/
    +-- README.md, build.py, .gitattributes, .gitignore
    +-- appendix-a/, inspire-road-network/, tree-vitality-orthoimagery/, clinical-trial-submission/
        (including src/keys/TEST-ONLY-*.private.jwk.json, the published test keys)

scripts/sync_examples.py                   the only command that downloads: replaces examples/ with
                                           the folder at a given commit, rewrites SOURCE.md and SHA256SUMS

src/off_conformance/examples.py            reads the vendored folder: copies its files, re-signs an
                                           example's report with its published key (JCS header and
                                           payload, RFC 6979) and checks the digest against the
                                           example's artifacts.json
src/off_conformance/manifest.py            new source kind "examples:<path>" and member "select"
src/off_conformance/generator.py           builds example copies (git-ignored, like fixture copies)
src/off_conformance/suite_check.py         scans vendor/ for JWS and private JWKs; only the published
                                           TEST-ONLY keys of the examples are allowed

cases/core-evaluator/evaluator-e2e-*       8 cases (A1-A8)
cases/core-verifier/verifier-e2e-*         7 cases (B1-B7)
cases/core-issuer/issuer-e2e-*             7 cases (C1-C7)
cases/core-validator/validator-e2e-*       37 cases (D)
+-- src/manifest.json, src/case.json       committed sources
+-- case.json, artifacts.json, .gitignore  generated, committed
+-- copies of the example files, signed reports, keys   generated, git-ignored

tests/test_vendored_examples.py            AC-1 to AC-4: digests, sync script, signing, check guard
tests/test_e2e_cases.py                    AC-5 to AC-13: ids, derived expectations, inputs, fake adapter
docs/generator.md, docs/case-format.md     the new source kind, select and the two new rules
docs/stack.md, CLAUDE.md, docs/operations.md   the single exception for the published keys; sync runbook
```

## B) Data Model
**Vendored folder.** `vendor/off-specification/examples/` mirrors `spec/0.3/examples/` at commit `6caf96d` completely (120 files, including the examples' README and `build.py`, which the README refers to), so "byte-identical" can be checked file by file. `SHA256SUMS` lists every file of `examples/` with its digest; a test compares the folder with it (no file missing, no file extra, no byte changed) and every file named in an example's `artifacts.json` with the digest pinned there.

**Example source.** A case manifest entry may use `"source": "examples:<example>/<path>"`:
- a file of the vendored folder is copied byte for byte (no placeholder processing, no reformatting), so the case uses exactly the published bytes and digests;
- a signed report of an example (`<example>/report.jwt`, `<example>/reports/*.jwt`, which is not vendored) is generated: the generator reads the example's own `src/manifest.json` for the credential, key and `kid`, signs the credential exactly as the example's build does (JCS header `{"alg","cty","kid","typ"}`, JCS payload, RFC 6979 with the published key) and compares the SHA-256 with the example's `artifacts.json`; a difference stops `generate` with a finding that names the example and the report (EC-2);
- `"select": "<JSON Pointer>"` writes one member of a vendored JSON file in the output format; the issuer cases take the report body as `/credentialSubject/offReport` of the example credential;
- the published key file may be copied to `keys/TEST-ONLY-<name>.private.jwk.json`, only in `core-issuer` cases.

All example copies are git-ignored (listed in the case's `.gitignore`, signed reports and keys by the root `.gitignore`), so a case directory commits only `src/`, `case.json`, `artifacts.json` and `.gitignore`.

**Cases.** Ids `<class>-e2e-<example>-<object>-001` with examples `appendix-a`, `inspire`, `tree-vitality`, `clinical`:

| Class | Inputs | Index |
|---|---|---|
| evaluator (A1-A8) | the request; authorized policy = the example's trust policy; supported definitions = every definition of the profile that the example publishes | the example's complete artifact set in the order of its `artifacts.json`, so the case's index equals the example's index byte for byte |
| verifier (B1-B7) | the report (JWS) and the example's trust policy | the same complete artifact set |
| issuer (C1-C7) | report body (selected from the credential), `id`, `issuer`, `validFrom`, `validUntil`, `kid` from the credential and the example's manifest, the published key | body, key and expected credential (the example's `*.credential.json`) |
| validator (D) | the object and its `type` | only the object |

Artifact ids are the example's ids (`artifacts.json`, its manifest for decisions); credentials use their own `id`; the key uses the URI of the published file (`.../blob/6caf96d/.../TEST-ONLY-<name>.private.jwk.json`).

**Expectations.** A1-A6 are taken from the documented decisions: `evaluationStatus`, `result`, empty `errors`, per requirement `outcome`, `reasons` as `mustInclude`, the exact `acceptedTrace`, each documented `excludedTrace` entry (with `assertion` only where the example names one). A1 has `requiresDomainSupport` with the attribute-completeness definition. A7 and A8 expect `error`, `result` null and `UNSUPPORTED_EXTENSION`. B: `accepted: true`. C: the expected header `{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":<kid>}` and the example credential as payload. D: `valid: true`.

## C) Technical Decisions
- **Vendored copy instead of submodule or download:** the suite must build offline and reproducibly; a person updates the copy deliberately with one script, and the digest list makes every hand edit visible.
- **The complete example folder is mirrored:** the simplest rule to check ("the folder at that commit, unchanged"); `build.py` is excluded from ruff, never run by the tooling.
- **Signed reports are regenerated, never committed:** as in the specification; the generator reproduces the example's own signing (JCS header, RFC 6979), so the JWS bytes equal the pinned digests. A difference is a hard error, never a silent new digest.
- **One new source kind instead of copying examples into `fixtures/`:** the bytes stay exactly the published ones, the license of the vendored files stays Apache-2.0, and nothing is duplicated.
- **The case index equals the example index:** the evaluator and verifier cases need every pinned artifact, and an identical index makes "the exact bytes and digests" checkable at a glance.
- **Only the published TEST-ONLY keys are allowed in `vendor/`:** `check` now scans `vendor/` too, so a JWS or another private JWK there is still a finding (decided in the issue, option A).

## D) Dependencies
- No new packages. The sync script uses `git` (already needed for development).

## E) Backend Needed?
No. The suite is files; the tooling is a CLI.

## F) Operations
- **New dependencies → health check:** none (no service).
- **New state → `state`:** none.
- **New secrets (names only):** none. The published TEST-ONLY keys are not secrets; gitleaks with default rules reports none of them.
- **Feature flag:** none.
- `docs/operations.md` gets the runbook for updating the vendored examples.

## Decision Log
- **Decision:** vendored folder `vendor/off-specification/` with `examples/` as the mirror | **Alternative:** examples directly under `fixtures/` | **Trade-off:** one more top-level folder, but a clear license border (Apache-2.0 versus CC-BY-SA-4.0) and a sync that can replace one folder wholesale (2026-12-04)
- **Decision:** mirror the complete `spec/0.3/examples/` folder including `build.py` | **Alternative:** only the four example directories | **Trade-off:** one Python file the suite never runs, excluded from linting; the README's reference to it stays valid (2026-12-04)
- **Decision:** the issuer's report body is selected from the vendored credential (`select`) | **Alternative:** a hand-written copy of the body in `src/` | **Trade-off:** one small manifest feature, but no hand-copied bytes that could drift from the example (2026-12-04)
- **Decision:** A7 and A8 list the one published clinical definition as supported | **Alternative:** no supported definitions | **Trade-off:** the case states what the files allow; the UNSUPPORTED_EXTENSION error comes from the declared extensions either way (2026-12-04)

## Implementation
- Built as planned: `vendor/off-specification/` (mirror of `spec/0.3/examples/` at `6caf96d88144d33ad4200ed0685f06462a8c3778`, 120 files, `SOURCE.md`, `SHA256SUMS`, `LICENSE`), `scripts/sync_examples.py`, the `examples:` source with `select` in the generator, the rules `example-unknown` and `example-report`, the vendor scan in `check`, and the 59 cases.
- The examples publish **10** TEST-ONLY key files, not 12 as the issue comment said: there are 12 signed reports, and two clinical reports are signed with the same `conformiq` key. All 10 are committed unchanged.
- The case's `.gitignore` of an e2e case has its own header line that names the vendored examples; the header of the existing cases is unchanged, so no other case changes.
- The fake-adapter runs of the earlier features now use an adapter that declares the Appendix A completeness definition, because A1 requires domain support; without it A1 is skipped (EC-3), which is tested separately.
- The tests of earlier features that list a class's cases exactly leave out the `-e2e-` cases, and their run totals add the PROJ-11 counts.
- No example contradicts the current text in what the cases check (time order of the report bodies, codes of the documented decisions), so no case is `disputed` (EC-1).
