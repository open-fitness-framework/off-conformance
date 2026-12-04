"""The normative-statement inventory and its rules (PROJ-12, docs/coverage.md).

``inventory/statements.json`` lists every normative statement of sections 1 to 15 of the vendored
specification text (OFF §2: every sentence, list item or table cell with an uppercase BCP 14
keyword, and every row of the §15.1 table). ``check`` verifies it against the vendored text
(every text found verbatim in its section, every keyword occurrence in exactly one statement,
ids, levels, extension classes, the §15.1 rows, justifications) and verifies the ``statements``
member of every case (known ids, sections in ``specRefs``).
"""

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from off_conformance.findings import Finding, quote
from off_conformance.schemas import schema_problems
from off_conformance.spec_text import (
    ROWS_SECTION,
    SPEC_TEXT,
    SpecText,
    pinned_commit,
    read_spec_text,
    strongest_level,
)
from off_conformance.strict_json import read_strict

INVENTORY = ("inventory", "statements.json")
"""Path of the inventory relative to the suite directory."""
INVENTORY_FILE = "/".join(INVENTORY)
INVENTORY_NAME = "inventory"
"""The name under which findings about the inventory are reported."""
STATEMENTS_SCHEMA = "statements.schema.json"

EXTENSION_SECTIONS = {"4.5.1": "E1", "5.3.1": "E2", "5.4.1": "E3", "8.3": "E4", "9.1": "E5"}
"""The sections of the optional extensions (OFF §2.2) and their classes."""

CATEGORIES = (
    "issuer-process",
    "definition-semantics",
    "out-of-band",
    "not-observable",
    "editorial",
)
"""The justification categories, in the order of the spec of PROJ-12."""

_ID = re.compile(r"^((?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*))*)-([1-9][0-9]*)$")
_SENTENCE_BREAK = re.compile(r"[.!?]\s+\S")
_COUNTING = ("active", "disputed")
"""Case statuses whose ``statements`` count; withdrawn cases never do."""


@dataclass(frozen=True)
class Justification:
    """Why no case can test a statement: a category and a one-sentence reason."""

    category: str
    reason: str


@dataclass(frozen=True)
class Statement:
    """One normative statement of the inventory."""

    id: str
    section: str
    level: str
    cls: str
    text: str
    justification: Justification | None
    index: int

    @property
    def number(self) -> int:
        """The ``<n>`` of the id."""
        return int(self.id.rsplit("-", 1)[1])

    @property
    def gated(self) -> bool:
        """Whether the statement counts for the gate: a core ``MUST`` statement."""
        return self.cls == "core" and self.level == "MUST"


@dataclass(frozen=True)
class Inventory:
    """The parsed inventory: the pinned commit and the statements in file order."""

    spec_commit: str
    statements: tuple[Statement, ...]

    def by_id(self) -> dict[str, Statement]:
        """The statements by id (the first one for a duplicate id)."""
        found: dict[str, Statement] = {}
        for statement in self.statements:
            found.setdefault(statement.id, statement)
        return found


class InventoryError(Exception):
    """The inventory cannot be read or is not valid against its schema."""

    def __init__(self, findings: Sequence[Finding]) -> None:
        super().__init__("; ".join(finding.line() for finding in findings))
        self.findings = tuple(findings)


def _finding(at: str, rule: str, message: str, file: str = INVENTORY_FILE) -> Finding:
    return Finding(INVENTORY_NAME, file, at, rule, message)


def _parse(value: Mapping[str, Any]) -> Inventory:
    """Build the inventory from a document that is valid against its schema."""
    statements: list[Statement] = []
    for index, item in enumerate(value["statements"]):
        justification = None
        if "justification" in item:
            justification = Justification(
                item["justification"]["category"], item["justification"]["reason"]
            )
        statements.append(
            Statement(
                item["id"],
                item["section"],
                item["level"],
                item["class"],
                item["text"],
                justification,
                index,
            )
        )
    return Inventory(value["specCommit"], tuple(statements))


def load_inventory(suite: Path) -> Inventory:
    """Read ``inventory/statements.json`` of ``suite`` strictly and validate it against its
    schema; raise ``InventoryError`` with the findings otherwise."""
    path = suite.joinpath(*INVENTORY)
    try:
        result = read_strict(path)
    except FileNotFoundError:
        raise InventoryError(
            [_finding("", "inventory-missing", f"{INVENTORY_FILE} does not exist")]
        ) from None
    except OSError as error:
        raise InventoryError(
            [_finding("", "unreadable", f"cannot read: {error.strerror}")]
        ) from None
    findings = [_finding(p.pointer, p.rule, p.message) for p in result.problems]
    if not findings and result.value is not None:
        findings = [
            _finding(p.pointer, p.rule, p.message)
            for p in schema_problems(STATEMENTS_SCHEMA, result.value)
        ]
    if findings or result.value is None:
        raise InventoryError(findings)
    return _parse(result.value)


