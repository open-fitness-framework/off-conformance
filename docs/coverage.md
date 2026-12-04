# Normative Statements and Coverage

> PROJ-12. The suite lists every normative statement of the OFF specification, the cases name the statements they test, and `off-conformance coverage` reports which statements are covered, justified or still a gap.

## 1. The vendored spec text

`vendor/off-specification/open-fitness-framework-spec.md` is a byte-identical copy of `spec/0.3/open-fitness-framework-spec.md` of `off-specification`, at the same commit as the vendored examples (`vendor/off-specification/SOURCE.md`, `SHA256SUMS`). It is never edited by hand; `scripts/sync_examples.py <commit>` replaces it together with the examples (see `docs/operations.md`). Nothing else downloads it: `check` and `coverage` read only the vendored copy.

**Sections.** The text is split at its Markdown headings outside fenced code blocks. A numbered heading (`## 8`, `### 8.1`, `#### 4.5.1`) opens a section; any other heading closes it. A section's *own text* runs from its heading line to the next heading of any level, so `4.5` does not contain `4.5.1`. Only sections 1 to 15 count: Appendix A, TODOs and References are not normative.

**Keywords.** A keyword occurrence is an uppercase `MUST`, `MUST NOT`, `REQUIRED`, `SHOULD`, `SHOULD NOT` or `MAY` as a whole word (BCP 14, OFF §2); `MUST NOT` and `SHOULD NOT` count once. Lowercase "must" is ordinary prose.

## 2. The inventory: `inventory/statements.json`

Schema: [`schema/statements.schema.json`](../schema/statements.schema.json).

```json
{
  "specCommit": "8c3a7b8ca497ec5735e658ee5a4fca634bc27d3b",
  "statements": [
    {
      "id": "8.1-6",
      "section": "8.1",
      "level": "MUST",
      "class": "core",
      "text": "It MUST reject `alg` `none`, HMAC algorithms, …"
    },
    {
      "id": "13-4",
      "section": "13",
      "level": "MUST",
      "class": "core",
      "text": "Network retrieval MUST use configured scheme, destination, redirect, size, and timeout controls.",
      "justification": {
        "category": "out-of-band",
        "reason": "Controls on network retrieval are operational, and the adapter protocol forbids network access."
      }
    }
  ]
}
```

**What is a statement.**
- **Keyword statement:** every sentence, list item or table cell of sections 1 to 15 that contains a keyword, including the §2 sentence that defines them. A sentence with several keywords is one statement. Every keyword occurrence lies in exactly one statement.
- **§15.1 row:** every row of the §15.1 table is one statement. Its `text` runs from the first character of "Case and scope" to the last character of "Expected outcome" in the table line, so it contains both cells (with the padding and the `|` between them) and stays an exact substring of the spec text.

**Members.**

| Member | Rule |
|---|---|
| `specCommit` | The full commit of the vendored spec text; equal to the commit in `SOURCE.md`. |
| `id` | `<section>-<n>`, numbered from 1 in document order within the section (`8.1-3`, `15.1-14`). An id is never reused for different text: after a sync, unchanged statements keep their ids and new ones get the next free number in their section. |
| `section` | The section number as in `specRefs`: the innermost section whose own text contains the statement. |
| `level` | `MUST` (MUST, MUST NOT, REQUIRED and every §15.1 row), `SHOULD` (SHOULD, SHOULD NOT) or `MAY`; with several keywords, the strongest. |
| `class` | `core`, or `E1`–`E5`: statements in §4.5.1 (E1), §5.3.1 (E2), §5.4.1 (E3), §8.3 (E4), §9.1 (E5), and the §15.1 rows marked `E3:`/`E4:`. A statement elsewhere that only concerns one extension is classified with it (a reviewed decision, e.g. `6.3.1-2` for E1 selections). |
| `text` | The exact text, a substring of the section's own text. Statements with the same text in one section take the occurrences in the order of their numbers. |
| `justification` | Optional: for a statement that no case can test, a `category` and a one-sentence `reason`. Never together with a case that names the statement. |

