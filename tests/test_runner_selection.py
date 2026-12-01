"""``info``, protocol versions and case selection (PROJ-5 AC-12 to AC-23, EC-7, EC-8)."""

from pathlib import Path

import pytest

from helpers import CASES
from runner_support import (
    Adapter,
    case_entry,
    clone_case,
    domain_supported,
    edit_case,
    example_suite,
    load_summary,
    run,
)

EVALUATOR = CASES["core-evaluator"]
VERIFIER = CASES["core-verifier"]
VALIDATOR = CASES["core-validator"]
ISSUER = CASES["core-issuer"]
WARNING = "adapter does not declare protocolVersion; treated as 0"
ISSUE = "https://github.com/open-fitness-framework/off-specification/issues/12"


def reports_text(reports: Path) -> str:
    return "\n".join(
        path.read_text(encoding="utf-8") for path in sorted(reports.iterdir()) if path.is_file()
    )


# ---------------------------------------------------------------- info


def test_protocol_version_1_has_no_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-12."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"), report_dir=reports)
    assert outcome.code == 0
    summary = load_summary(reports)
    assert summary["adapter"]["protocolVersion"] == 1
    assert summary["adapter"]["warnings"] == []
    assert "treated as 0" not in reports_text(reports)
    assert "Warning:" not in reports_text(reports)


def test_missing_protocol_version_is_version_0_with_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-13: like off-core today."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter", infoRemove=["protocolVersion"])
    outcome = run(capsys, suite, adapter, report_dir=reports)
    assert outcome.code == 0
    summary = load_summary(reports)
    assert summary["adapter"]["protocolVersion"] == 0
    assert summary["adapter"]["warnings"] == [WARNING]
    assert summary["totals"]["passed"] == 3
    for cls in ("core-evaluator", "core-verifier", "core-validator", "core-issuer"):
        assert f"Warning: {WARNING}" in (reports / f"report-{cls}.txt").read_text(encoding="utf-8")
    assert f'<property name="adapter.warning" value="{WARNING}" />' in (
        reports / "junit.xml"
    ).read_text(encoding="utf-8")


def test_explicit_protocol_version_0_is_accepted(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter", info={"protocolVersion": 0})
    assert run(capsys, suite, adapter, report_dir=reports).code == 0
    assert load_summary(reports)["adapter"]["protocolVersion"] == 0
    assert load_summary(reports)["adapter"]["warnings"] == []


def test_higher_protocol_version_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-14."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", info={"protocolVersion": 2})
    outcome = run(capsys, suite, adapter)
    assert outcome.code == 2
    assert outcome.out == ""
    assert "adapter declares protocolVersion 2; this runner supports protocol versions 0 to 1" in (
        outcome.err
    )
    assert adapter.calls == ["info -"]


