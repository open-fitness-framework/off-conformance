"""``off-conformance coverage``: the normative-statement coverage report (PROJ-12).

Reads ``inventory/statements.json`` and the ``case.json`` of every case as they are on disk and
derives the status of every statement (docs/coverage.md):

- ``covered``: at least one ``active`` case names it;
- ``covered-disputed``: only ``disputed`` cases name it (listed with their issues);
- ``justified``: no case names it and it has a justification;
- ``gap``: none of these. ``withdrawn`` cases never count.

The gate value is the share of the core ``MUST`` statements that are not ``gap``, in percent
with one decimal, rounded down.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from off_conformance._version import SPEC_VERSION, TOOL_VERSION
from off_conformance.case_rules import load_case
from off_conformance.inventory import (
    INVENTORY_FILE,
    Inventory,
    InventoryError,
    Statement,
    load_inventory,
)
from off_conformance.jsonio import Json, JsonNumber, format_json
from off_conformance.layout import find_cases
from off_conformance.spec_text import LEVELS

STATUSES = ("covered", "covered-disputed", "justified", "gap")
CLASSES = ("core", "E1", "E2", "E3", "E4", "E5")
COVERAGE_JSON = "coverage.json"
COVERAGE_TXT = "coverage.txt"


@dataclass(frozen=True)
class CaseLink:
    """What ``coverage`` reads of one case."""

    id: str
    cls: str
    status: str
    issue: str | None
    spec_refs: tuple[tuple[str, str | None], ...]
    statements: tuple[str, ...] | None


@dataclass(frozen=True)
class StatementCoverage:
    """One statement with its status and the cases (or issues) behind it."""

    statement: Statement
    status: str
    cases: tuple[str, ...]
    issues: tuple[str, ...]


@dataclass(frozen=True)
class Gate:
    """The gate value: ``accounted`` of ``total`` core MUST statements, in tenths of a percent."""

    accounted: int
    total: int

    @property
    def tenths(self) -> int:
        """The percentage times ten, rounded down (1000 when there is nothing to gate)."""
        return 1000 if self.total == 0 else (1000 * self.accounted) // self.total

    @property
    def text(self) -> str:
        """The percentage with one decimal, e.g. ``87.5``."""
        return f"{self.tenths // 10}.{self.tenths % 10}"

    def below(self, threshold: Decimal) -> bool:
        """Whether the gate value is below ``threshold`` (a percentage)."""
        return Decimal(self.tenths) / 10 < threshold


@dataclass(frozen=True)
class CoverageReport:
    """The complete coverage report."""

    spec_commit: str
    statements: tuple[StatementCoverage, ...]
    gate: Gate
    uncovered_cases: tuple[CaseLink, ...]

    def ordered(self) -> list[StatementCoverage]:
        """The gaps first, then every other statement, each in inventory order."""
        gaps = [item for item in self.statements if item.status == "gap"]
        return gaps + [item for item in self.statements if item.status != "gap"]


class CoverageError(Exception):
    """The suite cannot be reported on (no readable, valid inventory)."""


def _refs(value: object) -> tuple[tuple[str, str | None], ...]:
    refs: list[tuple[str, str | None]] = []
    if isinstance(value, list):
        for ref in value:
            if isinstance(ref, Mapping) and isinstance(ref.get("section"), str):
                row = ref.get("row")
                refs.append((ref["section"], row if isinstance(row, str) else None))
    return tuple(refs)


def read_links(suite: Path) -> list[CaseLink]:
    """Every readable case of ``suite`` with id, class, status, issue, specRefs and
    statements, sorted by id; cases whose ``case.json`` cannot be read are skipped (``check``
    reports them)."""
    case_dirs, _layout = find_cases(suite)
    links: list[CaseLink] = []
    for case in case_dirs:
        document = load_case(case).document
        if document is None:
            continue
        ident = document.get("id")
        status = document.get("status")
        if not isinstance(ident, str) or not isinstance(status, str):
            continue
        cls = document.get("class")
        issue = document.get("issue")
        statements = document.get("statements")
        named = (
            tuple(item for item in statements if isinstance(item, str))
            if isinstance(statements, list)
            else None
        )
        links.append(
            CaseLink(
                ident,
                cls if isinstance(cls, str) else case.class_dir,
                status,
                issue if isinstance(issue, str) else None,
                _refs(document.get("specRefs")),
                named,
            )
        )
    return sorted(links, key=lambda link: link.id)


def _status(statement: Statement, active: list[CaseLink], disputed: list[CaseLink]) -> str:
    if active:
        return "covered"
    if disputed:
        return "covered-disputed"
    return "justified" if statement.justification is not None else "gap"


def build_report(inventory: Inventory, links: Sequence[CaseLink]) -> CoverageReport:
    """Derive the status of every statement from the cases (AC-10, EC-3, EC-6)."""
    items: list[StatementCoverage] = []
    for statement in inventory.statements:
        naming = [link for link in links if link.statements and statement.id in link.statements]
        active = [link for link in naming if link.status == "active"]
        disputed = [link for link in naming if link.status == "disputed"]
        status = _status(statement, active, disputed)
        if status == "covered":
            cases = tuple(link.id for link in active)
            issues: tuple[str, ...] = ()
        elif status == "covered-disputed":
            cases = tuple(link.id for link in disputed)
            issues = tuple(sorted({link.issue for link in disputed if link.issue is not None}))
        else:
            cases, issues = (), ()
        items.append(StatementCoverage(statement, status, cases, issues))
    gated = [item for item in items if item.statement.gated]
    gate = Gate(sum(1 for item in gated if item.status != "gap"), len(gated))
    uncovered = tuple(
        link for link in links if link.status in ("active", "disputed") and not link.statements
    )
    return CoverageReport(inventory.spec_commit, tuple(items), gate, uncovered)


def coverage_report(suite: Path) -> CoverageReport:
    """Read the inventory and the cases of ``suite`` and build the report; raise
    ``CoverageError`` if the inventory cannot be read or is not valid against its schema."""
    try:
        inventory = load_inventory(suite)
    except InventoryError as error:
        first = error.findings[0].line() if error.findings else INVENTORY_FILE
        raise CoverageError(f"invalid inventory: {first}") from None
    return build_report(inventory, read_links(suite))


def _counts(items: Sequence[StatementCoverage]) -> dict[str, int]:
    counts = {"total": len(items)}
    for status in STATUSES:
        counts[status] = sum(1 for item in items if item.status == status)
    return counts


def _count_line(name: str, counts: Mapping[str, int]) -> str:
    parts = ", ".join(f"{status} {counts[status]}" for status in STATUSES)
    return f"  {name}: {counts['total']} ({parts})"


def _ref_text(section: str, row: str | None) -> str:
    return f"§{section}" if row is None else f'§{section} "{row}"'


def _statement_line(item: StatementCoverage) -> str:
    statement = item.statement
    head = (
        f"  {statement.id}  §{statement.section}  {statement.level}  {statement.cls}  {item.status}"
    )
    if item.status == "covered":
        return f"{head}  {', '.join(item.cases)}"
    if item.status == "covered-disputed":
        return f"{head}  {', '.join(item.cases)} (issues: {', '.join(item.issues)})"
    if item.status == "justified" and statement.justification is not None:
        justification = statement.justification
        return f"{head}  {justification.category}: {justification.reason}"
    return f"{head}  {' '.join(statement.text.split())}"


def _lines(report: CoverageReport) -> Iterator[str]:
    items = report.statements
    yield f"off-conformance coverage (OFF {SPEC_VERSION})"
    yield f"Spec text: off-specification commit {report.spec_commit}"
    yield (
        f"Gate: {report.gate.text} % of core MUST statements covered, covered-disputed or "
        f"justified ({report.gate.accounted} of {report.gate.total})"
    )
    yield ""
    yield f"Statements: {len(items)}"
    yield "By class:"
    for cls in CLASSES:
        selected = [item for item in items if item.statement.cls == cls]
        if selected:
            yield _count_line(cls, _counts(selected))
    yield "By level:"
    for level in LEVELS:
        selected = [item for item in items if item.statement.level == level]
        if selected:
            yield _count_line(level, _counts(selected))
    yield "By status:"
    counts = _counts(items)
    for status in STATUSES:
        yield f"  {status}: {counts[status]}"
    yield ""
    ordered = report.ordered()
    gaps = [item for item in ordered if item.status == "gap"]
    yield f"Gaps ({len(gaps)}):"
    yield from (_statement_line(item) for item in gaps)
    yield ""
    others = [item for item in ordered if item.status != "gap"]
    yield f"Covered and justified statements ({len(others)}):"
    yield from (_statement_line(item) for item in others)
    yield ""
    yield (
        f"Cases without statements ({len(report.uncovered_cases)}; they test descriptive "
        "text only; information, not a finding):"
    )
    for link in report.uncovered_cases:
        refs = ", ".join(_ref_text(section, row) for section, row in link.spec_refs)
        yield f"  {link.id}  {refs}"


def text_report(report: CoverageReport) -> str:
    """The text report: written to stdout and as ``coverage.txt`` (AC-11, AC-12)."""
    return "\n".join(_lines(report)) + "\n"


def _statement_json(item: StatementCoverage) -> Json:
    statement = item.statement
    document: dict[str, Json] = {
        "id": statement.id,
        "section": statement.section,
        "level": statement.level,
        "class": statement.cls,
        "status": item.status,
        "text": statement.text,
        "cases": list(item.cases),
    }
    if item.status == "covered-disputed":
        document["issues"] = list(item.issues)
    if item.status == "justified" and statement.justification is not None:
        document["justification"] = {
            "category": statement.justification.category,
            "reason": statement.justification.reason,
        }
    return document


def report_json(report: CoverageReport) -> bytes:
    """``coverage.json``, valid against ``schema/coverage.schema.json`` (AC-12)."""
    items = report.statements
    document: Json = {
        "toolVersion": TOOL_VERSION,
        "specVersion": SPEC_VERSION,
        "specCommit": report.spec_commit,
        "gate": {
            "value": JsonNumber(report.gate.text),
            "accounted": report.gate.accounted,
            "total": report.gate.total,
        },
        "counts": {
            "total": len(items),
            "byClass": {
                cls: _counts([item for item in items if item.statement.cls == cls])
                for cls in CLASSES
                if any(item.statement.cls == cls for item in items)
            },
            "byLevel": {
                level: _counts([item for item in items if item.statement.level == level])
                for level in LEVELS
                if any(item.statement.level == level for item in items)
            },
            "byStatus": _counts(items),
        },
        "statements": [_statement_json(item) for item in report.ordered()],
        "casesWithoutStatements": [
            {
                "id": link.id,
                "class": link.cls,
                "status": link.status,
                "specRefs": [
                    {"section": section} if row is None else {"section": section, "row": row}
                    for section, row in link.spec_refs
                ],
            }
            for link in report.uncovered_cases
        ],
    }
    return format_json(document)


def write_report_dir(report_dir: Path, report: CoverageReport) -> None:
    """Write ``coverage.json`` and ``coverage.txt`` into ``report_dir`` (created if missing)."""
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / COVERAGE_JSON).write_bytes(report_json(report))
    (report_dir / COVERAGE_TXT).write_bytes(text_report(report).encode("utf-8"))
