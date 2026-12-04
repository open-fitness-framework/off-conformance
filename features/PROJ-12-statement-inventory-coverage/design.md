# Design: PROJ-12 Normative-Statement Inventory and Coverage Report

**Spec:** [spec.md](spec.md)

## A) Components
```
vendor/off-specification/                     vendored at one commit for the whole folder: 8c3a7b8
+-- open-fitness-framework-spec.md            NEW: byte-identical copy of spec/0.3/ of off-specification
+-- examples/                                 unchanged (byte-identical to 6caf96d and to 8c3a7b8)
+-- SOURCE.md, SHA256SUMS                     name the new commit and list the new file

scripts/sync_examples.py                      copies the spec text together with the examples

inventory/statements.json                     NEW: the committed inventory of normative statements
schema/statements.schema.json                 NEW: schema of the inventory
schema/coverage.schema.json                   NEW: schema of coverage.json
schema/case.schema.json                       new optional member "statements"

src/off_conformance/spec_text.py              NEW: reads the vendored spec text: sections §1-§15, their own
                                              text, keyword occurrences, the §15.1 table rows
src/off_conformance/inventory.py              NEW: loads the inventory and applies its rules (AC-3 to AC-6),
                                              and the rules for "statements" of a case (AC-7)
src/off_conformance/coverage.py               NEW: statuses, counts, gate value, text and JSON report
src/off_conformance/suite_check.py            check runs the inventory and case-statement rules
src/off_conformance/cli.py                    new subcommand "coverage"

cases/*/*/src/case.json, case.json            every case whose expectation follows from a statement names it

docs/case-format.md                           member "statements" and the new rules
docs/coverage.md                              NEW: inventory format, justification categories, the report
.factory/setup.json                           new check "coverage" with --fail-under <reached value>
```

## B) Data Model
**Spec text.** The vendored `open-fitness-framework-spec.md` is split at its headings (outside code blocks). A
section's *own text* runs from its heading line to the next heading of any level, so `4.5` and `4.5.1` do
not overlap. Only the numbered sections 1 to 15 count; Abstract, Contents, Appendix A, TODOs and References are
skipped. A keyword occurrence is an uppercase `MUST NOT`, `MUST`, `REQUIRED`, `SHOULD NOT`, `SHOULD` or `MAY` as
a whole word (`MUST NOT` counts once).

**Inventory** (`inventory/statements.json`): `specCommit` (the pinned commit) and `statements`, an array of:
- `id` `<section>-<n>`, `section`, `level` (`MUST`, `SHOULD`, `MAY`), `class` (`core`, `E1`-`E5`),
- `text`: the exact substring of the section's own text; for a §15.1 row the row from the first character of
  "Case and scope" to the last character of "Expected outcome" (both cells with the table separator between
  them, so it stays an exact substring),
- optional `justification` with `category` (one of five) and `reason` (one sentence).

A statement's position is the occurrence of its text in its section; when the same text occurs more than once
(EC-5), the statements with that text are matched to the occurrences in the order of their numbers.

**Case link.** `case.json` (and its source `src/case.json`) gets an optional `statements` array of inventory ids,
placed after `specRefs`. The generator carries it unchanged, so `check`'s regeneration covers it.

**Coverage report.** Per statement its status (`covered`, `covered-disputed`, `justified`, `gap`), the case ids
(active ones; for `covered-disputed` the disputed ones with their issues) or the justification. Counts per class,
level and status, the gate value (core `MUST` statements that are not `gap`, in percent, one decimal, rounded
down) and the cases without `statements` with their `specRefs`. Written as text to stdout and, with
`--report-dir`, as `coverage.json` and `coverage.txt`.

## C) Technical Decisions
- **The inventory is one committed JSON file with its own schema**, next to the cases rather than inside them:
  reviewers read the statements in document order in one place, and `check` validates it like every other
  suite file.
- **`check` verifies the inventory against the vendored text**: every text is found verbatim, every keyword
  occurrence lies in exactly one statement, ids, levels, extension classes and the 28 §15.1 rows are right, and
  justifications are not combined with cases. A sync that changes the text therefore turns into precise
  findings (EC-1). Findings about the inventory are reported under the name `inventory`.
- **Levels are checked mechanically** (strongest keyword in the text); the `class` of a statement in an
  extension section is checked mechanically; the class of a statement elsewhere that only concerns an extension
  is a reviewed decision recorded in the inventory.
- **`coverage` reads the cases as they are on disk** (no regeneration; that is `check`'s job) and ignores
  withdrawn cases. An unreadable or invalid inventory is an invalid suite (exit 2).
- **Gate value with integer arithmetic** (`floor(1000 · covered / total) / 10`), so the value never depends on
  floating-point rounding.
- **The mapping comes from the specification text**: a case names the statements whose rule decides its
  expected result, read from its title, description and `specRefs`; no implementation is consulted.
- **The sync script** copies `spec/0.3/open-fitness-framework-spec.md` exactly as Git stores it and lists it in
  `SHA256SUMS` as `open-fitness-framework-spec.md`.

## D) Dependencies
- No new packages (standard library and the existing `jsonschema`).

## E) Backend Needed?
No. A command-line tool over files in the repository.

## F) Operations
- **New dependencies → health check:** none (not a service)
- **New state → `state`:** none
- **New secrets (names only):** none
- **Feature flag:** none
- **CI:** the new check `coverage` in `.factory/setup.json` runs in CI through `.github/scripts/run-checks`.

## Decision Log
- **Decision:** a §15.1 row's `text` is the contiguous row substring from the first to the second cell content
  | **Alternative:** two separate cell members | **Trade-off:** the padding and the separator are part of the
  text, but the rule "text is a substring of its section" holds for every statement without exception
  (2026-12-04).
- **Decision:** inventory at `inventory/statements.json` | **Alternative:** inside `schema/` or `cases/` |
  **Trade-off:** one more top-level folder, but `schema/` holds only schemas and `cases/` only case
  directories (2026-12-04).
- **Decision:** own text of a section excludes its subsections | **Alternative:** a section includes its
  subsections | **Trade-off:** a statement always belongs to the innermost section, so ids and keyword
  ownership are unambiguous (2026-12-04).
