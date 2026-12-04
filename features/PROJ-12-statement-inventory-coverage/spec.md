# PROJ-12: Normative-Statement Inventory and Coverage Report

**Status:** Planned
**Created:** 2026-12-04

## Dependencies
- PROJ-3 (case format, `check`), PROJ-5 (CLI conventions and exit codes), PROJ-11 (vendored `off-specification` folder, sync script, source note, `SHA256SUMS`).
- PROJ-6 to PROJ-11 and PROJ-14: the 346 existing cases, which this feature links to statements.
- Specification: the full text `spec/0.3/open-fitness-framework-spec.md` of `off-specification`, §2 (BCP 14 keywords) and §15.1 (required evaluator behavior).

## User Stories
- As a **specification editor** I want every normative statement of the specification listed with the cases that test it, so that I can see which rules the suite checks and which it does not.
- As an **implementer** I want each case to name the sentences it tests, so that a failing case points me to the exact rule.
- As a **maintainer of the suite** I want a coverage report and a gate in CI, so that coverage of the core MUSTs cannot silently drop and gaps are visible.
- As a **reviewer** I want every statement without a case to carry a short, categorised justification, so that "untestable" is a reviewed decision, not an omission.

## Out of Scope
- New cases. Gaps found by the mapping are listed in the factory's pull request and closed in a follow-up feature, which then raises the gate to 100.
- A gate on SHOULD, SHOULD NOT and MAY statements, or on extension statements (E1–E5): they are inventoried and reported, not gated.
- Normative prose without an uppercase BCP 14 keyword (grammars, tables, descriptive sentences), except the §15.1 table rows. Cases testing only such text are reported, not mapped.
- Changes to the specification. A statement found ambiguous or contradictory is raised on `off-specification`, as for every case.
- Changes to the adapter protocol or the runner.
- The release (PROJ-13).

## Vendored Specification Text
- The vendored folder of PROJ-11 also holds `open-fitness-framework-spec.md`, byte-identical to `off-specification` `spec/0.3/` at one pinned commit for the whole folder: `8c3a7b8` (latest `main`; the examples are byte-identical to `6caf96d`). The source note, `SHA256SUMS` and the PROJ-11 digest test name the new commit and the new file.
- The PROJ-11 sync script copies the spec text together with the examples. No other command downloads anything.

## Inventory

**Statements.** A committed inventory lists every normative statement of §1–§15 of the vendored spec text (Appendix A, TODOs and References are not normative):
- **Keyword statements:** every sentence, list item or table cell containing an uppercase BCP 14 keyword (MUST, MUST NOT, REQUIRED, SHOULD, SHOULD NOT, MAY), including the §2 sentence that defines them. A sentence with several keywords is one statement. Every keyword occurrence belongs to exactly one statement.
- **§15.1 rows:** every row of the §15.1 table ("Core cases are mandatory for core evaluators") is one statement, its text being the row's "Case and scope" and "Expected outcome".

**Members of a statement:**
- `id`: `<section>-<n>`, numbered from 1 in document order within the section (e.g. `8.1-3`, `15.1-14`). An id is never reused for different text; after a sync, unchanged statements keep their ids and new ones get the next free number in their section.
- `section`: the section number as in `specRefs`.
- `level`: `MUST` (MUST, MUST NOT, REQUIRED and the core §15.1 rows), `SHOULD` (SHOULD, SHOULD NOT) or `MAY`; with several keywords, the strongest.
- `class`: `core` or one of `E1`–`E5`. Statements in §4.5.1 (E1), §5.3.1 (E2), §5.4.1 (E3), §8.3 (E4), §9.1 (E5) and the §15.1 rows marked E3/E4 are extension statements; a statement elsewhere that only concerns an extension is classified with it.
- `text`: the exact text, a substring of the vendored spec text (for a §15.1 row: both cells).
- `justification` (optional): a closed `category` and a one-sentence `reason`, for a statement that no case can test.

**Justification categories:**
| Category | Meaning |
|---|---|
| `issuer-process` | How an issuer performs an assessment; the signed output cannot show it. |
| `definition-semantics` | Domain semantics of a particular assertion definition, beyond the generic checks. |
| `out-of-band` | Discovery, lifecycle, privacy and operational controls (§12, §13). |
| `not-observable` | Implementation behaviour the adapter protocol cannot observe. |
| `editorial` | Statements about the document itself or about conformance claims (§2). |

## Linking Cases to Statements
- `case.json` gets an optional member `statements`: a nonempty array of inventory ids the case tests, without duplicates. The case schema and `docs/case-format.md` describe it.
- Every existing case is mapped: it names every statement whose rule its expected result follows from. A case that tests only descriptive text names none.
- The section of each named statement (or a parent section) appears in the case's `specRefs`.

## Coverage
**Status of a statement**, derived from the cases:
- `covered`: at least one `active` case names it;
- `covered-disputed`: only `disputed` cases name it; reported with their `off-specification` issues;
- `justified`: no case names it and it has a justification;
- `gap`: none of these. `withdrawn` cases never count.

**Gate value:** the share of core `MUST` statements that are `covered`, `covered-disputed` or `justified`, as a percentage with one decimal, rounded down.

