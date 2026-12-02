"""Harness failures, protocol warnings, undefined members, diagnostics (PROJ-5 AC-31-35, AC-39)."""

from pathlib import Path
from typing import Any

import pytest

from helpers import CASES, posix_only
from runner_support import Adapter, case_entry, domain_supported, example_suite, run, run_cli

EVALUATOR = CASES["core-evaluator"]
VERIFIER = CASES["core-verifier"]
VALIDATOR = CASES["core-validator"]
ISSUER = CASES["core-issuer"]


def run_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], ident: str, **behaviour: Any
) -> tuple[int, dict[str, Any], Path]:
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter").case(ident, **behaviour)
    reports = tmp_path / "reports"
    outcome = run(capsys, suite, adapter, "--case", ident, report_dir=reports)
    return outcome.code, case_entry(reports, ident), reports


@pytest.mark.parametrize(
    ("ident", "behaviour", "reason"),
    [
        (VERIFIER, {"exit": 2}, "the adapter must exit 0; got exit code 2"),
        (VERIFIER, {"exit": -9 % 256}, "the adapter must exit 0; got exit code 247"),
        (
            VERIFIER,
            {"output": "none"},
            "the adapter must write the result to --out; got no output file",
        ),
        (
            VERIFIER,
            {"raw": '{"accepted":false,"accepted":false,"reasons":["EXPIRED"]}'},
            'the result must be strict JSON; got member "accepted" appears more than once '
            "at /accepted",
        ),
        (
            VERIFIER,
            {"raw": '{"accepted":NaN}'},
            "the result must be strict JSON; got NaN is not a JSON number",
        ),
        (
            VERIFIER,
            {"raw": "﻿{}"},
            "the result must be strict JSON; got starts with a byte order mark",
        ),
        (VERIFIER, {"raw": '{"a":"\\ud800"}'}, "the result must have a JCS form (RFC 8785)"),
        (
            VERIFIER,
            {"remove": ["accepted"]},
            "the result must match verify-result.schema.json (a missing or mistyped protocol "
            "member); got /: 'accepted' is a required property",
        ),
        (
            VERIFIER,
            {"remove": ["reasons"]},
            "the result must match verify-result.schema.json (a missing or mistyped protocol "
            "member); got /: 'reasons' is a required property",
        ),
        (
            VERIFIER,
            {"set": {"accepted": "false"}},
            "the result must match verify-result.schema.json (a missing or mistyped protocol "
            "member); got /accepted: 'false' is not of type 'boolean'",
        ),
        (
            VALIDATOR,
            {"set": {"errors": [{"pointer": "/x"}]}},
            "the result must match validate-result.schema.json (a missing or mistyped protocol "
            "member); got /errors/0: 'code' is a required property",
        ),
        (VERIFIER, {"raw": "[]"}, "the result must match verify-result.schema.json"),
    ],
)
def test_harness_failures(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    ident: str,
    behaviour: dict[str, Any],
    reason: str,
) -> None:
    """AC-31: named reason, counts as a failure, exit 1."""
    code, entry, _reports = run_one(tmp_path, capsys, ident, **behaviour)
    assert code == 1
    assert entry["outcome"] == "harness-failure"
    [message] = entry["messages"]
    section = "8.1" if ident == VERIFIER else "4.1"
    assert message.startswith(f"FAIL {ident} (§{section}): harness failure: {reason}"), message