def _occurrences(text: str, needle: str) -> list[int]:
    found: list[int] = []
    start = text.find(needle)
    while start != -1:
        found.append(start)
        start = text.find(needle, start + 1)
    return found


def _id_findings(inventory: Inventory) -> Iterator[Finding]:
    seen: dict[str, int] = {}
    for statement in inventory.statements:
        at = f"/statements/{statement.index}/id"
        match = _ID.match(statement.id)
        if match is not None and match.group(1) != statement.section:
            yield _finding(
                at,
                "statement-id",
                f"id {quote(statement.id)} does not start with its section "
                f"{quote(statement.section)}",
            )
        if statement.id in seen:
            yield _finding(
                at,
                "statement-id",
                f"id {quote(statement.id)} is also used by /statements/{seen[statement.id]}",
            )
        else:
            seen[statement.id] = statement.index


def _locate(spec: SpecText, inventory: Inventory) -> tuple[dict[int, int], list[Finding]]:
    """The document offset of every statement whose text is found in its section (EC-5:
    statements with the same text take the occurrences in the order of their numbers)."""
    located: dict[int, int] = {}
    findings: list[Finding] = []
    groups: dict[tuple[str, str], list[Statement]] = {}
    for statement in inventory.statements:
        groups.setdefault((statement.section, statement.text), []).append(statement)
    for (number, text), members in groups.items():
        section = spec.section(number)
        if section is None:
            for statement in members:
                findings.append(
                    _finding(
                        f"/statements/{statement.index}/section",
                        "statement-section",
                        f"section {quote(number)} is not a section 1 to 15 of the spec text",
                    )
                )
            continue
        offsets = _occurrences(spec.own_text(section), text)
        for position, statement in enumerate(sorted(members, key=lambda s: (s.number, s.index))):
            if position < len(offsets):
                located[statement.index] = section.start + offsets[position]
                continue
            occurs = "is not found" if not offsets else "occurs fewer times than its statements"
            findings.append(
                _finding(
                    f"/statements/{statement.index}/text",
                    "statement-text",
                    f"the text of {statement.id} {occurs} in section {number} of the spec text",
                )
            )
    return located, findings


def _level_and_class_findings(
    spec: SpecText, inventory: Inventory, located: Mapping[int, int]
) -> Iterator[Finding]:
    rows = {row.text: row for row in spec.rows()}
    keywords = spec.keywords()
    for statement in inventory.statements:
        start = located.get(statement.index)
        if start is None:
            continue
        end = start + len(statement.text)
        at = f"/statements/{statement.index}"
        row = rows.get(statement.text) if statement.section == ROWS_SECTION else None
        if row is not None:
            expected_level: str | None = "MUST"
            expected_class: str | None = row.extension_class
        else:
            levels = [k.level for k in keywords if start <= k.start and k.end <= end]
            expected_level = strongest_level(levels)
            expected_class = EXTENSION_SECTIONS.get(statement.section)
        if expected_level is None:
            yield _finding(
                f"{at}/text",
                "statement-level",
                f"the text of {statement.id} has no uppercase BCP 14 keyword and is not a "
                f"row of the section {ROWS_SECTION} table",
            )
        elif statement.level != expected_level:
            yield _finding(
                f"{at}/level",
                "statement-level",
                f"level is {quote(statement.level)}, but the strongest keyword of the text "
                f"gives {quote(expected_level)}",
            )
        if expected_class is not None and statement.cls != expected_class:
            yield _finding(
                f"{at}/class",
                "statement-class",
                f"class is {quote(statement.cls)}, but a statement of "
                + (
                    f"the row {quote(row.case_and_scope)}"
                    if row is not None
                    else f"section {statement.section}"
                )
                + f" has class {quote(expected_class)}",
            )


def _keyword_findings(
    spec: SpecText, inventory: Inventory, located: Mapping[int, int]
) -> Iterator[Finding]:
    spans = [
        (start, start + len(inventory.statements[index].text), inventory.statements[index].id)
        for index, start in located.items()
    ]
    for keyword in spec.keywords():
        owners = sorted(
            ident for start, end, ident in spans if start <= keyword.start and keyword.end <= end
        )
        if len(owners) == 1:
            continue
        section = spec.section_of(keyword.start)
        number = "?" if section is None else section.number
        context = spec.text[max(keyword.start - 40, 0) : keyword.end + 40].replace("\n", " ")
        where = f"{keyword.keyword} in section {number} ({quote(context.strip())})"
        message = (
            f"{where} lies in no statement"
            if not owners
            else f"{where} lies in more than one statement: {', '.join(owners)}"
        )
        yield _finding("", "statement-keyword", message)


