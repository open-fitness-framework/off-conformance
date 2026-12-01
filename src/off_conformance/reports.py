"""Reports of ``off-conformance run`` (docs/adapter-protocol.md, "Reports"; PROJ-5 AC-36-AC-40).

``summary.json``, ``report-<class>.txt`` and the stdout lines contain no timestamps, durations,
temporary paths or the adapter command line, so two runs give byte-identical reports. Only
``junit.xml`` has durations (``time``). Reports are built in memory and written at the end of a
run; each file is replaced atomically.
"""

import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Sequence
from pathlib import Path

from off_conformance._version import SPEC_VERSION, TOOL_VERSION
from off_conformance.adapter import MAX_OUTPUT_BYTES
from off_conformance.jsonio import Json, format_json
from off_conformance.layout import CLASSES
from off_conformance.protocol import PROTOCOL_VERSION
from off_conformance.runner import CaseResult, Diagnostics, RunResult

SUMMARY = "summary.json"
JUNIT = "junit.xml"
DIAGNOSTICS = "cases"
DIAGNOSTIC_FILES = frozenset({"stdout.txt", "stderr.txt", "result.json", "result.jws"})

COUNTERS = (
    "passed",
    "failed",
    "harnessFailures",
    "skipped",
    "withdrawn",
    "disputedPassed",
    "disputedFailed",
)
_LABELS = {
    "passed": "passed",
    "failed": "failed",
    "harnessFailures": "harness failures",
    "skipped": "skipped",
    "withdrawn": "withdrawn",
    "disputedPassed": "disputed passed",
    "disputedFailed": "disputed failed",
}


def text_report_name(cls: str) -> str:
    """The file name of the text report of ``cls``."""
    return f"report-{cls}.txt"


def clean(text: str) -> str:
    """``text`` with control characters and unpaired surrogates written as escapes.

    Keeps every line of a text report and every XML value well-formed, whatever an adapter
    reports.
    """
    if text.isprintable():
        return text
    return "".join(
        char
        if char.isprintable() and not 0xD800 <= ord(char) <= 0xDFFF
        else char.encode("unicode_escape", "backslashreplace").decode("ascii")
        for char in text
    )


def counter(result: CaseResult) -> str:
    """The counter a case result is counted in."""
    if result.outcome == "withdrawn":
        return "withdrawn"
    if result.outcome == "skipped":
        return "skipped"
    if result.case.status == "disputed":
        return "disputedPassed" if result.outcome == "passed" else "disputedFailed"
    return {"passed": "passed", "failed": "failed"}.get(result.outcome, "harnessFailures")


def counts(results: Iterable[CaseResult]) -> dict[str, int]:
    """The counts of ``results`` in the order of ``COUNTERS``."""
    totals = dict.fromkeys(COUNTERS, 0)
    for result in results:
        totals[counter(result)] += 1
    return totals


def count_line(name: str, values: dict[str, int]) -> str:
    """``<name>: 3 passed, 0 failed, …`` (AC-40)."""
    return f"{name}: " + ", ".join(f"{values[key]} {_LABELS[key]}" for key in COUNTERS)


def stdout_lines(run: RunResult) -> list[str]:
    """One line per selected class and a total line (AC-40)."""
    lines = [
        count_line(cls, counts(result for result in run.results if result.case.cls == cls))
        for cls in run.classes
    ]
    lines.append(count_line("total", counts(run.results)))
    return lines


# ------------------------------------------------------------------ summary.json


def _case_json(result: CaseResult) -> Json:
    case = result.case
    return {
        "id": case.id,
        "class": case.cls,
        "status": case.status,
        "outcome": result.outcome,
        "messages": list(result.messages),
        "additionalCodes": list(result.additional_codes),
        "notes": list(result.notes),
        "protocolWarnings": list(result.protocol_warnings),
        "unknownMembers": list(result.unknown_members),
        "skipReason": result.skip_reason,
        "issue": case.issue if case.status == "disputed" else None,
        "replacedBy": case.replaced_by if case.status == "withdrawn" else None,
    }