**`off-conformance coverage`** (same CLI rules as the other commands, docs/design-system.md):
- writes a text report to stdout and, with `--report-dir <dir>`, also `coverage.json` (schema in `schema/`) and the text report as `coverage.txt`;
- the report gives the pinned spec commit; counts per class, level and status; the gate value; every statement with id, section, level, class, status, its case ids (or its justification); the gaps listed first; and the cases without statements with their `specRefs` ("tests descriptive text only", information, not a finding);
- with `--fail-under <p>` (0–100) it exits `1` when the gate value is below `p`; without it, it exits `0` whenever the report was written.

## Acceptance Criteria

**Vendored spec text**
- [ ] AC-1: Given the vendored folder, then it holds `open-fitness-framework-spec.md` byte-identical to `off-specification` `spec/0.3/` at `8c3a7b8`, the examples unchanged, and the source note, `SHA256SUMS` and the PROJ-11 digest test name `8c3a7b8` and the new file.
- [ ] AC-2: Given the sync script, when a person runs it with a commit, then it replaces the examples and the spec text with that commit's files and updates the source note and `SHA256SUMS`.

**Inventory**
- [ ] AC-3: Given the inventory, then every occurrence of an uppercase BCP 14 keyword in §1–§15 of the vendored spec text lies in exactly one statement's `text`, and every statement's `text` is a substring of its section in the vendored spec text (checked by `check`).
- [ ] AC-4: Given the inventory, then every §15.1 table row has exactly one statement with both cells as `text`, level `MUST` and class `core` for "Core:" rows, `E3`/`E4` for the others.
- [ ] AC-5: Given any statement, then its `id` matches `<section>-<n>`, ids are unique, `level` matches the strongest keyword of its text, and statements of the extension sections have their extension `class`.
- [ ] AC-6: Given a statement with `justification`, then `category` is one of the five categories and `reason` is one nonempty sentence; given a statement named by a case, then it has no `justification` (`check` finding otherwise).

**Cases**
- [ ] AC-7: Given a `case.json` with `statements`, then `check` reports a finding for an unknown id, a duplicate, an empty array, or a statement whose section (or a parent section) is not in the case's `specRefs`.
- [ ] AC-8: Given the suite, then every case whose expected result follows from an inventory statement names it; the factory's pull request lists per statement its cases, for review.
- [ ] AC-9: Given the case schema and `docs/case-format.md`, then both describe `statements`, and a case without `statements` stays valid.

**Coverage**
- [ ] AC-10: Given `off-conformance coverage`, then the report states for every statement the status of the Coverage rules (`covered`, `covered-disputed` with issues, `justified`, `gap`), with withdrawn cases ignored.
- [ ] AC-11: Given the report, then it contains the pinned commit, the counts per class, level and status, the gate value, the gaps first, and the cases without statements with their `specRefs`.
- [ ] AC-12: Given `--report-dir`, then `coverage.json` validates against its schema and `coverage.txt` equals the stdout report.
- [ ] AC-13: Given `--fail-under p`, then the command exits `1` when the gate value is below `p` and `0` otherwise; an invalid `p` exits `2`.
- [ ] AC-14: Given `.factory/setup.json` and CI, then they run `off-conformance coverage --fail-under <reached gate value>`.

**Suite**
- [ ] AC-15: Given the repository, when `generate`, `check` and `coverage` run, then all three exit `0`, and the fake adapter of PROJ-5 still passes every case.
- [ ] AC-16: Given the factory's pull request, then its body contains the coverage summary (counts and gate value), the table of gaps (id, section, text) and the justified statements grouped by category, and every check in `.factory/setup.json` is green.

## Edge Cases
- EC-1: A sync changes, adds or removes statements → `check` reports each statement whose text is no longer found and each keyword occurrence outside any statement; cases naming a removed id are findings until updated.
- EC-2: A statement gets its first case while it still has a justification → `check` finding; the justification is removed.
- EC-3: A statement is named only by withdrawn cases → `gap` (or `justified` if justified).
- EC-4: A keyword appears in bold or in a list item (e.g. the §2 definition sentence) → it is a statement like any other (`editorial` justification where untestable).
- EC-5: The same sentence text occurs twice in a section → two statements; their order in the section decides the ids.
- EC-6: A case names an extension statement → allowed; the extension statement is `covered` but not gated.
- EC-7: `coverage` without `--fail-under` and with gaps → exits `0`; gaps are listed.

## Technical Requirements (optional)
- No network: the inventory is checked against the vendored spec text only.
- The mapping and justifications come from the specification text, never from an implementation.
- The vendored spec text is never edited by hand.

## Open Questions
- [ ] _none_

## Product Decisions
- Scope: every sentence with an uppercase BCP 14 keyword in §1–§15 is inventoried; only core MUST statements are gated (covered or justified); SHOULD/MAY and extension statements are reported, not gated (2026-12-04).
- The link is recorded in `case.json` (`statements`), next to the expectation, not in the inventory (2026-12-04).
- The spec text is vendored at one pinned commit for the whole vendored folder, so `check` can verify verbatim text and completeness offline (2026-12-04).
- A statement named only by disputed cases is `covered-disputed`, passes the gate and is listed with its issue; withdrawn cases never count (2026-12-04).
- PROJ-12 writes no new cases; the gate is set at the reached value and a follow-up feature closes the gaps and raises it to 100 (2026-12-04).
- Untestable statements carry one of five justification categories and a one-sentence reason; cases and a justification are mutually exclusive (2026-12-04).
- The §15.1 table rows are statements; core rows are gated like MUSTs (2026-12-04).
- `statements` is optional: cases testing only descriptive normative text are listed in the report, not forced onto a statement (2026-12-04).
