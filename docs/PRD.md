# Product Requirements Document

> Created with `/init` on 2026-11-30 from [`docs/briefing.md`](briefing.md). Specification: [Open Fitness Framework (OFF) 0.3 draft](https://github.com/open-fitness-framework/off-specification/blob/main/spec/0.3/open-fitness-framework-spec.md). Accepted proposals that refine the briefing: [#2](https://github.com/open-fitness-framework/off-conformance/issues/2) (artifact index, self-contained cases, reproducible signed fixtures) and [#3](https://github.com/open-fitness-framework/off-conformance/issues/3) (adapter inputs and result formats).

## Vision

OFF is only worth something if independent implementations reach the same fitness decision from the same inputs. off-conformance makes that checkable. It is a language-neutral suite of test cases, written by hand from the specification, together with the tooling to produce their signed artifacts and to run any implementation against them through a small command-line adapter.

The suite is independent of the reference implementation `off-core`: its expected results never come from an implementation, and its tooling uses a different language and different cryptographic libraries. A failing or disputed case is the input for a bug fix, a case correction or an issue against the specification. Nothing is changed quietly.

## Target group

- **`off-core` and the reference components** (OFE, OVA), which run the suite in CI through their adapter.
- **Third-party implementers** in any language, who want to claim OFF conformance. They need the suite to be runnable using only this repository's documentation.
- **Specification editors**, who use failing or disputed cases to find ambiguities in the specification.

There are no end users and no UI.

## Core functions (roadmap)

The first version covers the **OFF core** of specification 0.3-draft in four conformance classes: `core-evaluator`, `core-verifier`, `core-validator` and `core-issuer`. It consists of:

- a case format (`case.json` with a JSON Schema, `artifacts.json` index, self-contained case directories);
- a fixture generator that derives test keys from their names and signs credentials deterministically (RFC 6979), including adversarial variants;
- a versioned adapter protocol and a runner that writes JSON, JUnit and text reports;
- the core cases: Section 15.1, signature and JWS adversarial cases, strict JSON and typed values, time boundaries, matching and admission, report inventory, evaluation errors, and end-to-end cases from Appendix A and the guides;
- an inventory of the specification's normative statements with a coverage report;
- releases as Git tags with a GitHub Release that contains the fully generated cases.

The feature list is in [`features/INDEX.md`](../features/INDEX.md).

## Success criteria

- Every Section 15.1 core case and every adversarial case listed in briefing Section 4.2 has at least one active case.
- The normative-statement coverage report shows every core MUST covered or justified as untestable.
- `off-core` runs the suite in CI through its adapter. Disagreements are resolved as bugs in `off-core`, case corrections, or specification issues.
- A second, independent implementation can run the suite using only this repository's documentation.
- Regenerating all fixtures from a clean checkout produces byte-identical artifacts and digests.

## Constraints

- **Language and tooling:** Python ≥ 3.12 with uv; ES256 via `cryptography`, JCS via `rfc8785`, no JOSE library. Details in [`docs/stack.md`](stack.md).
- **Independence:** no code, data or expected results from `off-core`. Expected results are written by hand from the specification and cite the section and, where one exists, the Section 15.1 row.
- **Signed fixtures:** not committed. The repository holds readable `*.credential.json` sources; the generator signs them with deterministic ECDSA (RFC 6979), so the bytes are fixed and reproducible (#2).
- **Test keys:** derived from their names, labelled test-only, never committed as key material. No real key ever enters the repository.
- **Cases are self-contained:** an adapter reads only the case directory and resolves artifacts through its `artifacts.json`, without network access.
- **Expectations:** codes listed under `mustInclude` must appear, codes under `mustNotInclude` must not; other codes reported by an implementation are allowed and shown for information (#3).
- **Versioning:** the suite tracks `0.3-draft`. One PEP 440 version string is the release tag, the tooling version and the archive's `VERSION` file: `0.3.0.dev1`, `0.3.0.dev2`, … while the specification is `0.3-draft`, then `0.3.0` and `0.3.0.post1`, `0.3.0.post2`, … for corrections (PROJ-13). Reports keep showing the exact `specVersion`. Released cases are immutable; corrections get new case ids, and the old case is marked `withdrawn`; the release workflow checks this against the previous release.
- **Licenses:** Apache-2.0 for code, schemas and tooling; CC-BY-SA-4.0 for cases and fixtures (`cases/`, `fixtures/` and everything generated from them).
- **Distribution:** Git tags and GitHub Releases only, no PyPI package.
- **Data protection:** no personal data. All fixtures are synthetic.
- **Hosting:** none. off-conformance is a test suite run from a checkout or a release archive, not a service. See [`docs/operations.md`](operations.md).
- **UI language(s):** none. off-conformance has no UI. CLI output, reports and documentation are in English, no translation.

## Non-goals

- Extensions E1 to E5. They follow as conformance classes in later versions, in the priority E4, E2, E1, E3, E5.
- Catalogue (OFC) or service APIs; the specification defines no such API.
- Network behaviour, discovery and agent behaviour.
- Performance and load testing.
- Domain definitions beyond the illustrative ones used in fixtures.
- Certification or a public results registry.
- A PyPI package (possible later as its own feature).
- Running the suite in `off-core`'s CI; that is work in the `off-core` repository.
