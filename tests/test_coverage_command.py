"""``off-conformance coverage`` (PROJ-12 AC-10 to AC-15, EC-3, EC-6, EC-7)."""

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from helpers import CASES, Suite
from off_conformance.cli import EXIT_FINDINGS, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE, main
from off_conformance.coverage import Gate, coverage_report, report_json, text_report
from test_statement_inventory import COMMIT, make_suite, name_statements

REPO = Path(__file__).resolve().parents[1]
EV, VE, VA, IS = "core-evaluator", "core-verifier", "core-validator", "core-issuer"
ISSUE = "https://github.com/open-fitness-framework/off-specification/issues/7"

Json = Any


def _save(suite: Suite, cls: str, change: dict[str, object]) -> None:
    case = suite.load(cls)
    case.update(change)
    suite.save(cls, case)


@pytest.fixture
def suite(tmp_path: Path) -> Suite:
    """The synthetic suite: 4.1-1 covered (active), 4.1-4 covered-disputed, 4.1-3 justified,
    4.1-2 named only by a withdrawn case (gap, EC-3), 4.5.1-1 covered by an extension statement
    (EC-6), 15.1-1 and 15.1-2 gaps. Gated: 4.1-1, 4.1-4, 15.1-1 → 2 of 3 = 66.6."""
    suite = make_suite(tmp_path)
    name_statements(suite, VE, ["4.1-4"], ["4.1"])
    _save(suite, VE, {"status": "disputed", "issue": ISSUE})
    name_statements(suite, EV, ["4.1-2"], ["4.1"])
    _save(suite, EV, {"status": "withdrawn", "withdrawnReason": "Replaced."})
    name_statements(suite, IS, ["4.5.1-1"], ["4.5.1"])
    return suite


def _statuses(report: Json) -> dict[str, str]:
    return {item["id"]: item["status"] for item in report["statements"]}


