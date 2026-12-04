"""The reports of a run (PROJ-5 AC-30, AC-36 to AC-40)."""

import contextlib
import io
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
import xmlschema

from helpers import CASES
from off_conformance._version import TOOL_VERSION
from off_conformance.cli import main
from off_conformance.protocol import SUMMARY_SCHEMA
from off_conformance.reports import clean
from off_conformance.schemas import validator
from runner_support import Adapter, clone_case, example_suite, load_summary, run

VERIFIER = CASES["core-verifier"]
VALIDATOR = CASES["core-validator"]
ISSUER = CASES["core-issuer"]
JUNIT_XSD = Path(__file__).parent / "junit.xsd"
ISSUE = "https://github.com/open-fitness-framework/off-specification/issues/3"


@pytest.fixture(scope="module")
def mixed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """A run with every outcome: passed, failed, harness failure, skipped, withdrawn, disputed."""
    root = tmp_path_factory.mktemp("reports")
    suite = example_suite(root / "suite")
    clone_case(suite, VERIFIER, "verifier-invalid-time-002")
    clone_case(suite, VERIFIER, "verifier-invalid-time-003")
    clone_case(suite, VERIFIER, "verifier-invalid-time-004", status="disputed", issue=ISSUE)
    clone_case(
        suite,
        VERIFIER,
        "verifier-invalid-time-005",
        status="withdrawn",
        withdrawnReason="superseded",
        replacedBy=VERIFIER,
    )
    adapter = Adapter(root / "adapter")
    adapter.case(
        "verifier-invalid-time-002",
        result={"accepted": False, "reasons": ["INVALID_SIGNATURE", "INVALID_VALUE\u0007"]},
    )
    adapter.case("verifier-invalid-time-003", exit=3)
    adapter.case("verifier-invalid-time-004", result={"accepted": True})
    adapter.case(VERIFIER, result={"accepted": False, "reasons": ["INVALID_TIME", "INVALID_VALUE"]})
    reports = root / "reports"
    capsys_out = _run(suite, adapter, reports)
    return reports, capsys_out


def _run(suite: Path, adapter: Adapter, reports: Path) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = main(["run", str(suite), "--adapter", adapter.command, "--report-dir", str(reports)])
    assert code == 1
    return out.getvalue()


def test_summary_validates_and_has_every_part(mixed: tuple[Path, str]) -> None:
    """AC-36."""
    reports, _out = mixed
    summary = load_summary(reports)
    assert list(validator(SUMMARY_SCHEMA).iter_errors(summary)) == []
    assert list(summary) == ["suite", "runner", "adapter", "totals", "classes", "cases"]
    assert summary["runner"]["protocolVersion"] == 1
    assert set(summary["adapter"]) == {"info", "protocolVersion", "warnings", "unknownMembers"}
    text = (reports / "summary.json").read_text(encoding="utf-8")
    assert "fake_adapter" not in text and "--config" not in text
    ids = [case["id"] for case in summary["cases"]]
    assert ids == sorted(ids)
    outcomes = {case["id"]: case["outcome"] for case in summary["cases"]}
    assert outcomes == {
        "evaluator-expired-report-001": "skipped",
        ISSUER: "passed",
        VALIDATOR: "passed",
        VERIFIER: "passed",
        "verifier-invalid-time-002": "failed",
        "verifier-invalid-time-003": "harness-failure",
        "verifier-invalid-time-004": "failed",
        "verifier-invalid-time-005": "withdrawn",
    }
    assert summary["classes"]["core-verifier"] == {
        "passed": 1,
        "failed": 1,
        "harnessFailures": 1,
        "skipped": 0,
        "withdrawn": 1,
        "disputedPassed": 0,
        "disputedFailed": 1,
    }
    assert summary["totals"]["passed"] == 3
    verifier = next(case for case in summary["cases"] if case["id"] == VERIFIER)
    assert verifier["additionalCodes"] == ["INVALID_VALUE"]


def test_failure_messages_have_the_documented_form(mixed: tuple[Path, str]) -> None:
    """AC-30."""
    reports, _out = mixed
    summary = load_summary(reports)
    failed = next(case for case in summary["cases"] if case["id"] == "verifier-invalid-time-002")
    assert failed["messages"] == [
        "FAIL verifier-invalid-time-002 (§8.1): reasons must include INVALID_TIME; "
        "got [INVALID_SIGNATURE, INVALID_VALUE\u0007] (accepted: false)",
        "FAIL verifier-invalid-time-002 (§8.1): reasons must not include INVALID_SIGNATURE; "
        "got [INVALID_SIGNATURE, INVALID_VALUE\u0007] (accepted: false)",
    ]
    for case in summary["cases"]:
        for message in case["messages"]:
            assert message.startswith(f"FAIL {case['id']} (§8.1): ")
            assert "; got " in message


