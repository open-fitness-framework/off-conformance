"""The immutability check of a release against the previous release tag (PROJ-13).

Every case of the previous release still exists, and its committed files are byte-identical,
except that in ``case.json`` (and ``src/case.json``) ``statements`` may change and ``status`` may
make an allowed transition together with the members it requires or drops. New cases are free.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from off_conformance.release import gitio

CASE_FILES = ("case.json", "src/case.json")
"""The files of a case whose members are compared one by one."""

ALWAYS_ALLOWED = frozenset({"statements"})
"""Members that may change in every released case: the mapping follows the inventory."""

TRANSITIONS: Mapping[tuple[str, str], frozenset[str]] = {
    ("active", "withdrawn"): frozenset({"status", "withdrawnReason", "replacedBy"}),
    ("disputed", "active"): frozenset({"status", "issue"}),
    ("disputed", "withdrawn"): frozenset({"status", "issue", "withdrawnReason", "replacedBy"}),
}
"""The allowed status transitions and the members that may change with them."""

_MISSING = object()

CaseFiles = dict[str, bytes]
"""Path inside the case directory → bytes of every committed file of one case."""


@dataclass(frozen=True)
class Comparison:
    """The result of comparing the cases of two commits."""

    findings: tuple[str, ...]
    added: tuple[str, ...]
    transitions: tuple[tuple[str, str, str], ...] = field(default=())
    """``(case id, old status, new status)`` of every case whose status changed."""


def split_cases(files: Mapping[str, bytes]) -> dict[str, CaseFiles]:
    """Group the files under ``cases/<class>/<id>/`` by case (key ``<class>/<id>``)."""
    cases: dict[str, CaseFiles] = {}
    for path, data in files.items():
        parts = path.split("/")
        if len(parts) < 4 or parts[0] != "cases":
            continue
        cases.setdefault(f"{parts[1]}/{parts[2]}", {})["/".join(parts[3:])] = data
    return cases


def _object(data: bytes) -> dict[str, object] | None:
    try:
        value = json.loads(data)
    except (ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _status(document: Mapping[str, object]) -> str:
    value = document.get("status")
    return value if isinstance(value, str) else "?"


def compare_case_json(old: bytes, new: bytes) -> tuple[list[str], tuple[str, str] | None]:
    """The disallowed differences of one ``case.json`` as ``<member>: <what>`` texts, and the
    status transition if the status changed."""
    if old == new:
        return [], None
    before, after = _object(old), _object(new)
    if before is None or after is None:
        return ["(file): changed and not a JSON object"], None
    old_status, new_status = _status(before), _status(after)
    allowed = set(ALWAYS_ALLOWED)
    problems: list[str] = []
    transition = None
    if old_status != new_status:
        transition = (old_status, new_status)
        members = TRANSITIONS.get(transition)
        if members is None:
            problems.append(
                f"status: {old_status} → {new_status} is not an allowed transition "
                "(only active → withdrawn, disputed → active, disputed → withdrawn)"
            )
        else:
            allowed |= members
    differing = sorted(
        name
        for name in before.keys() | after.keys()
        if before.get(name, _MISSING) != after.get(name, _MISSING)
    )
    for name in differing:
        if name in allowed or (name == "status" and problems):
            continue
        if name not in before:
            problems.append(f"{name}: added")
        elif name not in after:
            problems.append(f"{name}: removed")
        else:
            problems.append(f"{name}: changed")
    if not differing:
        problems.append("(file): bytes changed (formatting or member order)")
    return problems, transition



def compare(previous: Mapping[str, CaseFiles], current: Mapping[str, CaseFiles]) -> Comparison:
    """Compare the cases of the previous release with the current ones (AC-13, AC-14)."""
    findings: list[str] = []
    transitions: list[tuple[str, str, str]] = []
    for key in sorted(previous):
        case_id = key.split("/", 1)[1]
        if key not in current:
            findings.append(f"{case_id}: the released case is missing ({key})")
            continue
        old_files, new_files = previous[key], current[key]
        changed_status: tuple[str, str] | None = None
        for name in sorted(old_files.keys() | new_files.keys()):
            if name not in new_files:
                findings.append(f"{case_id}: {name}: removed")
            elif name not in old_files:
                findings.append(f"{case_id}: {name}: added to a released case")
            elif name in CASE_FILES:
                problems, transition = compare_case_json(old_files[name], new_files[name])
                findings.extend(f"{case_id}: {name}: {problem}" for problem in problems)
                if transition is not None and name == "case.json":
                    changed_status = transition
            elif old_files[name] != new_files[name]:
                findings.append(f"{case_id}: {name}: changed")
        if changed_status is not None:
            transitions.append((case_id, *changed_status))
    added = sorted(key.split("/", 1)[1] for key in current.keys() - previous.keys())
    return Comparison(tuple(findings), tuple(added), tuple(transitions))


def check(repo: Path, previous_tag: str, rev: str) -> Comparison:
    """Compare the cases of ``previous_tag`` with those of ``rev``; reads only git history."""
    previous = split_cases(gitio.read_files(repo, previous_tag, "cases"))
    current = split_cases(gitio.read_files(repo, rev, "cases"))
    return compare(previous, current)