def summary_json(run: RunResult) -> bytes:
    """``summary.json`` (AC-36, AC-37): no command line, no time, cases sorted by id."""
    info = run.info
    document: Json = {
        "suite": {"version": run.suite_version, "specVersion": SPEC_VERSION},
        "runner": {"version": TOOL_VERSION, "protocolVersion": PROTOCOL_VERSION},
        "adapter": {
            "info": info.result.raw,
            "protocolVersion": info.protocol_version,
            "warnings": list(info.warnings),
            "unknownMembers": list(info.unknown_members),
        },
        "totals": counts(run.results),
        "classes": {
            cls: counts(result for result in run.results if result.case.cls == cls)
            for cls in run.classes
        },
        "cases": [_case_json(result) for result in run.results],
    }
    return format_json(document)


# ------------------------------------------------------------------ text reports


def _details(result: CaseResult) -> list[str]:
    lines = []
    if result.additional_codes:
        lines.append("  additional codes: " + ", ".join(result.additional_codes))
    lines.extend(f"  note: {note}" for note in result.notes)
    lines.extend(f"  protocol warning: {warning}" for warning in result.protocol_warnings)
    lines.extend(f"  undefined member: {member}" for member in result.unknown_members)
    return lines


def _result_lines(result: CaseResult) -> list[str]:
    if result.outcome == "passed":
        return [f"PASS {result.case.id}"]
    return list(result.messages)


def text_report(run: RunResult, cls: str) -> bytes:
    """``report-<cls>.txt``: header, PASS/FAIL lines, then Disputed, Skipped, Withdrawn."""
    info = run.info
    results = [result for result in run.results if result.case.cls == cls]
    lines = [
        f"off-conformance run: {cls}",
        f"Suite: {run.suite_version} (OFF {SPEC_VERSION})",
        f"Runner: off-conformance {TOOL_VERSION}, protocol version {PROTOCOL_VERSION}",
        f"Adapter: {info.name} {info.version}, protocol version {info.protocol_version}",
    ]
    lines.extend(f"Warning: {warning}" for warning in info.warnings)
    lines.extend(
        f"Note: info member {member} is not defined by the protocol"
        for member in info.unknown_members
    )
    lines.append(count_line("Result", counts(results)))
    lines.append("")
    ran = [r for r in results if r.case.status == "active" and r.outcome not in _NOT_RUN]
    for result in ran:
        lines.extend(_result_lines(result))
        lines.extend(_details(result))
    disputed = [r for r in results if r.case.status == "disputed" and r.outcome not in _NOT_RUN]
    skipped = [r for r in results if r.outcome == "skipped"]
    withdrawn = [r for r in results if r.outcome == "withdrawn"]
    if disputed:
        lines.extend(["", "Disputed"])
        for result in disputed:
            lines.extend(_result_lines(result))
            lines.append(f"  see {result.case.issue}")
            lines.extend(_details(result))
    if skipped:
        lines.extend(["", "Skipped"])
        lines.extend(f"SKIP {r.case.id}: {r.skip_reason}" for r in skipped)
    if withdrawn:
        lines.extend(["", "Withdrawn"])
        for result in withdrawn:
            target = result.case.replaced_by
            text = f"replaced by {target}" if target else "no replacement"
            lines.append(f"WITHDRAWN {result.case.id}: {text}")
    return ("\n".join(clean(line) for line in lines) + "\n").encode("utf-8")


_NOT_RUN = ("skipped", "withdrawn")


# ------------------------------------------------------------------ junit.xml


def _time(seconds: float) -> str:
    return f"{seconds:.3f}"


def _junit_case(parent: ET.Element, result: CaseResult) -> None:
    case = result.case
    element = ET.SubElement(
        parent,
        "testcase",
        {"name": case.id, "classname": case.cls, "time": _time(result.duration)},
    )
    body = "\n".join(clean(message) for message in result.messages)
    if result.outcome == "withdrawn":
        target = case.replaced_by
        message = f"withdrawn, replaced by {target}" if target else "withdrawn"
        ET.SubElement(element, "skipped", {"message": clean(message)})
    elif result.outcome == "skipped":
        ET.SubElement(element, "skipped", {"message": clean(result.skip_reason or "")})
    elif case.status == "disputed":
        state = "passed" if result.outcome == "passed" else "failed"
        child = ET.SubElement(
            element, "skipped", {"message": clean(f"disputed: {state}, see {case.issue}")}
        )
        child.text = body or None
    elif result.outcome == "failed":
        child = ET.SubElement(
            element, "failure", {"message": clean(result.messages[0]), "type": "failed"}
        )
        child.text = body
    elif result.outcome == "harness-failure":
        child = ET.SubElement(
            element, "error", {"message": clean(result.messages[0]), "type": "harness-failure"}
        )
        child.text = body


