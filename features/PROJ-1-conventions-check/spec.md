# PROJ-1: Conventions Check

**Status:** Planned
**Type:** Platform
**Created:** 2026-11-30

## Dependencies
- None

## Prerequisites (human)
- [x] `docs/operations.md`, `docs/stack.md` and `.factory/setup.json` from `/init` reviewed and pushed to the default branch

## User Stories
- As the project owner I want the factory to compare the briefing, PRD, stack, skeleton and operations docs against the operations conventions so that gaps are found before CI is built.
- As the project owner I want open operations decisions as a question in the issue so that none of them are assumed silently.

## Out of Scope
- Building CI or release workflows (PROJ-2, PROJ-13)
- Changing tooling code or cases
- Creating secrets or settings (the human does that in GitHub)
- Service parts of the convention (deploys, health, backup, observability): off-conformance is recorded as "not deployed as a service"

## Acceptance Criteria
- [ ] AC-1: Given the repo, stack or PRD contain state (files written at runtime that outlive a run, caches holding data, databases), when the check is complete, then each one is listed in `docs/operations.md` section 3, or the section states "none" with a reason. The decision "not deployed as a service" holds, or a contradiction is raised as a question.
- [ ] AC-2: Given the PRD, stack or code name external dependencies (network services, third-party APIs), when the check is complete, then each one is either absent from the tooling (no network code) or raised as a finding, because neither the tooling nor adapters may access the network.
- [ ] AC-3: Given the briefing, PRD or the accepted proposals #2 and #3 name operational requirements (independence from `off-core`, reproducible fixtures, immutable releases, licensing, supply chain, spec tracking), when the check is complete, then each one is mapped to a decision in `docs/operations.md` under "Additional requirements".
- [ ] AC-4: Given a requirement contradicts "not deployed as a service" or a deviation in `docs/operations.md` section 9, when the check finds it, then the factory asks for the decision with options in the issue instead of making it itself.
- [ ] AC-5: Given the check is complete, when `factory-verify` runs, then every check in `.factory/setup.json` is green.
- [ ] AC-6: Given the check is complete, then `docs/operations.md` has every section filled in, and no template placeholder or italic fill-in hint (`_…_`) is left.
- [ ] AC-7: Given the factory's PR, then it only changes `docs/operations.md`, `docs/stack.md`, `features/INDEX.md` and, only to align it with `docs/stack.md` (EC-4), `.factory/setup.json`; no tooling code or cases, and the PR body lists every change with a reason.
- [ ] AC-8: Given the check finds no gap, then `docs/operations.md` still gets a section "Check by the factory" with the date, the result and the list of checked items (state, dependencies, requirements, deviations, secrets).

## Edge Cases
- EC-1: A decision only the human can make (e.g. a license question, or a contradiction between the briefing and an accepted proposal) → question in the issue, no assumption.
- EC-2: The repo contains a secret value or committed key material (a JWK with a `d` member, a PEM private key, a JWS) → report it in the PR as a finding without repeating the value. Test keys must be derived from their names and generated files git-ignored (`docs/stack.md`).
- EC-3: The repo only contains the skeleton → check against briefing, PRD, #2, #3 and `docs/stack.md`, and note in "Check by the factory" that there was no tooling code yet.
- EC-4: `docs/stack.md` and `.factory/setup.json` contradict each other (e.g. a check named in the stack is missing from `setup.json`) → align `setup.json` with the documented decision, unless the stack says a later spec adds it; ask if it is genuinely unclear.

## Technical Requirements (optional)
- Basis is the guide `conventions/README.md` of the Software Factory (in the job at `/factory/conventions/README.md`), read together with the deviations in `docs/operations.md` section 9.
- There is intentionally no `.factory/delivery.json` and no `delivery.yml` (deviation, see `docs/operations.md`).

## Open Questions
- [ ] _none_

## Product Decisions
- A first check by the factory in addition to the confirmation in `/init`: it finds gaps nobody saw during the interview (2026-11-30).
- Adapted to a test suite: the checks against delivery configuration, health components and state entries are replaced by the checks above (2026-11-30).
- Revision after the factory's question in #9: AC-7 also allows `.factory/setup.json`, but only to align it with `docs/stack.md` as EC-4 requires; before, EC-4 and AC-7 contradicted each other (2026-12-01).
