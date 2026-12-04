"""The normative-statement inventory, the case links and their check rules (PROJ-12 AC-3 to
AC-9, EC-1, EC-2, EC-4, EC-5).

The repository's inventory is checked against the vendored spec text; the rules are exercised
on a small synthetic spec text inside a copy of the example suite.
"""

import json
import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from helpers import CASES, Suite
from off_conformance.findings import RULES, Finding
from off_conformance.inventory import (
    CATEGORIES,
    EXTENSION_SECTIONS,
    InventoryError,
    inventory_findings,
    load_inventory,
    named_statements,
)
from off_conformance.schemas import schema_problems
from off_conformance.spec_text import (
    KEYWORD_LEVEL,
    parse_spec_text,
    pinned_commit,
    read_spec_text,
    strongest_level,
)
from off_conformance.suite_check import check_format, check_suite

REPO = Path(__file__).resolve().parents[1]
COMMIT = "8c3a7b8ca497ec5735e658ee5a4fca634bc27d3b"
INVENTORY_RULES = list(RULES)[
    list(RULES).index("statements") : list(RULES).index("manifest-missing")
]
EV, VE, VA, IS = "core-evaluator", "core-verifier", "core-validator", "core-issuer"

Json = Any


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


def _inventory() -> Json:
    return _load(REPO / "inventory" / "statements.json")


def _repo_cases() -> list[Json]:
    return [_load(path) for path in sorted((REPO / "cases").glob("*/*/case.json"))]


# The repository inventory (AC-3 to AC-6) ------------------------------------------------------


def test_repository_inventory_has_no_findings() -> None:
    """AC-3 to AC-6: check finds nothing in the committed inventory and spec text."""
    inventory, findings = inventory_findings(REPO, named_statements(_repo_cases()))
    assert findings == []
    assert inventory is not None
    assert inventory.spec_commit == COMMIT == pinned_commit(REPO)


def test_every_keyword_lies_in_exactly_one_statement() -> None:
    """AC-3 (§2): every uppercase BCP 14 keyword of §1-§15 lies in exactly one statement's
    text, and every text is a substring of its section's own text."""
    spec = read_spec_text(REPO)
    statements = _inventory()["statements"]
    spans: list[tuple[int, int]] = []
    for statement in statements:
        section = spec.section(statement["section"])
        assert section is not None, statement["id"]
        own = spec.own_text(section)
        assert statement["text"] in own, statement["id"]
    duplicates: dict[tuple[str, str], int] = {}
    for statement in sorted(statements, key=lambda s: int(s["id"].rsplit("-", 1)[1])):
        section = spec.section(statement["section"])
        assert section is not None
        key = (statement["section"], statement["text"])
        skip = duplicates.get(key, 0)
        duplicates[key] = skip + 1
        start = -1
        for _ in range(skip + 1):
            start = spec.own_text(section).index(statement["text"], start + 1)
        spans.append((section.start + start, section.start + start + len(statement["text"])))
    keywords = spec.keywords()
    assert len(keywords) == 147
    for keyword in keywords:
        owners = [span for span in spans if span[0] <= keyword.start and keyword.end <= span[1]]
        assert len(owners) == 1, keyword


def test_sections_one_to_fifteen_only() -> None:
    """AC-3: Appendix A, TODOs and References are not part of any section."""
    spec = read_spec_text(REPO)
    numbers = [section.number for section in spec.sections]
    assert numbers[0] == "1"
    assert numbers[-1] == "15.2"
    assert "4.5.1" in numbers
    assert all(not number.startswith(("A", "0")) for number in numbers)
    appendix = spec.text.index("## Appendix A")
    assert all(section.end <= appendix for section in spec.sections)


