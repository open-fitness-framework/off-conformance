"""``off-conformance check``: validate the suite itself (docs/case-format.md, "Check").

Walks ``cases/<class>/<id>/``, applies the layout rules, the rules of every case and the
suite-wide rules (duplicate ids, ``replacedBy`` targets), and returns every finding sorted.
"""

import os
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from off_conformance.case_rules import CASE_FILE, CaseDir, LoadedCase, check_case, load_case
from off_conformance.findings import Finding, quote, sorted_findings

CLASSES = ("core-evaluator", "core-verifier", "core-validator", "core-issuer")
"""The case classes, in the order of the summary."""


class UnknownCaseError(Exception):
    """``--case`` named a case directory that does not exist."""

    def __init__(self, names: Sequence[str]) -> None:
        super().__init__(", ".join(names))
        self.names = tuple(names)


@dataclass(frozen=True)
class CheckResult:
    """The outcome of ``check``: sorted findings and the number of checked cases per class."""

    findings: tuple[Finding, ...]
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """The number of checked cases."""
        return sum(self.counts.values())


def _entries(directory: Path) -> list[str]:
    """Visible entries of ``directory``, sorted; hidden entries are ignored (EC-8)."""
    return sorted(name for name in os.listdir(directory) if not name.startswith("."))


def _layout(suite: Path) -> tuple[list[CaseDir], list[Finding]]:
    cases_dir = suite / "cases"
    if not cases_dir.is_dir():
        return [], []
    try:
        names = _entries(cases_dir)
    except OSError as error:
        return [], [Finding("cases", "cases", "", "unreadable", f"cannot list: {error.strerror}")]
    found: list[CaseDir] = []
    findings: list[Finding] = []
    expected = ", ".join(CLASSES)
    for name in names:
        path = cases_dir / name
        if name not in CLASSES or not path.is_dir():
            findings.append(
                Finding(
                    name,
                    f"cases/{name}",
                    "",
                    "layout-class-directory",
                    f"{quote(name)} is not a class directory (expected one of {expected})",
                )
            )
            continue
        try:
            children = _entries(path)
        except OSError as error:
            findings.append(
                Finding(name, f"cases/{name}", "", "unreadable", f"cannot list: {error.strerror}")
            )
            continue
        for child in children:
            if (path / child).is_dir():
                found.append(CaseDir(name, child, path / child))
            else:
                findings.append(
                    Finding(
                        child,
                        f"cases/{name}/{child}",
                        "",
                        "layout-stray-file",
                        "a class directory may contain only case directories",
                    )
                )
    return found, findings


def _suite_findings(loaded: LoadedCase, every: Sequence[LoadedCase]) -> Iterator[Finding]:
    """Duplicate ids and ``replacedBy`` targets (AC-16, AC-21)."""
    case = loaded.case
    ident = loaded.member("id")
    if isinstance(ident, str):
        for other in every:
            if other is not loaded and other.member("id") == ident:
                yield case.finding(
                    CASE_FILE,
                    "/id",
                    "id-duplicate",
                    f"id {quote(ident)} is also used by {other.case.file(CASE_FILE)}",
                )
    target = loaded.member("replacedBy")
    if not isinstance(target, str):
        return
    if target == ident:
        yield case.finding(
            CASE_FILE, "/replacedBy", "replaced-by-target", "replacedBy names the case itself"
        )
        return
    targets = [other for other in every if other.member("id") == target]
    if not targets:
        yield case.finding(
            CASE_FILE,
            "/replacedBy",
            "replaced-by-target",
            f"replacedBy names {quote(target)}, which is not a case of the suite",
        )
        return
    cls = loaded.member("class")
    if not isinstance(cls, str):
        cls = case.class_dir
    for other in targets:
        other_cls = other.member("class")
        if not isinstance(other_cls, str):
            other_cls = other.case.class_dir
        if other_cls != cls:
            yield case.finding(
                CASE_FILE,
                "/replacedBy",
                "replaced-by-target",
                f"replacedBy names {quote(target)} of class {quote(other_cls)}, "
                f"not of class {quote(cls)}",
            )


def check_suite(suite: Path, selected: Sequence[str] = ()) -> CheckResult:
    """Check the suite in ``suite``; with ``selected``, only those case directories.

    Raises ``UnknownCaseError`` if a selected case directory does not exist.
    """
    case_dirs, layout_findings = _layout(suite)
    if selected:
        unknown = sorted(set(selected) - {case.name for case in case_dirs})
        if unknown:
            raise UnknownCaseError(unknown)
    loaded = [load_case(case) for case in case_dirs]
    checked = [item for item in loaded if not selected or item.case.name in selected]
    findings: list[Finding] = [] if selected else list(layout_findings)
    for item in checked:
        findings.extend(check_case(item))
        findings.extend(_suite_findings(item, loaded))
    counts = dict.fromkeys(CLASSES, 0)
    for item in checked:
        counts[item.case.class_dir] += 1
    return CheckResult(sorted_findings(findings), counts)