@pytest.mark.parametrize(
    ("config", "reason"),
    [
        ({"infoBehaviour": {"exit": 1, "stderr": "broken adapter"}}, "got exit code 1"),
        ({"infoBehaviour": {"sleep": 20}}, "got a timeout"),
        ({"infoBehaviour": {"raw": "{not json"}}, "info must be strict JSON; got invalid JSON"),
        ({"infoBehaviour": {"raw": '{"a":NaN}'}}, "info must be strict JSON; got NaN"),
        ({"infoBehaviour": {"output": "none"}}, "got no output file"),
        ({"infoRemove": ["classes"]}, "info is invalid: info must match info.schema.json"),
        ({"info": {"classes": "core-verifier"}}, "info is invalid"),
        ({"info": {"protocolVersion": "1"}}, "info is invalid"),
        ({"info": {"protocolVersion": 1.5}}, "info is invalid"),
        ({"info": {"protocolVersion": -1}}, "info is invalid"),
        ({"info": {"genericSupport": "all"}}, "info is invalid"),
    ],
)
def test_unusable_info_stops_the_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], config: dict[str, object], reason: str
) -> None:
    """AC-15."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", **config)
    outcome = run(capsys, suite, adapter, "--timeout", "3")
    assert outcome.code == 2
    assert reason in outcome.err, outcome.err
    assert adapter.calls == ["info -"]


def test_info_stderr_is_shown_when_info_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", infoBehaviour={"exit": 2, "stderr": "usage: x\n"})
    outcome = run(capsys, suite, adapter)
    assert "adapter stderr:\nusage: x" in outcome.err


def test_unknown_info_members_and_classes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-16."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(
        tmp_path / "adapter",
        info={
            "vendor": {"x": 1},
            "classes": ["core-verifier", "core-teleporter"],
            "specVersion": "0.2",
            "supportedDefinitions": [
                {
                    "id": "https://d.example/x",
                    "digest": {"algorithm": "sha-256", "value": "0" * 64},
                    "note": 1,
                }
            ],
        },
        infoBehaviour={"output": "pretty", "stdout": "hi"},
    )
    outcome = run(capsys, suite, adapter, report_dir=reports)
    assert outcome.code == 0, outcome.err
    summary = load_summary(reports)
    assert summary["adapter"]["unknownMembers"] == ["/supportedDefinitions/0/note", "/vendor"]
    assert summary["adapter"]["info"]["vendor"] == {"x": 1}
    assert summary["adapter"]["warnings"] == [
        'info.specVersion is "0.2"; the suite tracks 0.3-draft',
        'info.classes: unknown class "core-teleporter" is ignored',
        "info: the result is not in JCS form (RFC 8785)",
        "info: the adapter wrote 2 bytes to stdout",
    ]
    text = (reports / "report-core-verifier.txt").read_text(encoding="utf-8")
    assert "Note: info member /vendor is not defined by the protocol" in text


# ---------------------------------------------------------------- selection


def test_only_declared_classes_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-17."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter", info={"classes": ["core-verifier"]})
    outcome = run(capsys, suite, adapter, report_dir=reports)
    assert outcome.code == 0
    assert adapter.calls == ["info -", f"verify {VERIFIER}"]
    for ident in (EVALUATOR, VALIDATOR, ISSUER):
        entry = case_entry(reports, ident)
        assert (entry["outcome"], entry["skipReason"]) == ("skipped", "class not supported")
    assert case_entry(reports, VERIFIER)["outcome"] == "passed"


def test_class_and_case_options_narrow_the_selection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-18."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter")
    outcome = run(
        capsys,
        suite,
        adapter,
        "--class",
        "core-validator",
        "--class",
        "core-issuer",
        report_dir=reports,
    )
    assert outcome.code == 0
    assert [case["id"] for case in load_summary(reports)["cases"]] == [ISSUER, VALIDATOR]
    assert sorted(load_summary(reports)["classes"]) == ["core-issuer", "core-validator"]
    assert outcome.out.splitlines()[0].startswith("core-validator: 1 passed")
    outcome = run(capsys, suite, adapter, "--case", VERIFIER, report_dir=reports)
    assert outcome.code == 0
    assert [case["id"] for case in load_summary(reports)["cases"]] == [VERIFIER]
    outcome = run(capsys, suite, adapter, "--case", VERIFIER, "--class", "core-issuer")
    assert outcome.code == 2
    assert "nothing to run" in outcome.err


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--class", "core-teleporter"], "unknown class: core-teleporter"),
        (["--case", "verifier-unknown-001"], "no such case: verifier-unknown-001"),
    ],
)
def test_unknown_class_or_case_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    """AC-18."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter")
    outcome = run(capsys, suite, adapter, *args)
    assert outcome.code == 2
    assert message in outcome.err
    assert adapter.calls == []