def test_every_row_of_15_1_is_one_statement() -> None:
    """AC-4: 28 rows, each one statement with both cells, level MUST, class from its prefix."""
    spec = read_spec_text(REPO)
    rows = spec.rows()
    assert len(rows) == 28
    statements = [s for s in _inventory()["statements"] if s["section"] == "15.1"]
    assert [s["text"] for s in statements] == [row.text for row in rows]
    for statement, row in zip(statements, rows, strict=True):
        assert row.case_and_scope in statement["text"]
        assert row.expected in statement["text"]
        assert statement["level"] == "MUST"
        expected = "core" if row.case_and_scope.startswith("Core:") else row.case_and_scope[:2]
        assert statement["class"] == expected
    assert [s["class"] for s in statements].count("core") == 25
    assert [s["id"] for s in statements] == [f"15.1-{n}" for n in range(1, 29)]


def test_ids_levels_and_extension_classes() -> None:
    """AC-5: ids <section>-<n> numbered from 1 in document order, unique; level is the
    strongest keyword; statements of the extension sections have their class."""
    statements = _inventory()["statements"]
    ids = [s["id"] for s in statements]
    assert len(ids) == len(set(ids)) == 157
    numbers: dict[str, int] = {}
    for statement in statements:
        section, number = statement["id"].rsplit("-", 1)
        assert section == statement["section"]
        assert int(number) == numbers.get(section, 0) + 1
        numbers[section] = int(number)
        if statement["section"] != "15.1":
            found = re.findall(
                r"\b(MUST NOT|SHOULD NOT|MUST|REQUIRED|SHOULD|MAY)\b", statement["text"]
            )
            assert statement["level"] == strongest_level([KEYWORD_LEVEL[k] for k in found])
        if statement["section"] in EXTENSION_SECTIONS:
            assert statement["class"] == EXTENSION_SECTIONS[statement["section"]]


def test_the_section_2_definition_sentence_is_an_editorial_statement() -> None:
    """EC-4: the bold keywords of the §2 definition sentence form one statement."""
    first = _inventory()["statements"][0]
    assert first["id"] == "2-1"
    assert "**MUST NOT**" in first["text"]
    assert first["level"] == "MUST"
    assert first["justification"]["category"] == "editorial"


def test_justifications_are_categorised_and_exclusive_with_cases() -> None:
    """AC-6: five categories, one sentence; a statement named by a case has none."""
    named = named_statements(_repo_cases())
    for statement in _inventory()["statements"]:
        justification = statement.get("justification")
        if justification is None:
            continue
        assert justification["category"] in CATEGORIES
        reason = justification["reason"]
        assert reason.endswith(".")
        assert not re.search(r"[.!?]\s+\S", reason[:-1]), statement["id"]
        assert statement["id"] not in named


# The cases (AC-7 to AC-9) ---------------------------------------------------------------------


def test_every_row_case_names_its_row_statement() -> None:
    """AC-8: a case citing a §15.1 row names that row's statement; every named statement's
    section is cited."""
    rows = {
        s["text"].split("|")[0].strip(): s["id"]
        for s in _inventory()["statements"]
        if s["section"] == "15.1"
    }
    sections = {s["id"]: s["section"] for s in _inventory()["statements"]}
    linked = 0
    for case in _repo_cases():
        named = case.get("statements", [])
        linked += bool(named)
        for ref in case["specRefs"]:
            if "row" in ref:
                assert rows[ref["row"]] in named, case["id"]
        cited = [ref["section"] for ref in case["specRefs"]]
        for ident in named:
            section = sections[ident]
            assert any(section == c or section.startswith(c + ".") for c in cited), case["id"]
    assert linked == 270  # 265 of PROJ-12 and the 5 cases of PROJ-15


def test_statements_follow_spec_refs_in_case_json() -> None:
    """AC-9: statements is placed after specRefs in every case that has it."""
    for path in sorted((REPO / "cases").glob("*/*/src/case.json")):
        members = list(_load(path))
        if "statements" in members:
            assert members[members.index("specRefs") + 1] == "statements", path