@posix_only("signals that end a process, and no shell scripts")
def test_signal_is_a_harness_failure(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    suite = example_suite(tmp_path / "suite")
    script = tmp_path / "kill-self.sh"
    script.write_text(
        '#!/bin/sh\nif [ "$1" = info ]; then exec "$0.real" "$@"; fi\nkill -TERM $$\n',
        encoding="utf-8",
    )
    adapter = Adapter(tmp_path / "adapter")
    real = Path(str(script) + ".real")
    real.write_text(f'#!/bin/sh\nexec {adapter.command} "$@"\n', encoding="utf-8")
    script.chmod(0o755)
    real.chmod(0o755)
    reports = tmp_path / "reports"
    outcome = run_cli(
        capsys,
        "run",
        str(suite),
        "--adapter",
        str(script),
        "--case",
        VERIFIER,
        "--report-dir",
        str(reports),
    )
    assert outcome.code == 1, outcome.err
    [message] = case_entry(reports, VERIFIER)["messages"]
    assert message.endswith("the adapter must exit 0; got termination by signal 15")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"remove": ["limitations"]}, "'limitations' is a required property"),
        ({"set": {"result": 1}}, "/result: 1 is not of type 'string', 'null'"),
        ({"set": {"requirementResults": [{"id": "x"}]}}, "/requirementResults/0"),
        ({"set": {"request": {"id": "x"}}}, "/request: 'digest' is a required property"),
        ({"set": {"errors": [{"code": "INVALID_REQUEST"}]}}, "/errors/0: 'message'"),
    ],
)
def test_decision_failing_the_minimal_schema(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], change: dict[str, Any], reason: str
) -> None:
    """AC-32."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", info=domain_supported()).case(EVALUATOR, **change)
    reports = tmp_path / "reports"
    assert run(capsys, suite, adapter, "--case", EVALUATOR, report_dir=reports).code == 1
    entry = case_entry(reports, EVALUATOR)
    assert entry["outcome"] == "harness-failure"
    assert "fitness-decision.schema.json" in entry["messages"][0]
    assert reason in entry["messages"][0]


def test_malformed_jws_fails_the_case(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-33."""
    code, entry, reports = run_one(tmp_path, capsys, ISSUER, raw="not a jws")
    assert code == 1
    assert entry["outcome"] == "failed"
    assert entry["messages"] == [
        f"FAIL {ISSUER} (§8.1): the JWS must have three segments (§8.1); got 1 segments"
    ]
    assert (reports / "cases" / ISSUER / "result.jws").read_bytes() == b"not a jws"


def test_non_jcs_result_and_stdout_are_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-34."""
    code, entry, reports = run_one(tmp_path, capsys, VERIFIER, output="pretty", stdout="hello\n")
    assert code == 0
    assert entry["outcome"] == "passed"
    assert entry["protocolWarnings"] == [
        "the adapter wrote 6 bytes to stdout",
        "the result is not in JCS form (RFC 8785)",
    ]
    text = (reports / "report-core-verifier.txt").read_text(encoding="utf-8")
    assert "  protocol warning: the result is not in JCS form (RFC 8785)" in text


def test_undefined_members_are_listed(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-35."""
    code, entry, reports = run_one(
        tmp_path,
        capsys,
        VALIDATOR,
        set={
            "x-vendor": True,
            "errors": [
                {"code": "INVALID_PROFILE", "pointer": "/unexpected", "detail": "d", "hint": "h"}
            ],
        },
    )
    assert code == 0
    assert entry["outcome"] == "passed"
    assert entry["unknownMembers"] == ["/errors/0/hint", "/x-vendor"]
    text = (reports / "report-core-validator.txt").read_text(encoding="utf-8")
    assert "  undefined member: /x-vendor" in text


def test_undefined_decision_members_are_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter", info=domain_supported()).case(
        EVALUATOR,
        set={"extra": 1, "evaluator": {"id": "https://e.example", "version": "1", "build": "7"}},
    )
    reports = tmp_path / "reports"
    assert run(capsys, suite, adapter, "--case", EVALUATOR, report_dir=reports).code == 0
    assert case_entry(reports, EVALUATOR)["unknownMembers"] == ["/evaluator/build", "/extra"]


def test_diagnostics_of_failed_cases(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-39: result file, stdout and stderr truncated to 64 KiB."""
    code, entry, reports = run_one(
        tmp_path,
        capsys,
        VERIFIER,
        result={"accepted": True},
        stdout="out",
        stderrBytes=70 * 1024,
    )
    assert code == 1
    assert entry["outcome"] == "failed"
    directory = reports / "cases" / VERIFIER
    assert (directory / "result.json").read_bytes() == b'{"accepted":true}'
    assert (directory / "stdout.txt").read_bytes() == b"out"
    assert (directory / "stderr.txt").read_bytes() == b"x" * 64 * 1024
    assert sorted(path.name for path in directory.iterdir()) == [
        "result.json",
        "stderr.txt",
        "stdout.txt",
    ]


def test_diagnostics_of_harness_failures(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _entry, reports = run_one(tmp_path, capsys, VERIFIER, exit=3, stderr="crash")
    assert code == 1
    directory = reports / "cases" / VERIFIER
    assert (directory / "stderr.txt").read_bytes() == b"crash"
    assert (directory / "result.json").is_file()
    code, _entry, reports = run_one(tmp_path / "second", capsys, VERIFIER, output="none")
    assert sorted(path.name for path in (reports / "cases" / VERIFIER).iterdir()) == [
        "stderr.txt",
        "stdout.txt",
    ]
