# Design: PROJ-3 Case Format and Suite Check

**Spec:** [spec.md](spec.md)

## A) Components
```
schema/
+-- case.schema.json          JSON Schema 2020-12 of case.json (structure, per-class inputs and expected)
+-- artifacts.schema.json     JSON Schema 2020-12 of the artifact index
docs/
+-- case-format.md            the format for case authors and third parties, one example per class, rule list
src/off_conformance/
+-- cli.py                    gains the subcommand "check [<suite dir>] [--case <id>]..."
+-- findings.py               a finding (case id, file, pointer, rule, message), sorting, the list of rules
+-- strict_json.py            strict reader: size limit, BOM, UTF-8, depth, duplicates, non-finite numbers, limits
+-- schemas.py                loads the two schemas (no remote retrieval) and turns schema errors into findings
+-- paths.py                  index path rules, confinement to the case directory, exact letter case on disk
+-- case_rules.py             rules a schema cannot express: directory names, index, digests, references, code sets
+-- suite_check.py            walks cases/, applies everything, applies suite-wide rules, builds the summary
tests/
+-- examples/valid/cases/...  one valid case per class with its input files (also the examples in the docs)
+-- test_*.py                 one invalid example per rule, command behaviour, schemas, docs
.factory/setup.json           gains the check "cases": off-conformance check
```

How `check` works:
1. Find the class directories under `cases/`. Hidden entries are ignored; anything else that is not one of the four class names, or a plain file inside a class directory, is a layout finding.
2. For every case directory: read `case.json` with the strict reader. If strict JSON or a limit fails, those are the findings for that file and its content is not checked further (no follow-on noise).
3. Validate the parsed `case.json` against `schema/case.schema.json`. Each schema error becomes one finding with the pointer of the offending member.
4. Apply the rules that need more than a schema: `id` versus directory, `class` versus parent directory, duplicate requirement ids, codes in both `mustInclude` and `mustNotInclude`, `requiresDomainSupport` versus `supportedDefinitions`.
5. Locate the index (`inputs.artifacts` or `artifacts.json`), check that path, read it strictly, validate it against `schema/artifacts.schema.json`, then check every entry: path rules, confinement after symbolic links, exact letter case of every path segment against the directory listing, the file's SHA-256, duplicate (`id`, digest) pairs. Then every ArtifactRef in `inputs`, `requiresDomainSupport` and the issuer's `expected.payload` must match an entry.
6. Suite-wide rules over all case files: duplicate `id`s and the `replacedBy` target.
7. Output: with no findings, the number of cases per class on stdout and exit 0; otherwise every finding as one sorted line on stdout and exit 1.

