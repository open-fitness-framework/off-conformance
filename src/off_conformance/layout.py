"""The layout of a suite: ``cases/<class>/<id>/`` (docs/case-format.md, "Directory layout")."""

import os
from collections.abc import Sequence
from pathlib import Path

from off_conformance.case_rules import CaseDir
from off_conformance.findings import Finding, quote

CLASSES = ("core-evaluator", "core-verifier", "core-validator", "core-issuer")
"""The case classes, in the order of the summaries."""


class UnknownCaseError(Exception):
    """``--case`` named a case directory that does not exist."""

    def __init__(self, names: Sequence[str]) -> None:
        super().__init__(", ".join(names))
        self.names = tuple(names)


def _entries(directory: Path) -> list[str]:
    """Visible entries of ``directory``, sorted; hidden entries are ignored (PROJ-3 EC-8)."""
    return sorted(name for name in os.listdir(directory) if not name.startswith("."))


def find_cases(suite: Path) -> tuple[list[CaseDir], list[Finding]]:
    """The case directories of ``suite`` and the layout findings (PROJ-3 AC-15)."""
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


def select_cases(case_dirs: Sequence[CaseDir], selected: Sequence[str]) -> list[CaseDir]:
    """The case directories named in ``selected`` (all if empty).

    Raises ``UnknownCaseError`` if a selected name is not a case directory.
    """
    if not selected:
        return list(case_dirs)
    unknown = sorted(set(selected) - {case.name for case in case_dirs})
    if unknown:
        raise UnknownCaseError(unknown)
    return [case for case in case_dirs if case.name in selected]
