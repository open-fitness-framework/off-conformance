# QA Report: PROJ-12 Normative-Statement Inventory and Coverage Report (#53)

**Spec:** [spec.md](spec.md) · **Design:** [design.md](design.md)
**Tested on:** 2026-12-04 · **Commit:** `54e331a`, retested after the acceptance rework (complete case mapping)

## Result
**Production-ready:** Yes
- Acceptance criteria: 16 of 16 passed
- Bugs: Critical 0 · High 0 · Medium 0 · Low 0

Coverage result: 157 statements (129 keyword statements, 28 §15.1 rows); 87 covered, 3 covered-disputed, 45 justified, 22 gaps. Gate value **94.5 %** (121 of 128 core MUST statements); 7 core MUST gaps and 15 extension or MAY gaps remain for the follow-up feature.

## Acceptance Criteria
- ✅ AC-1: `vendor/off-specification/open-fitness-framework-spec.md` is byte-identical to `spec/0.3/open-fitness-framework-spec.md` at `8c3a7b8` (compared with `cmp` against the blob of a fresh clone); `examples/` has no diff against the PROJ-11 state; `SOURCE.md` names commit `8c3a7b8ca497…` and both paths; `SHA256SUMS` has 121 lines including the spec text; `tests/test_vendored_examples.py` pins the commit and the file's SHA-256.
- ✅ AC-2: `scripts/sync_examples.py 8c3a7b8` was run against the real repository and produced exactly the committed folder; tests on a local Git repository show that it replaces examples and spec text byte for byte (CRLF kept), rewrites `SOURCE.md` and `SHA256SUMS`, and changes nothing when the commit has no spec text or a folder in its place.
- ✅ AC-3: all 147 keyword occurrences of §1–§15 lie in exactly one statement; every `text` is found in its section's own text; `check` reports a keyword outside every statement or in two (`statement-keyword`) and a text that is not found (`statement-text`).
- ✅ AC-4: 28 §15.1 rows, 28 statements `15.1-1` to `15.1-28` with both cells, level `MUST`, 25 `core`, 2 `E3`, 1 `E4`; a missing or doubled row is `statement-row`, a wrong class `statement-class`.
- ✅ AC-5: ids are `<section>-<n>`, numbered from 1 in document order, unique (157); levels match the strongest keyword; the statements of §4.5.1, §5.3.1, §5.4.1, §8.3, §9.1 carry E1–E5 (`statement-id`, `statement-level`, `statement-class` examples).
- ✅ AC-6: 45 justifications, each one of the five categories with one sentence; none on a statement named by an active or disputed case (`statement-justification` for a bad category, two sentences, a missing full stop, a missing member, and a named statement).
- ✅ AC-7: `check` reports an unknown id (`statement-unknown`), a duplicate, an empty array or a malformed id (`statements`), and a statement whose section or a parent section is not in `specRefs` (`statement-spec-ref`); parent sections (`4`, `4.5` for `4.5.1-1`) are accepted.
- ✅ AC-8: 265 of 346 cases name statements, mapped by the conventions in `docs/coverage.md` section 3 so that equivalent cases name the same statements; where a statement's section was not cited, it was added to `specRefs`; every case with a §15.1 `row` names that row's statement; the list per statement is in the pull request.
- ✅ AC-9: `schema/case.schema.json` and `docs/case-format.md` describe `statements` (optional, after `specRefs`); a case without it validates.
- ✅ AC-10: the four statuses are derived as specified; disputed-only statements are `covered-disputed` with their issues; withdrawn cases are ignored (the withdrawn `evaluator-report-digest-mismatch-001` names `4.3-2`, which is covered by the active `evaluator-profile-digest-mismatch-001` alone).
- ✅ AC-11: the report gives the commit, counts per class, level and status, the gate value, the gaps first and the cases without statements with their `specRefs`.
- ✅ AC-12: `--report-dir` writes `coverage.json`, valid against `schema/coverage.schema.json` (synthetic suite and repository), and `coverage.txt`, byte-identical to stdout.
- ✅ AC-13: `--fail-under 94.5` exits 0, `--fail-under 94.6` exits 1 with a message on stderr, `--fail-under abc`, `101`, `-1`, `1e2` exit 2.
- ✅ AC-14: `.factory/setup.json` has the check `coverage` = `off-conformance coverage --fail-under 94.5` (the reached value, asserted by a test); CI runs every check of `setup.json` through `.github/scripts/run-checks`, which now names the failing gate.
- ✅ AC-15: `generate`, `check` (346 cases, no findings) and `coverage` exit 0; the fake-adapter tests of PROJ-6 to PROJ-11 still pass every case.
- ✅ AC-16: the pull request body has the summary, the gap table and the justified statements by category; every check of `.factory/setup.json` is green (`factory-verify`).

## Edge Cases
- ✅ EC-1: a changed sentence in the spec text reports the lost statement (`statement-text`) and the keyword outside every statement (`statement-keyword`); a case naming a removed id is `statement-unknown`.
- ✅ EC-2: a justification on a statement named by an active case is a finding; with a withdrawn case only it is not.
- ✅ EC-3: a statement named only by a withdrawn case is `gap` (or `justified` with a justification).
- ✅ EC-4: the bold keywords of the §2 definition sentence are one statement (`2-1`, `editorial`).
- ✅ EC-5: the same sentence twice in a section gives two statements; a third statement with that text is `statement-text` ("occurs fewer times").
- ✅ EC-6: a case naming an extension statement makes it `covered`; it is not gated.
- ✅ EC-7: `coverage` without `--fail-under` exits 0 with 22 gaps listed.

## Bugs
- None.

## Observations (not bugs)
- Rework after acceptance round 1: the first mapping left statements out when their section was not cited, and mapped equivalent issuer, verifier and evaluator cases differently. The suite is now mapped by the conventions in `docs/coverage.md` section 3, and missing sections were added to `specRefs`. `2-4`, `2.1-1` and `3-1` are now covered; `11-4` is named by every evaluator case; the remaining core gaps (`2.2-2`, `3-2`, `4.1-3`, `4.3-1`, `5.1-4`, `11-1`, `11-8`) are tested by no case.
- Cases without statements (81) accept a complete valid object or reject a structural rule stated without a keyword (missing members, empty arrays, duplicate local ids).

## Security
- No findings. `coverage` and `check` read only local files; the only download remains `scripts/sync_examples.py`, run by a person. No key material, token or JWS is committed; the vendored spec text is Markdown.

## Automated Tests
- `tests/test_statement_inventory.py` (62 tests): repository inventory, one invalid example per new rule, EC-1/2/4/5, parser details.
- `tests/test_coverage_command.py` (27 tests): statuses, gate arithmetic, text and JSON reports, report dir, `--fail-under`, exit codes, setup.json gate.
- `tests/test_vendored_examples.py`: spec text digest, source note, sync of the spec text and its failures.
- Full suite: 2395+ tests green, coverage 98.9 % (gate 90 %).

## Screenshots
- None: command-line tool without UI.