def _run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = main(["coverage", *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_statuses_and_gate(suite: Suite) -> None:
    """AC-10, EC-3, EC-6: the four statuses, withdrawn cases ignored, extensions not gated."""
    report = coverage_report(suite.root)
    statuses = {item.statement.id: item.status for item in report.statements}
    assert statuses == {
        "4.1-1": "covered",
        "4.1-2": "gap",
        "4.1-3": "justified",
        "4.1-4": "covered-disputed",
        "4.5.1-1": "covered",
        "15.1-1": "gap",
        "15.1-2": "gap",
    }
    disputed = next(item for item in report.statements if item.statement.id == "4.1-4")
    assert disputed.cases == (CASES[VE],)
    assert disputed.issues == (ISSUE,)
    assert (report.gate.accounted, report.gate.total, report.gate.text) == (2, 3, "66.6")
    assert [item.statement.id for item in report.ordered()][:3] == ["4.1-2", "15.1-1", "15.1-2"]
    assert [link.id for link in report.uncovered_cases] == []


def test_active_wins_over_disputed(suite: Suite) -> None:
    name_statements(suite, VA, ["4.1-1", "4.1-4"])
    report = coverage_report(suite.root)
    item = next(item for item in report.statements if item.statement.id == "4.1-4")
    assert (item.status, item.cases, item.issues) == ("covered", (CASES[VA],), ())


def test_text_report(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-11, EC-7: commit, counts, gate, gaps first, cases without statements; exit 0 with
    gaps and without --fail-under."""
    case = suite.load(VA)
    del case["statements"]
    suite.save(VA, case)
    code, out, err = _run(capsys, str(suite.root))
    assert (code, err) == (EXIT_OK, "")
    lines = out.splitlines()
    assert lines[1] == f"Spec text: off-specification commit {COMMIT}"
    assert lines[2] == (
        "Gate: 33.3 % of core MUST statements covered, covered-disputed or justified (1 of 3)"
    )
    assert "  core: 5 (covered 0, covered-disputed 1, justified 1, gap 3)" in lines
    assert "  E1: 1 (covered 1, covered-disputed 0, justified 0, gap 0)" in lines
    assert "  MAY: 2 (covered 0, covered-disputed 0, justified 1, gap 1)" in lines
    assert "  gap: 4" in lines
    gaps = lines.index("Gaps (4):")
    assert lines[gaps + 1].startswith("  4.1-1  §4.1  MUST  core  gap  Duplicate members MUST")
    others = lines.index("Covered and justified statements (3):")
    assert gaps < others
    assert "  4.1-3  §4.1  MAY  core  justified  editorial: A synthetic statement." in lines
    assert f"  4.1-4  §4.1  MUST  core  covered-disputed  {CASES[VE]} (issues: {ISSUE})" in lines
    assert f"  4.5.1-1  §4.5.1  MUST  E1  covered  {CASES[IS]}" in lines
    tail = lines[lines.index(next(line for line in lines if line.startswith("Cases without"))) :]
    assert tail == [
        "Cases without statements (1; they test descriptive text only; information, not a "
        "finding):",
        f"  {CASES[VA]}  §4.1",
    ]


def test_row_refs_in_cases_without_statements(suite: Suite) -> None:
    case = suite.load(VA)
    del case["statements"]
    case["specRefs"] = [{"section": "15.1", "row": "Core: No matching report"}]
    suite.save(VA, case)
    text = text_report(coverage_report(suite.root))
    assert f'  {CASES[VA]}  §15.1 "Core: No matching report"' in text


def test_report_dir_writes_json_and_text(
    suite: Suite, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-12: coverage.json is valid against its schema, coverage.txt equals stdout."""
    report_dir = tmp_path / "reports" / "coverage"
    code, out, _err = _run(capsys, str(suite.root), "--report-dir", str(report_dir))
    assert code == EXIT_OK
    assert (report_dir / "coverage.txt").read_bytes() == out.encode("utf-8")
    document = json.loads((report_dir / "coverage.json").read_bytes())
    schema = json.loads((REPO / "schema" / "coverage.schema.json").read_bytes())
    Draft202012Validator.check_schema(schema)
    assert list(Draft202012Validator(schema).iter_errors(document)) == []
    assert document["specCommit"] == COMMIT
    assert document["gate"] == {"value": 66.6, "accounted": 2, "total": 3}
    assert document["counts"]["byStatus"] == {
        "total": 7,
        "covered": 2,
        "covered-disputed": 1,
        "justified": 1,
        "gap": 3,
    }
    assert list(document["counts"]["byClass"]) == ["core", "E1", "E3"]
    assert list(document["counts"]["byLevel"]) == ["MUST", "MAY"]
    assert [item["id"] for item in document["statements"]][:3] == ["4.1-2", "15.1-1", "15.1-2"]
    disputed = next(item for item in document["statements"] if item["id"] == "4.1-4")
    assert disputed["issues"] == [ISSUE]
    justified = next(item for item in document["statements"] if item["id"] == "4.1-3")
    assert justified["justification"]["category"] == "editorial"
    assert b'"value": 66.6,' in (report_dir / "coverage.json").read_bytes()


def test_repository_report_validates(tmp_path: Path) -> None:
    """AC-12 on the repository: coverage.json of the real suite validates."""
    document = json.loads(report_json(coverage_report(REPO)))
    schema = json.loads((REPO / "schema" / "coverage.schema.json").read_bytes())
    assert list(Draft202012Validator(schema).iter_errors(document)) == []
    assert document["counts"]["total"] == 157


@pytest.mark.parametrize(
    ("threshold", "code"),
    [
        ("0", EXIT_OK),
        ("66.6", EXIT_OK),
        ("66.60", EXIT_OK),
        ("66.7", EXIT_FINDINGS),
        ("100", EXIT_FINDINGS),
    ],
)
def test_fail_under(
    suite: Suite, capsys: pytest.CaptureFixture[str], threshold: str, code: int
) -> None:
    """AC-13: exit 1 below p, 0 otherwise; the report is written in both cases."""
    result, out, err = _run(capsys, str(suite.root), "--fail-under", threshold)
    assert result == code
    assert out.startswith("off-conformance coverage")
    if code == EXIT_FINDINGS:
        assert f"gate value 66.6 is below --fail-under {threshold}" in err


@pytest.mark.parametrize("threshold", ["abc", "101", "-1", "100.1", "1e2", "", " 5", "nan"])
def test_invalid_fail_under_is_a_usage_error(
    suite: Suite, capsys: pytest.CaptureFixture[str], threshold: str
) -> None:
    """AC-13: an invalid p exits 2 and writes nothing to stdout."""
    code, out, err = _run(capsys, str(suite.root), "--fail-under", threshold)
    assert (code, out) == (EXIT_USAGE, "")
    assert "--fail-under must be a number from 0 to 100" in err


def test_usage_errors(suite: Suite, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run(capsys, str(tmp_path / "missing"))
    assert (code, out) == (EXIT_USAGE, "")
    assert "does not exist" in err
    code, out, err = _run(capsys, str(suite.root), "--report-dir", str(suite.root / "cases" / "x"))
    assert (code, out) == (EXIT_USAGE, "")
    assert "--report-dir must not lie inside the suite's cases/" in err


def test_invalid_inventory_exits_2(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    (suite.root / "inventory" / "statements.json").write_text('{"statements": []}\n')
    code, out, err = _run(capsys, str(suite.root))
    assert (code, out) == (EXIT_USAGE, "")
    assert "off-conformance coverage: error: invalid inventory: inventory: " in err
    (suite.root / "inventory" / "statements.json").unlink()
    code, out, err = _run(capsys, str(suite.root))
    assert code == EXIT_USAGE
    assert "inventory-missing" in err


def test_internal_error_exits_3(
    suite: Suite, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(_suite: Path) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("off_conformance.cli.coverage_report", boom)
    code, out, err = _run(capsys, str(suite.root))
    assert (code, out) == (EXIT_INTERNAL, "")
    assert "internal error: RuntimeError: boom" in err


def test_unreadable_and_odd_cases_are_skipped(suite: Suite) -> None:
    """coverage reads what it can; check reports broken cases."""
    suite.path(VA).write_bytes(b"{")
    case = suite.load(IS)
    case["id"] = 5
    suite.save(IS, case)
    case = suite.load(VE)
    case["class"] = 7
    case["specRefs"] = [{"section": "4.1"}, "x", {"row": "y"}]
    case["statements"] = ["4.1-4", 3]
    case["issue"] = 9
    suite.save(VE, case)
    report = coverage_report(suite.root)
    link = next(link for link in report.statements if link.statement.id == "4.1-4")
    assert (link.status, link.cases, link.issues) == ("covered-disputed", (CASES[VE],), ())
    assert report.gate.total == 3


def test_gate_arithmetic() -> None:
    """The gate value is rounded down to one decimal; 100.0 without gated statements."""
    assert Gate(2, 3).text == "66.6"
    assert Gate(1, 3).text == "33.3"
    assert Gate(0, 0).text == "100.0"
    assert Gate(0, 7).text == "0.0"
    assert Gate(117, 128).text == "91.4"
    assert not Gate(117, 128).below(Decimal("91.4"))
    assert Gate(117, 128).below(Decimal("91.5"))


def test_repository_gate_matches_setup_json() -> None:
    """AC-14 (PROJ-15 AC-11): setup.json runs coverage with --fail-under at exactly the
    reached gate value, which is 100."""
    setup = json.loads((REPO / ".factory" / "setup.json").read_bytes())
    command = setup["checks"]["coverage"]
    assert command == "uv run --locked off-conformance coverage --fail-under 100"
    assert coverage_report(REPO).gate.text == "100.0"
    run_checks = (REPO / ".github" / "scripts" / "run-checks").read_text(encoding="utf-8")
    assert "coverage)" in run_checks


def test_repository_coverage_command_exits_0() -> None:
    """AC-15: coverage on the repository exits 0 at the configured gate."""
    setup = json.loads((REPO / ".factory" / "setup.json").read_bytes())
    gate = setup["checks"]["coverage"].rsplit(" ", 1)[1]
    completed = subprocess.run(  # noqa: S603 - fixed command of this test
        [sys.executable, "-m", "off_conformance", "coverage", str(REPO), "--fail-under", gate],
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.decode("utf-8").startswith("off-conformance coverage (OFF ")


def test_docs_describe_the_command() -> None:
    doc = (REPO / "docs" / "coverage.md").read_text(encoding="utf-8")
    for term in ("covered-disputed", "--fail-under", "--report-dir", "coverage.json", "justified"):
        assert term in doc
    design = (REPO / "docs" / "design-system.md").read_text(encoding="utf-8")
    assert "coverage" in design