def test_disputed_case_is_reported_apart(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-19, EC-7."""
    suite = example_suite(tmp_path / "suite")
    clone_case(suite, VERIFIER, "verifier-expired-report-002", status="disputed", issue=ISSUE)
    clone_case(suite, VERIFIER, "verifier-expired-report-003", status="disputed", issue=ISSUE)
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter")
    adapter.case("verifier-expired-report-002", result={"accepted": True})
    adapter.case("verifier-expired-report-003", exit=9)
    outcome = run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert outcome.code == 0
    entry = case_entry(reports, "verifier-expired-report-002")
    assert (entry["status"], entry["outcome"], entry["issue"]) == ("disputed", "failed", ISSUE)
    counts = load_summary(reports)["classes"]["core-verifier"]
    assert (counts["passed"], counts["failed"], counts["disputedFailed"]) == (1, 0, 2)
    text = (reports / "report-core-verifier.txt").read_text(encoding="utf-8")
    passed, disputed = text.split("\nDisputed\n")
    assert f"PASS {VERIFIER}" in passed and "verifier-expired-report-002" not in passed
    assert "FAIL verifier-expired-report-002 (§8.1): the report must be rejected" in disputed
    assert f"  see {ISSUE}" in disputed
    junit = (reports / "junit.xml").read_text(encoding="utf-8")
    assert f'<skipped message="disputed: failed, see {ISSUE}">' in junit
    assert 'failures="0" errors="0" skipped="2"' in junit
    assert "disputed failed" in outcome.out
    assert (reports / "cases" / "verifier-expired-report-002" / "result.json").is_file()


def test_disputed_passing_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    suite = example_suite(tmp_path / "suite")
    clone_case(suite, VERIFIER, "verifier-expired-report-002")
    edit_case(suite, VERIFIER, lambda case: case.update(status="disputed", issue=ISSUE))
    reports = tmp_path / "reports"
    outcome = run(
        capsys, suite, Adapter(tmp_path / "adapter"), "--class", "core-verifier", report_dir=reports
    )
    assert outcome.code == 0
    junit = (reports / "junit.xml").read_text(encoding="utf-8")
    assert f'<skipped message="disputed: passed, see {ISSUE}" />' in junit
    assert load_summary(reports)["totals"]["disputedPassed"] == 1


def test_withdrawn_case_is_not_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-20, EC-7."""
    suite = example_suite(tmp_path / "suite")
    clone_case(suite, VERIFIER, "verifier-expired-report-002")
    for ident in ("verifier-expired-report-003", "verifier-expired-report-004"):
        clone_case(
            suite,
            VERIFIER,
            ident,
            status="withdrawn",
            withdrawnReason="superseded",
            replacedBy="verifier-expired-report-002",
        )
    clone_case(
        suite, VERIFIER, "verifier-expired-report-005", status="withdrawn", withdrawnReason="wrong"
    )
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter")
    outcome = run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert outcome.code == 0
    assert sorted(adapter.calls) == [
        "info -",
        f"verify {VERIFIER}",
        "verify verifier-expired-report-002",
    ]
    entry = case_entry(reports, "verifier-expired-report-003")
    assert (entry["outcome"], entry["replacedBy"]) == ("withdrawn", "verifier-expired-report-002")
    text = (reports / "report-core-verifier.txt").read_text(encoding="utf-8")
    assert "WITHDRAWN verifier-expired-report-003: replaced by verifier-expired-report-002" in text
    assert "WITHDRAWN verifier-expired-report-004: replaced by verifier-expired-report-002" in text
    assert "WITHDRAWN verifier-expired-report-005: no replacement" in text
    junit = (reports / "junit.xml").read_text(encoding="utf-8")
    assert '<skipped message="withdrawn, replaced by verifier-expired-report-002" />' in junit
    assert '<skipped message="withdrawn" />' in junit
    assert load_summary(reports)["totals"]["withdrawn"] == 3


def test_domain_support_is_required(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-21, EC-8."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    outcome = run(
        capsys,
        suite,
        Adapter(tmp_path / "none"),
        "--class",
        "core-evaluator",
        "--class",
        "core-verifier",
        report_dir=reports,
    )
    assert outcome.code == 0
    entry = case_entry(reports, EVALUATOR)
    assert entry["outcome"] == "skipped"
    assert entry["skipReason"].startswith(
        "definition support: missing https://definitions.example/height (sha-256:a89c1b"
    )
    assert f"SKIP {EVALUATOR}: definition support: missing" in (
        reports / "report-core-evaluator.txt"
    ).read_text(encoding="utf-8")
    other_digest = domain_supported()
    other_digest["supportedDefinitions"][0]["digest"]["value"] = "0" * 64
    run(capsys, suite, Adapter(tmp_path / "other", info=other_digest), report_dir=reports)
    assert case_entry(reports, EVALUATOR)["outcome"] == "skipped"
    run(capsys, suite, Adapter(tmp_path / "listed", info=domain_supported()), report_dir=reports)
    assert case_entry(reports, EVALUATOR)["outcome"] == "passed"


def test_case_declared_definitions_need_generic_support(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-22."""
    suite = example_suite(tmp_path / "suite")
    edit_case(suite, EVALUATOR, lambda case: case.pop("requiresDomainSupport"))
    reports = tmp_path / "reports"
    generic = Adapter(tmp_path / "generic")
    assert run(capsys, suite, generic, "--class", "core-evaluator", report_dir=reports).code == 0
    assert case_entry(reports, EVALUATOR)["outcome"] == "passed"
    none = Adapter(tmp_path / "none", info={"genericSupport": "none"})
    outcome = run(
        capsys,
        suite,
        none,
        "--class",
        "core-evaluator",
        "--class",
        "core-verifier",
        report_dir=reports,
    )
    assert outcome.code == 0
    entry = case_entry(reports, EVALUATOR)
    assert entry["outcome"] == "skipped"
    assert entry["skipReason"].startswith(
        "definition support: missing https://definitions.example/height"
    )
    listed = Adapter(tmp_path / "listed", info={"genericSupport": "none", **domain_supported()})
    assert run(capsys, suite, listed, "--class", "core-evaluator", report_dir=reports).code == 0
    assert case_entry(reports, EVALUATOR)["outcome"] == "passed"


def test_nothing_to_run_exits_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-23."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", info={"classes": ["core-evaluator"]})
    outcome = run(capsys, suite, adapter, "--class", "core-verifier")
    assert outcome.code == 2
    assert "nothing to run" in outcome.err
    assert adapter.calls == ["info -"]
    edit_case(suite, VERIFIER, lambda case: case.update(status="disputed", issue=ISSUE))
    outcome = run(capsys, suite, Adapter(tmp_path / "all"), "--class", "core-verifier")
    assert outcome.code == 2
    assert "nothing to run" in outcome.err


def test_empty_suite_has_nothing_to_run(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (tmp_path / "suite").mkdir()
    outcome = run(capsys, tmp_path / "suite", Adapter(tmp_path / "adapter"))
    assert outcome.code == 2
    assert "nothing to run" in outcome.err