**Justification categories.**

| Category | Meaning |
|---|---|
| `issuer-process` | How an issuer performs an assessment; the signed output cannot show it. |
| `definition-semantics` | Domain semantics of a particular assertion definition, beyond the generic checks. |
| `out-of-band` | Discovery, lifecycle, privacy and operational controls (§12, §13). |
| `not-observable` | Implementation behaviour the adapter protocol cannot observe. |
| `editorial` | Statements about the document itself or about conformance claims (§2). |

**What `check` verifies** (rules in [`case-format.md`](case-format.md), section 11): the inventory against its schema (`statement-id`, `statement-section`, `statement-level`, `statement-class`, `statement-text`, `statement-justification`); `specCommit` against `SOURCE.md` (`inventory-commit`); every `text` found verbatim in its section (`statement-text`); every keyword occurrence in exactly one statement (`statement-keyword`); the strongest keyword as `level` (`statement-level`); the class of the extension sections and of the §15.1 rows (`statement-class`); one statement per §15.1 row (`statement-row`); ids unique and starting with their section (`statement-id`); a justification is one sentence and its statement is named by no active or disputed case (`statement-justification`).

**After a sync** that changes the spec text, `check` reports every statement whose text is gone, every keyword outside a statement and every case naming a removed id. Update the inventory by hand, keeping the ids of unchanged statements, then map the cases and run `coverage`.

## 3. Cases name statements

`case.json` (written in `src/case.json`) has an optional member `statements` after `specRefs` ([`case-format.md`](case-format.md), section 4):

```json
"specRefs": [
  { "section": "15.1", "row": "Core: evaluatedAt equals validUntil" },
  { "section": "6.1" },
  { "section": "10.2" },
  { "section": "11" }
],
"statements": ["11-3", "15.1-14"],
```

- A case names every statement whose rule its expected result follows from, as read from the specification text (never from an implementation). A case with a §15.1 `row` names that row's statement.
- The section of each named statement, or a parent section of it, is in `specRefs` (`statement-spec-ref`); every id is in the inventory (`statement-unknown`); the array is nonempty and has no duplicates (`statements`).
- A case that tests only descriptive normative text (grammars, tables, sentences without an uppercase keyword) names none. The report lists such cases for information.
- When a statement decides the expected result but its section is not yet cited, the section is added to `specRefs` (for a §15.1 row: `{"section": "15.1", "row": …}`); `specRefs` lists every section the expected result follows from.

**Mapping conventions** (applied to the whole suite, so that equivalent cases name the same statements):

| Cases | Statements they name |
|---|---|
| Every issuer case (a signed credential is expected) | `8.1-1` direct JWS, `8.1-2` no `vc` wrapper, `8.1-3` JOSE signature encoding, `4.1-5` no payload members beyond §6.1 |
| Every verifier case that expects acceptance | `8.1-1`, `8.1-3`, `8.2-2` issuer and key matched in the trust policy; plus the rule the case varies (e.g. `8.1-4`/`8.1-5` for header member order) |
| Verifier cases that expect rejection | the rule that rejects (`8.1-6` malformed or outside the fixed shape, `8.1-7` algorithm allowlist, `8.1-3` signature encoding, `4.1-5` extra payload members, …) |
| Every evaluator case | `11-3` and `11-4`: the expected reason and error codes are listed codes, never replaced by UNSPECIFIED |
| Evaluator cases with a decisive comparison (PREDICATE_SATISFIED or PREDICATE_VIOLATED) | `5.2-1`; with an admitted violating observation also `10.3-2` |
| Evaluator cases with CONFLICT | `2-4` conservative conflict rule, `5.3-1`, `5.3-2`, `10.3-2`, `15.1-9` |
| Evaluator cases excluding a record for its method, issuer or definition authorization | `3-1` |
| Evaluator cases with missing, invalid, future or inconsistent times | `4.2-7` |
| A case that repeats another case's scenario (order, duplicates) | the statements of that scenario; a case cites at most one §15.1 row, so a case with its own row (e.g. `15.1-17`) does not also name the row of the repeated scenario |
| Validator cases rejecting a value that violates its defined form (grammar, token, fixed value) | `4.1-1` malformed values, unless a more specific statement names the form (`4.2-6` timestamps, `4.1-6` absolute URIs, `4.1-8` HTTPS, `4.1-10` integers in free JSON, `4.2-1` iri) |
| Validator cases rejecting a member that is not specified for the object or its form | `4.1-4` (`4.1-5` for the credential payload) |
| Validator cases rejecting an extension member without its declaration | `2.1-1`, and `2.2-1` for a profile, report body or trust policy |
| Validator cases accepting the boundary of a rule (e.g. a manual assessment without tools) | that rule |