def test_junit_structure_and_schema(mixed: tuple[Path, str]) -> None:
    """AC-38."""
    reports, _out = mixed
    xmlschema.XMLSchema(str(JUNIT_XSD)).validate(str(reports / "junit.xml"))
    root = ET.parse(reports / "junit.xml").getroot()  # noqa: S314 - our own report
    suites = root.findall("testsuite")
    assert [suite.get("name") for suite in suites] == list(CASES)
    verifier = next(suite for suite in suites if suite.get("name") == "core-verifier")
    assert (verifier.get("tests"), verifier.get("failures"), verifier.get("errors")) == (
        "5",
        "1",
        "1",
    )
    assert verifier.get("skipped") == "2"
    cases = {case.get("name"): case for case in verifier.findall("testcase")}
    assert all(case.get("classname") == "core-verifier" for case in cases.values())
    failure = cases["verifier-invalid-time-002"].find("failure")
    assert failure is not None
    assert failure.get("message", "").startswith("FAIL verifier-invalid-time-002 (§8.1)")
    assert "\\x07" in failure.get("message", "")
    error = cases["verifier-invalid-time-003"].find("error")
    assert error is not None and "harness failure" in error.get("message", "")
    disputed = cases["verifier-invalid-time-004"].find("skipped")
    assert disputed is not None
    assert disputed.get("message") == f"disputed: failed, see {ISSUE}"
    assert "the report must be rejected" in (disputed.text or "")
    withdrawn = cases["verifier-invalid-time-005"].find("skipped")
    assert (
        withdrawn is not None and withdrawn.get("message") == f"withdrawn, replaced by {VERIFIER}"
    )
    assert cases[VERIFIER].find("*") is None
    evaluator = next(suite for suite in suites if suite.get("name") == "core-evaluator")
    skipped = evaluator.find("testcase/skipped")
    assert skipped is not None and skipped.get("message", "").startswith("definition support")
    for case in root.iter("testcase"):
        assert float(case.get("time", "-1")) >= 0


def test_text_report(mixed: tuple[Path, str]) -> None:
    """Text report: header, PASS/FAIL lines, sections."""
    reports, _out = mixed
    text = (reports / "report-core-verifier.txt").read_text(encoding="utf-8")
    lines = text.splitlines()
    assert lines[:5] == [
        "off-conformance run: core-verifier",
        "Suite: dev (OFF 0.3-draft)",
        f"Runner: off-conformance {TOOL_VERSION}, protocol version 1",
        "Adapter: fake-adapter 1.0.0, protocol version 1",
        "Result: 1 passed, 1 failed, 1 harness failures, 0 skipped, 1 withdrawn, "
        "0 disputed passed, 1 disputed failed",
    ]
    assert f"PASS {VERIFIER}" in lines
    assert "  additional codes: INVALID_VALUE" in lines
    assert any(line.startswith("FAIL verifier-invalid-time-002 (§8.1): ") for line in lines)
    assert any(
        line.startswith("FAIL verifier-invalid-time-003 (§8.1): harness failure:") for line in lines
    )
    assert "\\x07" in text and "\x07" not in text
    disputed = lines.index("Disputed")
    withdrawn = lines.index("Withdrawn")
    assert disputed < withdrawn
    assert lines[withdrawn + 1] == f"WITHDRAWN verifier-invalid-time-005: replaced by {VERIFIER}"
    evaluator = (reports / "report-core-evaluator.txt").read_text(encoding="utf-8").splitlines()
    assert evaluator[evaluator.index("Skipped") + 1].startswith(
        "SKIP evaluator-expired-report-001: definition support: missing"
    )


def test_stdout_has_one_line_per_class_and_a_total(mixed: tuple[Path, str]) -> None:
    """AC-40."""
    _reports, out = mixed
    lines = out.splitlines()
    assert [line.split(":")[0] for line in lines] == [*CASES, "total"]
    assert lines[-1] == (
        "total: 3 passed, 1 failed, 1 harness failures, 1 skipped, 1 withdrawn, "
        "0 disputed passed, 1 disputed failed"
    )


def test_progress_goes_to_stderr(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-40."""
    suite = example_suite(tmp_path / "suite")
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"), "--class", "core-verifier")
    assert outcome.code == 0
    assert outcome.out.splitlines() == [
        "core-verifier: 1 passed, 0 failed, 0 harness failures, 0 skipped, 0 withdrawn, "
        "0 disputed passed, 0 disputed failed",
        "total: 1 passed, 0 failed, 0 harness failures, 0 skipped, 0 withdrawn, "
        "0 disputed passed, 0 disputed failed",
    ]
    assert f"off-conformance run: [1/1] {VERIFIER}: passed" in outcome.err


@pytest.mark.parametrize(
    ("text", "cleaned"),
    [("plain §", "plain §"), ("a\nb", "a\\nb"), ("bell\x07", "bell\\x07"), ("\ud800", "\\ud800")],
)
def test_clean(text: str, cleaned: str) -> None:
    assert clean(text) == cleaned