def test_case_schema_describes_statements() -> None:
    """AC-9: the schema and the case format document describe statements; a case without it
    stays valid."""
    schema = _load(REPO / "schema" / "case.schema.json")
    assert "statements" in schema["properties"]
    assert "statements" not in schema["required"]
    doc = (REPO / "docs" / "case-format.md").read_text(encoding="utf-8")
    assert "| `statements` | Optional |" in doc
    case = _load(
        REPO / "cases" / "core-validator" / "validator-carrier-credential-001" / "case.json"
    )
    assert "statements" not in case
    assert schema_problems("case.schema.json", case) == []


@pytest.mark.parametrize(
    ("value", "rule"),
    [
        ([], "statements"),
        (["8.1-6", "8.1-6"], "statements"),
        (["8.1"], "statements"),
        ("x", "statements"),
    ],
)
def test_schema_rejects_malformed_statements(value: object, rule: str) -> None:
    """AC-7: empty, duplicate or malformed statements are findings of the rule statements."""
    case = _load(REPO / "cases" / "core-verifier" / "verifier-high-s-001" / "case.json")
    case["statements"] = value
    problems = schema_problems("case.schema.json", case)
    assert [problem.rule for problem in problems] == [rule]


# The rules on a synthetic spec text ----------------------------------------------------------

SPEC = """# Synthetic

## Abstract

Outside every section a MUST does not count.

## 1 Scope

Lowercase must is prose.

## 4 Shared

### 4.1 JSON

Duplicate members MUST be rejected. Values MAY be long. Values MAY be long.

| Field | Rule |
| ----- | ---- |
| `id`  | Identifier; MUST NOT contain a fragment. |

```json
## 9 a heading inside code
```

#### 4.5.1 Extension E1: Selection

The evaluator MUST support the selector format.

## 15 Conformance

### 15.1 Required evaluator behavior

| Case and scope           | Expected outcome                     |
| ------------------------ | ------------------------------------ |
| Core: No matching report | Requirement UNKNOWN; NOT_ASSESSABLE. |
| E3: Acceptance reference | Evaluation error; result null.       |

## Appendix A Worked example (informative)

It MUST be ignored.
"""

STATEMENTS: list[Json] = [
    {
        "id": "4.1-1",
        "section": "4.1",
        "level": "MUST",
        "class": "core",
        "text": "Duplicate members MUST be rejected.",
    },
    {
        "id": "4.1-2",
        "section": "4.1",
        "level": "MAY",
        "class": "core",
        "text": "Values MAY be long.",
    },
    {
        "id": "4.1-3",
        "section": "4.1",
        "level": "MAY",
        "class": "core",
        "text": "Values MAY be long.",
        "justification": {"category": "editorial", "reason": "A synthetic statement."},
    },
    {
        "id": "4.1-4",
        "section": "4.1",
        "level": "MUST",
        "class": "core",
        "text": "Identifier; MUST NOT contain a fragment.",
    },
    {
        "id": "4.5.1-1",
        "section": "4.5.1",
        "level": "MUST",
        "class": "E1",
        "text": "The evaluator MUST support the selector format.",
    },
    {
        "id": "15.1-1",
        "section": "15.1",
        "level": "MUST",
        "class": "core",
        "text": "Core: No matching report | Requirement UNKNOWN; NOT_ASSESSABLE.",
    },
    {
        "id": "15.1-2",
        "section": "15.1",
        "level": "MUST",
        "class": "E3",
        "text": "E3: Acceptance reference | Evaluation error; result null.",
    },
]

SOURCE = f"# Vendored\n\n| | |\n|---|---|\n| Commit | `{COMMIT}` |\n"