def _junit_counts(results: Sequence[CaseResult]) -> dict[str, str]:
    return {
        "tests": str(len(results)),
        "failures": str(
            sum(1 for r in results if r.case.status == "active" and r.outcome == "failed")
        ),
        "errors": str(
            sum(1 for r in results if r.case.status == "active" and r.outcome == "harness-failure")
        ),
        "skipped": str(
            sum(1 for r in results if r.outcome in _NOT_RUN or r.case.status == "disputed")
        ),
        "time": _time(sum(r.duration for r in results)),
    }


def _junit_properties(suite: ET.Element, run: RunResult) -> None:
    info = run.info
    properties = ET.SubElement(suite, "properties")
    values = [
        ("suite.version", run.suite_version),
        ("adapter.name", info.name),
        ("adapter.version", info.version),
        ("adapter.protocolVersion", str(info.protocol_version)),
        *(("adapter.warning", warning) for warning in info.warnings),
    ]
    for name, value in values:
        ET.SubElement(properties, "property", {"name": name, "value": clean(value)})


def junit_xml(run: RunResult) -> bytes:
    """``junit.xml``: one ``testsuite`` per class, one ``testcase`` per case (AC-38)."""
    root = ET.Element("testsuites", {"name": "off-conformance", **_junit_counts(run.results)})
    for cls in run.classes:
        results = [result for result in run.results if result.case.cls == cls]
        suite = ET.SubElement(root, "testsuite", {"name": cls, **_junit_counts(results)})
        _junit_properties(suite, run)
        for result in results:
            _junit_case(suite, result)
    ET.indent(root)
    data: bytes = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    return data + b"\n"


# ------------------------------------------------------------------ writing


def _write(target: Path, data: bytes) -> None:
    descriptor, name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.")
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
        os.replace(name, target)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


def _truncated(data: bytes) -> bytes:
    return data[:MAX_OUTPUT_BYTES]


def _remove_old(report_dir: Path) -> None:
    """Remove the reports of an earlier run; other files stay (EC-5)."""
    for name in (SUMMARY, JUNIT, *(text_report_name(cls) for cls in CLASSES)):
        (report_dir / name).unlink(missing_ok=True)
    diagnostics = report_dir / DIAGNOSTICS
    if not diagnostics.is_dir() or diagnostics.is_symlink():
        return
    for entry in sorted(diagnostics.iterdir()):
        if (
            entry.is_dir()
            and not entry.is_symlink()
            and all(child.name in DIAGNOSTIC_FILES and child.is_file() for child in entry.iterdir())
        ):
            shutil.rmtree(entry)
    if not any(diagnostics.iterdir()):
        diagnostics.rmdir()


def _write_diagnostics(directory: Path, diagnostics: Diagnostics) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    _write(directory / "stdout.txt", _truncated(diagnostics.stdout))
    _write(directory / "stderr.txt", _truncated(diagnostics.stderr))
    if diagnostics.result is not None:
        _write(directory / diagnostics.result_name, diagnostics.result)


def write_reports(report_dir: Path, run: RunResult) -> None:
    """Write every report of ``run`` into ``report_dir`` (created if missing)."""
    report_dir.mkdir(parents=True, exist_ok=True)
    _remove_old(report_dir)
    for result in run.results:
        if result.diagnostics is not None:
            _write_diagnostics(report_dir / DIAGNOSTICS / result.case.id, result.diagnostics)
    for cls in run.classes:
        _write(report_dir / text_report_name(cls), text_report(run, cls))
    _write(report_dir / JUNIT, junit_xml(run))
    _write(report_dir / SUMMARY, summary_json(run))