## B) Data Model
Nothing is stored. A finding has:
- case id: the name of the case directory (for entries outside a case directory: the entry's name);
- file: the path relative to the suite directory, with `/` separators, e.g. `cases/core-verifier/verifier-alg-none-001/case.json`;
- JSON Pointer (empty for findings about the whole file);
- rule: a stable identifier such as `unknown-member` or `index-digest-mismatch`, listed in `docs/case-format.md`;
- message: one line in English.

Output line: `<case id>: <file>#<pointer>: <rule>: <message>`. Lines are sorted by case id, file, pointer (array indices numerically), rule and message, so the output is byte-identical between runs. Characters outside printable ASCII are written as escapes, so odd file names never break the output.

## C) Technical Decisions
- **The schemas do the structural work.** `check` validates every `case.json` and index against the committed schemas, so the schemas that third parties read are exactly the ones the suite enforces. Rules a schema cannot express (comparison with directory names, files on disk, digests, uniqueness across entries or cases) live in Python.
- **Rule names come from the schema.** Schema parts carry the annotation `x-rule` (and, where the generic text would be unclear, `x-message`), which JSON Schema 2020-12 allows as an unknown keyword. Without an annotation the rule follows from the keyword (`unknown-member`, `missing-member`, `type`, `value`). The schemas use `if`/`then` per class and per status instead of `oneOf`, so every error points at the member at fault.
- **No remote retrieval.** The validator gets an empty reference registry; both schemas only use local `#/$defs/...` references. A test checks both against the 2020-12 metaschema and for remote `$ref`s.
- **Strict reading before parsing.** At most 256 KiB + 1 byte is read (EC-7). The nesting depth is measured by a small scan before the standard `json` parser runs, so deeply nested input never reaches the parser. Duplicate members, non-finite numbers and overlong number literals are marked during parsing and reported with their pointer. Number literals keep their source text and are never converted through `float` for checks.
- **Confinement before reading.** An index path is checked textually first (absolute, `.`, `..`, empty segment, backslash, colon, control characters), then resolved with symbolic links and compared with the resolved case directory. A file is opened only after both checks pass. The same applies to `case.json` itself (EC-1) and to `inputs.artifacts`.
- **Letter case checked by listing.** Every segment of an index path is compared with the exact names in its parent directory, so `Report.json` versus `report.json` is a finding on case-insensitive file systems as well (AC-27).
- **Errors per case, not per run.** Unreadable files or directories become findings of that case (EC-2). Only an unexpected exception exits with 3; findings are printed only after the run completes, so a partial list is never shown as complete (EC-10).
- **Schema location.** The schemas are read from `schema/` of the source checkout the tool runs from (the project is installed in editable mode by `uv sync`, nothing is published). If they are missing, `check` exits 3.
- **`--case`** selects case directories by name; all `case.json` files are still read for the suite-wide rules, but only findings of the selected cases are reported.
- **Explicit expectations.** Every evaluator requirement result needs `id`, `outcome` and `acceptedTrace` (an empty list states "no accepted evidence" explicitly); `reasons` and `excludedTrace` are optional and default to "nothing required".

## D) Dependencies
- `jsonschema` (runtime, already chosen in `docs/stack.md`): JSON Schema 2020-12 validation, remote loading off.
- `types-jsonschema` (development only): type hints for `mypy --strict`.

## E) Backend Needed?
No. A command-line check over files.

## F) Operations
- **New dependencies → health check:** none (no service).
- **New state → `state`:** none; `check` only reads.
- **New secrets (names only):** none.
- **Feature flag:** none.
- New check `cases` in `.factory/setup.json`; CI runs it through `run-checks` automatically.

## Decision Log
- **Schema drives structure, Python the rest** | **Alternative:** every rule in Python, schemas only as documentation | **Trade-off:** annotations in the schema are a small extension, but schema and check can never drift apart (2026-12-01)
- **Strict-JSON findings stop further checks of that file** | **Alternative:** check the last value of a duplicate member anyway | **Trade-off:** fewer findings at once for a broken file, but no misleading follow-on findings (2026-12-01)
- **`file` relative to the suite directory** | **Alternative:** relative to the case directory | **Trade-off:** longer lines, but two cases with the same id in different class directories stay distinguishable (AC-16) and paths can be opened directly (2026-12-01)
- **Valid examples committed under `tests/examples/`, issuer key file written at test time** | **Alternative:** build all examples in code | **Trade-off:** the documentation examples are real files that pass `check`; no key material is committed (2026-12-01)
- **Lone surrogates in strings are a finding (`json-lone-surrogate`)** | **Alternative:** accept them | **Trade-off:** one rule beyond the listed ones, needed because `case.json` must be valid under OFF §4.1 (I-JSON) for strict adapter parsers (2026-12-01)

## Implementation
- Built as planned: `schema/case.schema.json`, `schema/artifacts.schema.json`, `docs/case-format.md`, the modules `findings`, `strict_json`, `paths`, `schemas`, `case_rules`, `suite_check` and the subcommand `check`. 66 rules, listed in `docs/case-format.md` section 11.
- The four per-class `inputs` definitions carry the rule `inputs`, so a missing input of the class is reported as `inputs` (AC-22); a member of another class's inputs is `unknown-member`.
- `.github/scripts/run-checks` names the gate of the new check `cases` ("Suite check (off-conformance check)").
- `docs/design-system.md`: the `specRefs` example and the evaluator report-accounting line follow the spec's decisions now (as stated in the check of #15).
- The example suite's `report.jws` and issuer key file are placeholders written by the tests (`tests/helpers.py`); nothing key-like is committed.
