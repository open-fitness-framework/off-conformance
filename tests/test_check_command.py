"""Behaviour of ``off-conformance check`` (PROJ-3 AC-4 to AC-11, EC-10)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from helpers import CASES, Suite, posix_only
from off_conformance import cli, schemas
from off_conformance.cli import EXIT_FINDINGS, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE, main
from off_conformance.generator import generate_suite

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def suite(tmp_path: Path) -> Suite:
    return Suite.create(tmp_path / "suite")


def test_valid_suite_reports_cases_per_class(
    suite: Suite, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4."""
    assert main(["check", str(suite.root)]) == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out == (
        "core-evaluator: 1 case\n"
        "core-verifier: 1 case\n"
        "core-validator: 1 case\n"
        "core-issuer: 1 case\n"
        "4 cases checked, no findings\n"
    )
    assert captured.err == ""


@pytest.mark.parametrize("make_cases", [False, True], ids=["missing", "empty"])
def test_missing_or_empty_cases_directory(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], make_cases: bool
) -> None:
    """AC-5."""
    if make_cases:
        (tmp_path / "cases").mkdir()
    assert main(["check", str(tmp_path)]) == EXIT_OK
    assert "0 cases checked, no findings" in capsys.readouterr().out


def test_default_is_the_current_directory(
    suite: Suite, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-6."""
    monkeypatch.chdir(suite.root)
    assert main(["check"]) == EXIT_OK
    assert "4 cases checked" in capsys.readouterr().out


def _break_several(suite: Suite) -> None:
    for cls in CASES:
        document = suite.load(cls, "src/case.json")
        document["status"] = "draft"
        document["extra"] = True
        suite.save(cls, document, "src/case.json")
    assert not generate_suite(suite.root).errors
    (suite.root / "cases" / "core-unknown").mkdir()


def test_every_finding_is_reported_sorted(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-7."""
    _break_several(suite)
    assert main(["check", str(suite.root)]) == EXIT_FINDINGS
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert len(lines) == 2 * len(CASES) + 1
    for line in lines:
        _case_id, file_pointer, rule, message = line.split(": ", 3)
        assert "#" in file_pointer
        assert rule and message
    assert lines[0].startswith("core-unknown: cases/core-unknown#: layout-class-directory: ")
    assert lines[1] == (
        "evaluator-expired-report-001: "
        "cases/core-evaluator/evaluator-expired-report-001/case.json#/extra: "
        'unknown-member: member "extra" is not defined by the case format'
    )
    assert lines[2].endswith(
        '#/status: status-value: "draft" is not one of "active", "disputed", "withdrawn"'
    )
    assert "9 findings (4 cases checked)" in captured.err


def test_pointers_sort_array_indices_numerically(suite: Suite) -> None:
    document = suite.load("core-verifier")
    document["expected"]["reasons"]["mustInclude"] = ["X"] * 11
    suite.save("core-verifier", document)
    pointers = [f.pointer for f in suite.findings() if f.rule == "code-unknown"]
    assert pointers == [f"/expected/reasons/mustInclude/{index}" for index in range(11)]


def test_output_is_byte_identical(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-8."""
    _break_several(suite)
    main(["check", str(suite.root)])
    first = capsys.readouterr()
    main(["check", str(suite.root)])
    second = capsys.readouterr()
    assert first.out == second.out
    assert first.err == second.err


def test_case_option_limits_the_check(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-9."""
    _break_several(suite)
    verifier = CASES["core-verifier"]
    validator = CASES["core-validator"]
    assert main(["check", str(suite.root), "--case", verifier, "--case", validator]) == 1
    case_ids = {line.split(":")[0] for line in capsys.readouterr().out.splitlines()}
    assert case_ids == {verifier, validator}


def test_case_option_with_a_valid_case(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    _break_several(suite)
    document = suite.load("core-issuer", "src/case.json")
    del document["extra"]
    document["status"] = "active"
    suite.save("core-issuer", document, "src/case.json")
    assert not generate_suite(suite.root).errors
    assert main(["check", str(suite.root), "--case", CASES["core-issuer"]]) == EXIT_OK
    out = capsys.readouterr().out
    assert "core-issuer: 1 case\n" in out
    assert "1 case checked, no findings" in out


def test_case_option_keeps_suite_wide_rules(suite: Suite) -> None:
    """AC-9: duplicate ids and replacedBy consider the cases that are not selected."""
    verifier = CASES["core-verifier"]
    document = suite.load("core-verifier")
    document.update(status="withdrawn", withdrawnReason="x", replacedBy=CASES["core-evaluator"])
    suite.save("core-verifier", document)
    issuer = suite.load("core-issuer")
    issuer["id"] = verifier
    suite.save("core-issuer", issuer)
    rules = {(f.case_id, f.rule) for f in suite.findings(verifier)}
    assert (verifier, "replaced-by-target") in rules
    assert (verifier, "id-duplicate") in rules
    assert all(case_id == verifier for case_id, _ in rules)


def test_unknown_case_is_a_usage_error(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-9."""
    assert main(["check", str(suite.root), "--case", "verifier-missing-001"]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no such case: verifier-missing-001" in captured.err


def test_missing_suite_directory_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-10."""
    assert main(["check", str(tmp_path / "missing")]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("usage: off-conformance check")
    assert "does not exist" in captured.err


def test_unknown_option_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    """AC-10."""
    with pytest.raises(SystemExit) as exit_info:
        main(["check", "--unknown"])
    assert exit_info.value.code == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "usage:" in captured.err


def test_internal_error_exits_3_without_findings(
    suite: Suite, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-10."""

    def broken(*args: object) -> object:
        raise KeyError("boom")

    monkeypatch.setattr(cli, "check_suite", broken)
    assert main(["check", str(suite.root)]) == EXIT_INTERNAL
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "internal error: KeyError" in captured.err
    assert "did not complete" in captured.err


def test_missing_schema_is_an_internal_error(
    suite: Suite,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schemas.validator.cache_clear()
    monkeypatch.setattr(schemas, "SCHEMA_DIR", tmp_path / "no-schemas")
    try:
        assert main(["check", str(suite.root)]) == EXIT_INTERNAL
    finally:
        schemas.validator.cache_clear()
    assert "schema" in capsys.readouterr().err


@posix_only("file names with a newline")
def test_non_ascii_names_are_escaped(suite: Suite, capsys: pytest.CaptureFixture[str]) -> None:
    (suite.root / "cases" / "core-verifier" / "nötes\n.txt").write_text("x")
    assert main(["check", str(suite.root)]) == EXIT_FINDINGS
    out = capsys.readouterr().out
    assert out.isascii()
    assert "n\\xf6tes\\n.txt" in out
    assert len(out.splitlines()) == 1


def test_setup_json_has_the_cases_check() -> None:
    """AC-11."""
    setup = json.loads((REPO / ".factory" / "setup.json").read_text())
    assert "off-conformance check" in setup["checks"]["cases"]


def test_repository_passes_check() -> None:
    """AC-11: the check is green on the repository itself."""
    result = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "off_conformance", "check", str(REPO)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == EXIT_OK, result.stdout + result.stderr
    assert "no findings" in result.stdout
