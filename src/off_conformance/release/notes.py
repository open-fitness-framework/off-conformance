"""The release notes (PROJ-13): the version's ``CHANGELOG.md`` section and a generated summary."""

import json
import re
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from off_conformance._version import SPEC_VERSION
from off_conformance.coverage import CaseLink, coverage_report, read_links
from off_conformance.protocol import PROTOCOL_VERSION
from off_conformance.release.immutability import Comparison
from off_conformance.release.version import VersionError, changelog_section
from off_conformance.suite_check import CLASSES

STATUSES = ("active", "disputed", "withdrawn")
_COMMIT = re.compile(r"^\| Commit \| `(?P<commit>[0-9a-f]{7,40})` \|", re.MULTILINE)
_FAIL_UNDER = re.compile(r"--fail-under[ =](?P<value>[0-9]+(?:\.[0-9]+)?)")


def vendored_commit(suite: Path) -> str:
    """The ``off-specification`` commit named in ``vendor/off-specification/SOURCE.md``."""
    text = (suite / "vendor" / "off-specification" / "SOURCE.md").read_text(encoding="utf-8")
    match = _COMMIT.search(text)
    return match["commit"] if match else "unknown"


def gate_threshold(suite: Path) -> str:
    """The ``--fail-under`` value of the check ``coverage`` in ``.factory/setup.json``."""
    try:
        setup = json.loads((suite / ".factory" / "setup.json").read_text(encoding="utf-8"))
        command = setup["checks"]["coverage"]
    except (OSError, ValueError, KeyError, TypeError):
        return "not set"
    match = _FAIL_UNDER.search(command) if isinstance(command, str) else None
    return match["value"] if match else "not set"


def _cases_table(links: Sequence[CaseLink]) -> list[str]:
    counts = Counter((link.cls, link.status) for link in links)
    lines = ["| Class | Active | Disputed | Withdrawn | Total |", "|---|---:|---:|---:|---:|"]
    for cls in CLASSES:
        row = [counts[(cls, status)] for status in STATUSES]
        lines.append(f"| `{cls}` | {' | '.join(map(str, row))} | {sum(row)} |")
    totals = [sum(counts[(cls, status)] for cls in CLASSES) for status in STATUSES]
    lines.append(f"| **all** | {' | '.join(map(str, totals))} | {sum(totals)} |")
    return lines


def _changes(comparison: Comparison | None, previous: str | None) -> list[str]:
    if previous is None or comparison is None:
        return ["First release: there is no previous release to compare with."]
    lines = [f"Compared with {previous}:", ""]
    lines.append(
        f"- Added ({len(comparison.added)}): "
        + (", ".join(f"`{case}`" for case in comparison.added) or "none")
    )
    withdrawn = [case for case, _old, new in comparison.transitions if new == "withdrawn"]
    lines.append(
        f"- Withdrawn ({len(withdrawn)}): "
        + (", ".join(f"`{case}`" for case in withdrawn) or "none")
    )
    other = [
        f"`{case}` ({old} → {new})"
        for case, old, new in comparison.transitions
        if new != "withdrawn"
    ]
    lines.append(f"- Status changed ({len(other)}): " + (", ".join(other) or "none"))
    return lines


def summary(suite: Path, comparison: Comparison | None, previous: str | None) -> str:
    """The generated summary of the release of the suite in ``suite`` (AC-17)."""
    links = read_links(suite)
    gate = coverage_report(suite).gate
    disputed = [link for link in links if link.status == "disputed"]
    lines = [
        "## Summary",
        "",
        f"- Specification version: OFF {SPEC_VERSION}",
        f"- Vendored `off-specification` commit: `{vendored_commit(suite)}`",
        f"- Adapter protocol version: {PROTOCOL_VERSION}",
        f"- Coverage gate: `--fail-under {gate_threshold(suite)}`, reached {gate.text} % "
        f"({gate.accounted} of {gate.total} core MUST statements)",
        "",
        "### Cases per class and status",
        "",
        *_cases_table(links),
        "",
        "### Disputed cases",
        "",
    ]
    if disputed:
        lines += [f"- `{link.id}`: {link.issue}" for link in disputed]
    else:
        lines.append("None.")
    lines += ["", "### Changes since the previous release", "", *_changes(comparison, previous)]
    return "\n".join(lines) + "\n"


def release_notes(
    suite: Path, version: str, comparison: Comparison | None, previous: str | None
) -> str:
    """The ``CHANGELOG.md`` section of ``version`` followed by the generated summary."""
    section = changelog_section(
        (suite / "CHANGELOG.md").read_text(encoding="utf-8"), version
    )
    if section is None:
        raise VersionError(f"CHANGELOG.md has no section for {version}")
    return f"{section.rstrip()}\n\n{summary(suite, comparison, previous)}"