def make_suite(tmp_path: Path) -> Suite:
    """The example suite with the synthetic spec text and its complete inventory; the
    validator case names 4.1-1."""
    suite = Suite.create(tmp_path / "suite")
    vendor = suite.root / "vendor" / "off-specification"
    vendor.mkdir(parents=True)
    (vendor / "open-fitness-framework-spec.md").write_bytes(SPEC.encode("utf-8"))
    (vendor / "SOURCE.md").write_text(SOURCE, encoding="utf-8")
    write_inventory(suite, {"specCommit": COMMIT, "statements": json.loads(json.dumps(STATEMENTS))})
    name_statements(suite, VA, ["4.1-1"])
    return suite


def write_inventory(suite: Suite, document: Json) -> None:
    path = suite.root / "inventory" / "statements.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")


def inventory_document(suite: Suite) -> Json:
    return _load(suite.root / "inventory" / "statements.json")


def name_statements(suite: Suite, cls: str, ids: list[str], refs: list[str] | None = None) -> None:
    case = suite.load(cls)
    case.pop("statements", None)
    rebuilt: Json = {}
    for key, value in case.items():
        rebuilt[key] = value
        if key == "specRefs":
            if refs is not None:
                rebuilt[key] = [{"section": section} for section in refs]
            rebuilt["statements"] = ids
    suite.save(cls, rebuilt)


def change_inventory(change: Callable[[Json], None]) -> Callable[[Suite], None]:
    def mutate(suite: Suite) -> None:
        document = inventory_document(suite)
        change(document)
        write_inventory(suite, document)

    return mutate


def statement(ident: str) -> Callable[[Json], Json]:
    return lambda document: next(s for s in document["statements"] if s["id"] == ident)


def _set(ident: str, member: str, value: object) -> Callable[[Suite], None]:
    def change(document: Json) -> None:
        statement(ident)(document)[member] = value

    return change_inventory(change)


def _remove(ident: str) -> Callable[[Suite], None]:
    def change(document: Json) -> None:
        document["statements"] = [s for s in document["statements"] if s["id"] != ident]

    return change_inventory(change)


def _append(item: Json) -> Callable[[Suite], None]:
    return change_inventory(lambda document: document["statements"].append(item))


def _spec_text(text: str) -> Callable[[Suite], None]:
    def mutate(suite: Suite) -> None:
        path = suite.root / "vendor" / "off-specification" / "open-fitness-framework-spec.md"
        path.write_bytes(text.encode("utf-8"))

    return mutate


def _delete(*parts: str) -> Callable[[Suite], None]:
    return lambda suite: suite.root.joinpath(*parts).unlink()


def _case(cls: str, ids: list[str], refs: list[str] | None = None) -> Callable[[Suite], None]:
    return lambda suite: name_statements(suite, cls, ids, refs)


