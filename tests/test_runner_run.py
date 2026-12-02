"""Running the suite against the fake adapter (PROJ-5 AC-4 to AC-11, EC-1 to EC-6, EC-10)."""

import hashlib
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from helpers import CASES, REQUIRES_SYMLINKS, posix_only
from off_conformance import runner as runner_module
from off_conformance.protocol import SUMMARY_SCHEMA
from off_conformance.schemas import validator
from runner_support import (
    Adapter,
    case_entry,
    clone_case,
    domain_supported,
    example_suite,
    load_summary,
    run,
    run_cli,
)

VERIFIER = CASES["core-verifier"]
TEXT_REPORTS = [f"report-{cls}.txt" for cls in CASES]


def snapshot(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_correct_adapter_passes_every_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", info=domain_supported())
    reports = tmp_path / "reports"
    outcome = run(capsys, suite, adapter, report_dir=reports)
    assert outcome.code == 0, outcome.err
    summary = load_summary(reports)
    assert [case["outcome"] for case in summary["cases"]] == ["passed"] * 4
    assert summary["totals"]["passed"] == 4
    for name in ["summary.json", "junit.xml", *TEXT_REPORTS]:
        assert (reports / name).is_file()
    assert not (reports / "cases").exists()
    assert sorted(adapter.calls) == sorted(
        [
            "info -",
            *(
                f"{command} {CASES[cls]}"
                for cls, command in (
                    ("core-evaluator", "evaluate"),
                    ("core-verifier", "verify"),
                    ("core-validator", "validate"),
                    ("core-issuer", "sign"),
                )
            ),
        ]
    )
    assert list(validator(SUMMARY_SCHEMA).iter_errors(summary)) == []


def test_fresh_checkout_runs_on_a_temporary_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5: no generated files needed; the working tree is unchanged afterwards."""
    suite = example_suite(tmp_path / "suite")
    for path in [*suite.rglob("*.jws"), *suite.rglob("TEST-ONLY-*")]:
        path.unlink()
    before = snapshot(suite)
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter", info=domain_supported()))
    assert outcome.code == 0, outcome.err
    assert snapshot(suite) == before


def test_check_finding_stops_before_the_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-6."""
    suite = example_suite(tmp_path / "suite")
    case_json = next(suite.glob(f"cases/*/{VERIFIER}/case.json"))
    case_json.write_text(case_json.read_text(encoding="utf-8").replace("Rejects", "Refuses"))
    adapter = Adapter(tmp_path / "adapter")
    outcome = run(capsys, suite, adapter)
    assert outcome.code == 2
    assert outcome.out == ""
    assert (
        f"{VERIFIER}: cases/core-verifier/{VERIFIER}/case.json#: generated-differs" in outcome.err
    )
    assert "the adapter was not called" in outcome.err
    assert adapter.calls == []


def test_adapter_arguments_are_split_without_a_shell(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-7."""
    suite = example_suite(tmp_path / "suite")
    record = tmp_path / "argv.json"
    script = (
        "import json, pathlib, sys; "
        "pathlib.Path(sys.argv[1]).write_text(json.dumps(sys.argv[2:])); sys.exit(4)"
    )
    command = (
        f"{shlex.quote(sys.executable)} -c {shlex.quote(script)} {shlex.quote(str(record))} "
        "'two words' \"double quoted\" '|' '$HOME' '*' it\\'s"
    )
    outcome = run_cli(capsys, "run", str(suite), "--adapter", command)
    assert outcome.code == 2
    argv = json.loads(record.read_text(encoding="utf-8"))
    assert argv[:7] == ["two words", "double quoted", "|", "$HOME", "*", "it's", "info"]
    assert argv[7] == "--out"
    assert "info failed: the adapter must exit 0; got exit code 4" in outcome.err


def test_every_call_gets_its_own_case_copy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-8."""
    suite = example_suite(tmp_path / "suite")
    clone_case(suite, VERIFIER, "verifier-expired-report-002")
    adapter = Adapter(tmp_path / "adapter")
    for ident in (VERIFIER, "verifier-expired-report-002"):
        adapter.case(ident, touch="adapter-wrote.txt", seen=str(tmp_path / f"{ident}.seen"))
    before = snapshot(suite)
    outcome = run(capsys, suite, adapter, "--class", "core-verifier")
    assert outcome.code == 0, outcome.err
    for ident in (VERIFIER, "verifier-expired-report-002"):
        assert (tmp_path / f"{ident}.seen").read_text(encoding="utf-8") == "False"
    assert snapshot(suite) == before


def _gone(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except FileNotFoundError:
        return True
    return stat.rsplit(")", 1)[1].split()[0] == "Z"


def test_timeout_kills_the_process_tree_and_continues(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-9."""
    suite = example_suite(tmp_path / "suite")
    child = tmp_path / "child.pid"
    adapter = Adapter(tmp_path / "adapter").case(VERIFIER, sleep=30, child=str(child))
    reports = tmp_path / "reports"
    started = time.monotonic()
    outcome = run(capsys, suite, adapter, "--timeout", "1.5", report_dir=reports)
    assert time.monotonic() - started < 20
    assert outcome.code == 1
    entry = case_entry(reports, VERIFIER)
    assert entry["outcome"] == "harness-failure"
    assert entry["messages"] == [
        f"FAIL {VERIFIER} (§8.1): harness failure: the adapter must finish within 1.5 s; "
        "got a timeout (the process tree was killed)"
    ]
    pid = int(child.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 10
    while not _gone(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert _gone(pid)
    assert case_entry(reports, CASES["core-validator"])["outcome"] == "passed"
    assert case_entry(reports, CASES["core-issuer"])["outcome"] == "passed"


def _varied(tmp_path: Path) -> tuple[Path, Adapter]:
    suite = example_suite(tmp_path / "suite")
    for number in range(2, 7):
        clone_case(suite, VERIFIER, f"verifier-expired-report-00{number}")
    clone_case(
        suite,
        CASES["core-validator"],
        "validator-profile-unknown-member-002",
        status="disputed",
        issue="https://github.com/open-fitness-framework/off-specification/issues/7",
    )
    adapter = Adapter(tmp_path / "adapter")
    adapter.case("verifier-expired-report-003", result={"accepted": True})
    adapter.case("verifier-expired-report-004", exit=3, stderr="boom")
    adapter.case("verifier-expired-report-005", output="pretty", stdout="hello")
    adapter.case("validator-profile-unknown-member-002", result={"valid": True})
    return suite, adapter


def test_jobs_do_not_change_the_reports(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-10."""
    suite, adapter = _varied(tmp_path)
    one = tmp_path / "one"
    four = tmp_path / "four"
    first = run(capsys, suite, adapter, "--jobs", "1", report_dir=one)
    second = run(capsys, suite, adapter, "--jobs", "4", report_dir=four)
    assert first.code == second.code == 1
    assert first.out == second.out
    for name in ["summary.json", *TEXT_REPORTS]:
        assert (one / name).read_bytes() == (four / name).read_bytes(), name
    assert snapshot(one / "cases") == snapshot(four / "cases")


def test_two_runs_give_identical_reports_without_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-11."""
    suite, adapter = _varied(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    run(capsys, suite, adapter, "--jobs", "3", report_dir=first)
    run(capsys, suite, adapter, "--jobs", "3", report_dir=second)
    for name in ["summary.json", *TEXT_REPORTS]:
        data = (first / name).read_bytes()
        assert data == (second / name).read_bytes(), name
        text = data.decode("utf-8")
        assert not re.search(r"\d{4}-\d\d-\d\dT\d\d:\d\d", text), name
        assert str(tmp_path) not in text
        assert "off-conformance-" not in text
        assert '"time"' not in text and "duration" not in text
        assert str(suite) not in text and "fake_adapter" not in text


def test_adapter_that_cannot_be_started(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """EC-1."""
    suite = example_suite(tmp_path / "suite")
    missing = tmp_path / "no-such-adapter"
    outcome = run_cli(capsys, "run", str(suite), "--adapter", str(missing))
    assert outcome.code == 2
    assert "adapter cannot be started" in outcome.err
    not_executable = tmp_path / "adapter.txt"
    not_executable.write_text("text", encoding="utf-8")
    outcome = run_cli(capsys, "run", str(suite), "--adapter", str(not_executable))
    assert outcome.code == 2
    assert "adapter cannot be started" in outcome.err


def test_too_large_result_is_a_harness_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """EC-2."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter").case(VERIFIER, output="large")
    reports = tmp_path / "reports"
    outcome = run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert outcome.code == 1
    [message] = case_entry(reports, VERIFIER)["messages"]
    assert "harness failure: result too large" in message
    assert not (reports / "cases" / VERIFIER / "result.json").exists()


@REQUIRES_SYMLINKS
def test_symbolic_link_result_is_never_followed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """EC-3."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter").case(VERIFIER, output="symlink")
    reports = tmp_path / "reports"
    outcome = run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert outcome.code == 1
    [message] = case_entry(reports, VERIFIER)["messages"]
    assert message.endswith(
        "harness failure: the adapter must write the result to --out as a regular file; "
        "got a symbolic link"
    )


@posix_only("SIGINT for a process group (test_runner_units covers kill_all there)")
def test_interruption_terminates_adapters_and_writes_no_reports(tmp_path: Path) -> None:
    """EC-4: Ctrl-C (SIGINT) → processes killed, no report, exit 3."""
    suite = example_suite(tmp_path / "suite")
    child = tmp_path / "child.pid"
    adapter = Adapter(tmp_path / "adapter", default={"sleep": 60, "child": str(child)})
    reports = tmp_path / "reports"
    process = subprocess.Popen(  # noqa: S603 - the CLI under test
        [
            sys.executable,
            "-m",
            "off_conformance",
            "run",
            str(suite),
            "--adapter",
            adapter.command,
            "--report-dir",
            str(reports),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.monotonic() + 30
    while not child.exists() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert child.exists()
    time.sleep(0.3)
    process.send_signal(signal.SIGINT)
    out, err = process.communicate(timeout=30)
    assert process.returncode == 3, err
    assert out == b""
    assert b"interrupted" in err
    assert not reports.exists()
    pid = int(child.read_text(encoding="utf-8"))
    deadline = time.monotonic() + 10
    while not _gone(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert _gone(pid)


def test_existing_reports_are_replaced_other_files_stay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """EC-5."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    failing = Adapter(tmp_path / "failing").case(VERIFIER, result={"accepted": True})
    assert run(capsys, suite, failing, report_dir=reports).code == 1
    assert (reports / "cases" / VERIFIER / "result.json").is_file()
    (reports / "notes.txt").write_text("mine", encoding="utf-8")
    (reports / "cases" / "keep-me").mkdir()
    (reports / "cases" / "keep-me" / "other.txt").write_text("mine", encoding="utf-8")
    passing = Adapter(tmp_path / "passing")
    assert run(capsys, suite, passing, "--class", "core-verifier", report_dir=reports).code == 0
    assert (reports / "notes.txt").read_text(encoding="utf-8") == "mine"
    assert (reports / "cases" / "keep-me" / "other.txt").is_file()
    assert not (reports / "cases" / VERIFIER).exists()
    assert not (reports / "report-core-issuer.txt").exists()
    assert (reports / "report-core-verifier.txt").is_file()
    assert [case["id"] for case in load_summary(reports)["cases"]] == [VERIFIER]
    (reports / "cases" / "keep-me" / "other.txt").unlink()
    (reports / "cases" / "keep-me").rmdir()
    assert run(capsys, suite, passing, "--class", "core-verifier", report_dir=reports).code == 0
    assert not (reports / "cases").exists()


def test_without_report_dir_nothing_is_written(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-6."""
    suite = example_suite(tmp_path / "suite")
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    adapter = Adapter(tmp_path / "adapter").case(VERIFIER, result={"accepted": True})
    outcome = run(capsys, suite, adapter)
    assert outcome.code == 1
    assert list(work.iterdir()) == []
    assert outcome.out.splitlines()[-1].startswith("total: 2 passed, 1 failed")


def test_stderr_of_a_passing_case_is_normal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """EC-10."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter").case(VERIFIER, stderr="diagnostics\n")
    reports = tmp_path / "reports"
    assert run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports).code == 0
    entry = case_entry(reports, VERIFIER)
    assert entry["outcome"] == "passed"
    assert entry["protocolWarnings"] == []
    assert not (reports / "cases").exists()


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["--jobs", "0"], "--jobs must be at least 1"),
        (["--timeout", "0"], "--timeout must be a positive number of seconds"),
        (["--timeout", "nan"], "--timeout must be a positive number of seconds"),
    ],
)
def test_usage_errors(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    suite = example_suite(tmp_path / "suite")
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"), *args)
    assert outcome.code == 2
    assert message in outcome.err
    assert outcome.out == ""


def test_usage_errors_of_adapter_suite_and_report_dir(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite = example_suite(tmp_path / "suite")
    for command, message in (
        ("", "the adapter command is empty"),
        ("'open", "No closing quotation"),
    ):
        outcome = run_cli(capsys, "run", str(suite), "--adapter", command)
        assert outcome.code == 2
        assert message in outcome.err
    outcome = run_cli(capsys, "run", str(tmp_path / "missing"), "--adapter", "x")
    assert outcome.code == 2
    assert "does not exist" in outcome.err
    for target, message in (
        (suite, "must not be the suite directory"),
        (suite / "cases" / "reports", "must not lie inside the suite's cases/"),
    ):
        outcome = run_cli(capsys, "run", str(suite), "--adapter", "x", "--report-dir", str(target))
        assert outcome.code == 2
        assert message in outcome.err
    with pytest.raises(SystemExit) as exit_info:
        run_cli(capsys, "run", str(suite))
    assert exit_info.value.code == 2


def test_internal_error_exits_3(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = example_suite(tmp_path / "suite")

    def broken(*_args: object) -> object:
        raise RuntimeError("broken")

    monkeypatch.setattr(runner_module, "load_cases", broken)
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"))
    assert outcome.code == 3
    assert "internal error: RuntimeError: broken" in outcome.err


def test_suite_version_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-37."""
    suite = example_suite(tmp_path / "suite")
    reports = tmp_path / "reports"
    adapter = Adapter(tmp_path / "adapter")
    run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert load_summary(reports)["suite"] == {"version": "dev", "specVersion": "0.3-draft"}
    (suite / "VERSION").write_text("0.3-draft.1\n", encoding="utf-8")
    run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert load_summary(reports)["suite"]["version"] == "0.3-draft.1"
    assert "Suite: 0.3-draft.1 (OFF 0.3-draft)" in (reports / "report-core-verifier.txt").read_text(
        encoding="utf-8"
    )
    (suite / "VERSION").write_text("\n", encoding="utf-8")
    run(capsys, suite, adapter, "--class", "core-verifier", report_dir=reports)
    assert load_summary(reports)["suite"]["version"] == "dev"


def test_environment_is_passed_through(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = example_suite(tmp_path / "suite")
    record = tmp_path / "env.json"
    script = (
        "import json, os, pathlib, sys; "
        "pathlib.Path(sys.argv[1]).write_text(json.dumps([os.environ.get('OFF_TEST_VALUE'), "
        "os.getcwd(), sys.argv[-1]])); sys.exit(1)"
    )
    monkeypatch.setenv("OFF_TEST_VALUE", "passed through")
    command = shlex.join([sys.executable, "-c", script, str(record)])
    assert run_cli(capsys, "run", str(suite), "--adapter", command).code == 2
    value, cwd, out = json.loads(record.read_text(encoding="utf-8"))
    assert value == "passed through"
    assert Path(out).parent == Path(cwd)
    assert os.path.basename(out) == "info.json"
