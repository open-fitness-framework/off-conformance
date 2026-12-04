# Project Map

This project runs through the **Software Factory**. off-conformance is the language-neutral conformance suite of OFF: test cases as files, a fixture generator and a runner (Python, no UI, no service).

## Workflow
1. `/init`: once at the start (done). Briefing → vision (`docs/PRD.md`), stack (`docs/stack.md`), format and output guide (`docs/design-system.md`), operations (`docs/operations.md`), feature map (`features/INDEX.md`), skeleton.
2. `/write-spec PROJ-X`: write the spec for a feature in an interview → `features/PROJ-X-name/spec.md`. The spec is the contract.
3. `/to-factory PROJ-X`: hand over to the factory. The factory builds, tests and opens a pull request.
4. Review and merge the pull request.

## Where things are
- `docs/briefing.md`: starting point and scope
- `docs/PRD.md`: vision and goals
- `docs/stack.md`: technical decisions and conventions (binding for the factory)
- `docs/design-system.md`: format and output guide (case ids, expectations, adapter protocol, runner CLI)
- `docs/operations.md`: not deployed as a service; CI, release, deviations
- `features/`: feature map and per feature `spec.md` (you), `design.md` + `qa-report.md` (factory)
- `vendor/off-specification/`: the worked examples (PROJ-11) and the text (PROJ-12) of the specification, vendored byte for byte at one pinned commit; updated only with `scripts/sync_examples.py`
- `inventory/statements.json`: the normative statements of the vendored spec text; cases name them in `statements`, `off-conformance coverage` reports coverage (PROJ-12, `docs/coverage.md`)
- `.factory/setup.json`: how to install and check
- Accepted proposals: issues #2 (artifact index, self-contained cases, reproducible signed fixtures) and #3 (adapter inputs and result formats)
- Specification: https://github.com/open-fitness-framework/off-specification (tracks `0.3-draft`)

## Rules
- Spec first, then implementation. No feature without `spec.md`.
- All checks in `.factory/setup.json` must be green (ruff format and lint, mypy strict, pytest with coverage).
- Expected results come from the specification, never from an implementation. Nothing from `off-core`.
- Never commit JWS or private key material: signed fixtures are generated deterministically (RFC 6979), test keys are derived from their names. The single exception: the published TEST-ONLY keys of the vendored `off-specification` examples (`vendor/off-specification/examples/*/src/keys/TEST-ONLY-*.private.jwk.json`, PROJ-11).
- No network access in the tooling. Spec ambiguities become issues on the specification repo; the case is marked `disputed`.
- Commits: `type(PROJ-X): description`, in English.