EXAMPLES: list[tuple[str, str, Callable[[Suite], None], str]] = [
    ("empty", "statements", _case(VA, []), "/statements"),
    ("duplicate", "statements", _case(VA, ["4.1-1", "4.1-1"]), "/statements"),
    ("malformed-id", "statements", _case(VA, ["4.1"]), "/statements/0"),
    ("unknown", "statement-unknown", _case(VA, ["4.1-9"]), "/statements/0"),
    ("not-cited", "statement-spec-ref", _case(VA, ["4.5.1-1"], ["15.1"]), "/statements/0"),
    ("no-inventory", "inventory-missing", _delete("inventory", "statements.json"), ""),
    (
        "no-spec-text",
        "inventory-missing",
        _delete("vendor", "off-specification", "open-fitness-framework-spec.md"),
        "",
    ),
    (
        "commit",
        "inventory-commit",
        change_inventory(lambda d: d.update(specCommit="0" * 40)),
        "/specCommit",
    ),
    (
        "commit-format",
        "inventory-commit",
        change_inventory(lambda d: d.update(specCommit="abc")),
        "/specCommit",
    ),
    ("id-section", "statement-id", _set("4.1-2", "id", "4.2-2"), "/statements/1/id"),
    ("id-pattern", "statement-id", _set("4.1-2", "id", "4.1-x"), "/statements/1/id"),
    ("id-duplicate", "statement-id", _set("4.1-2", "id", "4.1-1"), "/statements/1/id"),
    (
        "section-unknown",
        "statement-section",
        _set("4.1-2", "section", "4.2"),
        "/statements/1/section",
    ),
    (
        "section-pattern",
        "statement-section",
        _set("4.1-2", "section", "4.x"),
        "/statements/1/section",
    ),
    (
        "text-missing",
        "statement-text",
        _set("4.1-1", "text", "Members MUST be rejected twice."),
        "/statements/0/text",
    ),
    ("text-empty", "statement-text", _set("4.1-1", "text", ""), "/statements/0/text"),
    ("keyword-uncovered", "statement-keyword", _remove("4.1-1"), ""),
    (
        "keyword-twice",
        "statement-keyword",
        _append(
            {
                "id": "4.1-5",
                "section": "4.1",
                "level": "MUST",
                "class": "core",
                "text": "Duplicate members MUST",
            }
        ),
        "",
    ),
    ("level", "statement-level", _set("4.1-1", "level", "SHOULD"), "/statements/0/level"),
    ("level-token", "statement-level", _set("4.1-1", "level", "MUST NOT"), "/statements/0/level"),
    (
        "level-no-keyword",
        "statement-level",
        _set("4.1-1", "text", "Duplicate members"),
        "/statements/0/text",
    ),
    ("row-level", "statement-level", _set("15.1-1", "level", "MAY"), "/statements/5/level"),
    ("class-extension", "statement-class", _set("4.5.1-1", "class", "core"), "/statements/4/class"),
    ("class-row", "statement-class", _set("15.1-2", "class", "core"), "/statements/6/class"),
    ("class-token", "statement-class", _set("4.1-1", "class", "E9"), "/statements/0/class"),
    ("row-missing", "statement-row", _remove("15.1-1"), ""),
    (
        "row-twice",
        "statement-row",
        _append(
            {
                "id": "15.1-3",
                "section": "15.1",
                "level": "MUST",
                "class": "core",
                "text": "Core: No matching report | Requirement UNKNOWN; NOT_ASSESSABLE.",
            }
        ),
        "",
    ),
    (
        "justification-category",
        "statement-justification",
        _set("4.1-3", "justification", {"category": "untestable", "reason": "A reason."}),
        "/statements/2/justification/category",
    ),
    (
        "justification-two-sentences",
        "statement-justification",
        _set("4.1-3", "justification", {"category": "editorial", "reason": "One. Two."}),
        "/statements/2/justification/reason",
    ),
    (
        "justification-no-full-stop",
        "statement-justification",
        _set("4.1-3", "justification", {"category": "editorial", "reason": "No full stop"}),
        "/statements/2/justification/reason",
    ),
    (
        "justification-member",
        "statement-justification",
        _set("4.1-3", "justification", {"category": "editorial"}),
        "/statements/2/justification",
    ),
    (
        "justification-with-case",
        "statement-justification",
        _set("4.1-1", "justification", {"category": "editorial", "reason": "A reason."}),
        "/statements/0/justification",
    ),
]


def test_synthetic_suite_is_valid(tmp_path: Path) -> None:
    suite = make_suite(tmp_path)
    assert suite.findings() == ()


@pytest.mark.parametrize(("name", "rule", "mutate", "at"), EXAMPLES, ids=[e[0] for e in EXAMPLES])
def test_rule_example(
    tmp_path: Path, name: str, rule: str, mutate: Callable[[Suite], None], at: str
) -> None:
    """AC-3 to AC-7: one invalid example per rule; the finding names rule and pointer."""
    suite = make_suite(tmp_path)
    mutate(suite)
    findings = suite.findings()
    assert any(f.rule == rule and f.pointer == at for f in findings), [f.line() for f in findings]