Cases that only accept a complete valid object (carriers, `full-*`, `e2e-*` of the validator class) and validator cases that reject a structural rule stated without a keyword (missing required members, empty arrays, duplicate local ids, field combinations of the record forms) name none.

## 4. `off-conformance coverage`

```
off-conformance coverage [<suite dir>] [--report-dir <dir>] [--fail-under <p>]
```

Reads `inventory/statements.json` and the `case.json` of every case as it is on disk (no regeneration; that is `check`'s job) and derives the **status** of every statement:

| Status | When |
|---|---|
| `covered` | At least one `active` case names it. |
| `covered-disputed` | Only `disputed` cases name it; reported with their `off-specification` issues. |
| `justified` | No case names it and it has a justification. |
| `gap` | None of these. `withdrawn` cases never count. |

**Gate value:** the share of core `MUST` statements (class `core`, level `MUST`, including the core §15.1 rows) whose status is `covered`, `covered-disputed` or `justified`, as a percentage with one decimal, rounded down (`floor(1000 · accounted / total) / 10`; 100.0 when there is none). SHOULD, MAY and extension statements are reported, not gated.

**Output.** The text report goes to stdout:

```
off-conformance coverage (OFF 0.3-draft)
Spec text: off-specification commit 8c3a7b8ca497ec5735e658ee5a4fca634bc27d3b
Gate: 100.0 % of core MUST statements covered, covered-disputed or justified (128 of 128)

Statements: 157
By class:
  core: 142 (covered 95, covered-disputed 3, justified 44, gap 0)
  …
By level:
  …
By status:
  …

Gaps (14):
  4.5.1-1  §4.5.1  MUST  E1  gap  The evaluator MUST support the selector format; a record whose selector …
  …

Covered and justified statements (143):
  2-1  §2  MUST  core  justified  editorial: The sentence defines the keywords of …
  4.1-1  §4.1  MUST  core  covered  validator-json-bom-001, …
  …

Cases without statements (…; they test descriptive text only; information, not a finding):
  validator-carrier-credential-001  §4.1, §6.1
  …
```

Every statement appears with id, section, level, class and status, followed by its cases (for `covered-disputed` also the issues), its justification, or for a gap its text. The gaps come first; within each group the inventory order holds.

**`--report-dir <dir>`** also writes `coverage.json` (schema [`schema/coverage.schema.json`](../schema/coverage.schema.json)) and `coverage.txt`, which is byte-identical to stdout. The directory must not be the suite directory or lie inside `cases/`, `fixtures/` or `schema/`.

**`--fail-under <p>`** (a number from 0 to 100, e.g. `94.5`): exit `1` when the gate value is below `p`, with a message on stderr; the report is written anyway.

**Exit codes:** `0` the report was written (gaps alone never fail without `--fail-under`); `1` the gate value is below `--fail-under`; `2` usage error (invalid `--fail-under`, missing suite directory, forbidden report directory) or an inventory that is missing or invalid against its schema; `3` internal error.

**In CI** `.factory/setup.json` runs `off-conformance coverage --fail-under 100` as the check `coverage`: every core MUST statement is covered or justified (PROJ-15 closed the last core gaps), and a change that leaves one uncovered fails CI. The remaining gaps are statements of the extensions E1 to E5; they are reported, not gated.