def _row_findings(spec: SpecText, inventory: Inventory) -> Iterator[Finding]:
    for row in spec.rows():
        owners = [
            s for s in inventory.statements if s.section == ROWS_SECTION and s.text == row.text
        ]
        if len(owners) == 1:
            continue
        message = (
            f"the row {quote(row.case_and_scope)} of section {ROWS_SECTION} has no statement"
            if not owners
            else f"the row {quote(row.case_and_scope)} of section {ROWS_SECTION} has "
            f"{len(owners)} statements: {', '.join(s.id for s in owners)}"
        )
        yield _finding("", "statement-row", message)


def _justification_findings(
    inventory: Inventory, named: Mapping[str, Sequence[str]]
) -> Iterator[Finding]:
    for statement in inventory.statements:
        justification = statement.justification
        if justification is None:
            continue
        at = f"/statements/{statement.index}/justification"
        reason = justification.reason.strip()
        if not reason.endswith(".") or _SENTENCE_BREAK.search(reason[:-1]):
            yield _finding(
                f"{at}/reason",
                "statement-justification",
                "reason must be one sentence ending with a full stop",
            )
        cases = named.get(statement.id, ())
        if cases:
            yield _finding(
                at,
                "statement-justification",
                f"{statement.id} is named by {', '.join(sorted(cases))}; a statement named by "
                "a case has no justification",
            )


def inventory_findings(
    suite: Path, named: Mapping[str, Sequence[str]]
) -> tuple[Inventory | None, list[Finding]]:
    """Check the inventory of ``suite`` against the vendored spec text (AC-3 to AC-6, EC-1,
    EC-2, EC-4, EC-5). ``named`` maps statement ids to the active and disputed cases that name
    them. Returns the inventory (``None`` if it could not be read) and the findings."""
    try:
        inventory = load_inventory(suite)
    except InventoryError as error:
        return None, list(error.findings)
    spec_file = "/".join(SPEC_TEXT)
    try:
        spec = read_spec_text(suite)
    except FileNotFoundError:
        return inventory, [
            _finding("", "inventory-missing", f"{spec_file} does not exist", spec_file)
        ]
    except (OSError, UnicodeDecodeError) as error:
        return inventory, [_finding("", "unreadable", f"cannot read: {error}", spec_file)]
    findings: list[Finding] = []
    commit = pinned_commit(suite)
    if commit != inventory.spec_commit:
        findings.append(
            _finding(
                "/specCommit",
                "inventory-commit",
                f"specCommit {quote(inventory.spec_commit)} differs from the commit "
                f"{quote(commit)} of vendor/off-specification/SOURCE.md",
            )
        )
    findings.extend(_id_findings(inventory))
    located, located_findings = _locate(spec, inventory)
    findings.extend(located_findings)
    findings.extend(_level_and_class_findings(spec, inventory, located))
    findings.extend(_keyword_findings(spec, inventory, located))
    findings.extend(_row_findings(spec, inventory))
    findings.extend(_justification_findings(inventory, named))
    return inventory, findings


def named_statements(cases: Sequence[Mapping[str, object] | None]) -> dict[str, list[str]]:
    """Statement id → ids of the active and disputed cases that name it."""
    named: dict[str, list[str]] = {}
    for document in cases:
        if document is None or document.get("status") not in _COUNTING:
            continue
        ident = document.get("id")
        statements = document.get("statements")
        if not isinstance(ident, str) or not isinstance(statements, list):
            continue
        for statement in statements:
            if isinstance(statement, str):
                named.setdefault(statement, []).append(ident)
    return named


def _cited(section: str, refs: object) -> bool:
    if not isinstance(refs, list):
        return False
    for ref in refs:
        cited = ref.get("section") if isinstance(ref, Mapping) else None
        if isinstance(cited, str) and (section == cited or section.startswith(cited + ".")):
            return True
    return False


def case_statement_findings(
    document: Mapping[str, object],
    inventory: Inventory,
    finding: Callable[[str, str, str], Finding],
) -> Iterator[Finding]:
    """The rules of ``statements`` of one case that the schema cannot express (AC-7): every
    id is in the inventory, and its section (or a parent section) is in ``specRefs``."""
    statements = document.get("statements")
    if not isinstance(statements, list):
        return
    known = inventory.by_id()
    for index, ident in enumerate(statements):
        if not isinstance(ident, str) or _ID.match(ident) is None:
            continue
        at = f"/statements/{index}"
        statement = known.get(ident)
        if statement is None:
            yield finding(
                at,
                "statement-unknown",
                f"{quote(ident)} is not a statement of {INVENTORY_FILE}",
            )
        elif not _cited(statement.section, document.get("specRefs")):
            yield finding(
                at,
                "statement-spec-ref",
                f"the section {statement.section} of {ident} (or a parent section) is not in "
                "specRefs",
            )