def test_every_inventory_rule_has_an_example() -> None:
    """Every PROJ-12 rule of check has an invalid example here."""
    assert sorted(set(INVENTORY_RULES) - {rule for _name, rule, _m, _a in EXAMPLES}) == []


def test_findings_name_the_inventory_and_the_case(tmp_path: Path) -> None:
    """Findings about the inventory use the name inventory, about a case its id."""
    suite = make_suite(tmp_path)
    _remove("4.1-1")(suite)
    _case(VA, ["4.1-9"])(suite)
    lines = [finding.line() for finding in suite.findings()]
    assert any(
        line.startswith(
            "inventory: inventory/statements.json#: statement-keyword: MUST in section 4.1"
        )
        for line in lines
    )
    assert (
        f"{CASES[VA]}: cases/{VA}/{CASES[VA]}/case.json#/statements/0: statement-unknown: "
        in "\n".join(lines)
    )


def test_selected_case_reports_only_its_own_statement_findings(tmp_path: Path) -> None:
    """With --case, findings about the inventory itself are not reported."""
    suite = make_suite(tmp_path)
    _remove("4.1-1")(suite)
    _case(VA, ["4.1-9"])(suite)
    rules = {finding.rule for finding in suite.findings(CASES[VA])}
    assert rules == {"statement-unknown"}


def test_parent_section_in_spec_refs_is_enough(tmp_path: Path) -> None:
    """AC-7: a statement of 4.5.1 may be named with specRefs section 4.5 or 4; not with 4.6."""
    suite = make_suite(tmp_path)
    for refs, ok in (
        (["4"], True),
        (["4.5"], True),
        (["4.5.1"], True),
        (["4.6"], False),
        (["45"], False),
    ):
        _case(VA, ["4.5.1-1"], refs)(suite)
        assert (suite.findings() == ()) is ok, refs


def test_same_text_twice_gives_two_statements(tmp_path: Path) -> None:
    """EC-5: the same sentence twice in a section is two statements; a third has no text."""
    suite = make_suite(tmp_path)
    assert suite.findings() == ()
    _append(
        {
            "id": "4.1-5",
            "section": "4.1",
            "level": "MAY",
            "class": "core",
            "text": "Values MAY be long.",
        }
    )(suite)
    findings = suite.findings()
    assert {(f.rule, f.pointer) for f in findings} >= {
        ("statement-text", "/statements/7/text"),
    }
    assert "occurs fewer times than its statements" in findings[-1].message or any(
        "occurs fewer times" in f.message for f in findings
    )


def test_justification_with_a_withdrawn_case_is_allowed(tmp_path: Path) -> None:
    """EC-2 and EC-3: only active and disputed cases conflict with a justification."""
    suite = make_suite(tmp_path)
    _set("4.1-1", "justification", {"category": "editorial", "reason": "A reason."})(suite)
    assert {f.rule for f in suite.findings()} == {"statement-justification"}
    case = suite.load(VA)
    case["status"] = "withdrawn"
    case["withdrawnReason"] = "Replaced."
    suite.save(VA, case)
    assert suite.findings() == ()


def test_sync_changes_become_findings(tmp_path: Path) -> None:
    """EC-1: a changed spec text reports the lost statement and the new keyword; a case naming a
    removed id is a finding until it is updated."""
    suite = make_suite(tmp_path)
    changed = SPEC.replace(
        "Duplicate members MUST be rejected.", "Duplicate members MUST NOT pass."
    )
    _spec_text(changed)(suite)
    findings = suite.findings()
    rules = {(f.rule, f.pointer) for f in findings}
    assert ("statement-text", "/statements/0/text") in rules
    assert ("statement-keyword", "") in rules
    _remove("4.1-1")(suite)
    assert ("statement-unknown", "/statements/0") in {(f.rule, f.pointer) for f in suite.findings()}


def test_inventory_rules_do_not_apply_without_inventory_and_spec_text(tmp_path: Path) -> None:
    """A suite without inventory, spec text and statements (the example suites) has no such
    findings; a case with statements alone requires the inventory."""
    suite = Suite.create(tmp_path / "suite")
    assert suite.findings() == ()
    name_statements(suite, VA, ["4.1-1"])
    assert [f.rule for f in suite.findings()] == ["inventory-missing"]


def test_unreadable_inventory_and_spec_text(tmp_path: Path) -> None:
    """Broken files are findings, not crashes."""
    suite = make_suite(tmp_path)
    (suite.root / "inventory" / "statements.json").write_bytes(b'{"specCommit": 1,')
    assert [f.rule for f in suite.findings()] == ["json-syntax"]
    suite = make_suite(tmp_path / "second")
    (suite.root / "vendor" / "off-specification" / "open-fitness-framework-spec.md").write_bytes(
        b"\xff"
    )
    assert [f.rule for f in suite.findings()] == ["unreadable"]
    suite = make_suite(tmp_path / "third")
    (suite.root / "vendor" / "off-specification" / "SOURCE.md").unlink()
    assert [f.rule for f in suite.findings()] == ["inventory-commit"]


def test_inventory_that_is_a_directory_is_unreadable(tmp_path: Path) -> None:
    suite = make_suite(tmp_path)
    path = suite.root / "inventory" / "statements.json"
    path.unlink()
    path.mkdir()
    with pytest.raises(InventoryError) as error:
        load_inventory(suite.root)
    assert [f.rule for f in error.value.findings] == ["unreadable"]


def test_check_suite_applies_the_rules(tmp_path: Path) -> None:
    """The full check (with regeneration) applies the same rules as the format check."""
    suite = make_suite(tmp_path)
    src = suite.case_dir(VA) / "src" / "case.json"
    document = _load(src)
    rebuilt: Json = {}
    for key, value in document.items():
        rebuilt[key] = value
        if key == "specRefs":
            rebuilt["statements"] = ["4.1-9"]
    src.write_text(json.dumps(rebuilt, indent=2) + "\n", encoding="utf-8")
    shutil.copy(src, suite.path(VA))
    rules = {finding.rule for finding in check_suite(suite.root).findings}
    assert "statement-unknown" in rules
    assert check_format(suite.root).findings != ()


# spec_text details ----------------------------------------------------------------------------


def test_parse_sections_keywords_and_rows() -> None:
    spec = parse_spec_text(SPEC)
    assert [s.number for s in spec.sections] == ["1", "4", "4.1", "4.5.1", "15", "15.1"]
    assert [k.keyword for k in spec.keywords()] == ["MUST", "MAY", "MAY", "MUST NOT", "MUST"]
    rows = spec.rows()
    assert [row.extension_class for row in rows] == ["core", "E3"]
    assert rows[0].text == "Core: No matching report | Requirement UNKNOWN; NOT_ASSESSABLE."
    assert spec.text[rows[0].start : rows[0].start + len(rows[0].text)] == rows[0].text
    assert spec.section("9") is None
    assert spec.section_of(0) is None


def test_parse_without_rows_section_and_at_end_of_text() -> None:
    spec = parse_spec_text("## 2 Only\n\nIt MUST hold.\n")
    assert spec.rows() == ()
    assert spec.sections[0].end == len(spec.text)
    assert strongest_level([]) is None


def test_rows_skip_short_lines_and_escaped_pipes() -> None:
    text = (
        "### 15.1 Rows\n\n| A | B |\n| - | - |\n| only one |\n"
        "| Core: x \\| y | z |\n\ntext\n\n| C | D |\n"
    )
    rows = parse_spec_text(text).rows()
    assert [(row.case_and_scope, row.expected) for row in rows] == [("Core: x \\| y", "z")]


def test_findings_are_valid_rules() -> None:
    for rule in INVENTORY_RULES:
        assert Finding("inventory", "inventory/statements.json", "", rule, "x").rule == rule
