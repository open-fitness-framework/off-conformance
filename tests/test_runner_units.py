"""Unit tests of the runner's parts: processes, result files, interruption, write failures."""

import errno
import json
import os
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from helpers import CASES, posix_only
from off_conformance import protocol
from off_conformance.adapter import (
    InterruptedRunError,
    ProcessTracker,
    run_adapter,
    split_command,
)
from off_conformance.compare import compare_issuer
from off_conformance.protocol import HarnessFailure, parse_result, plain, read_result
from off_conformance.runner import Runner
from off_conformance.selection import Case
from runner_support import Adapter, example_suite, run, run_cli

VERIFIER = CASES["core-verifier"]


class OsProxy:
    """The ``os`` module with some functions replaced, for one module under test."""

    def __init__(self, **replaced: Callable[..., object]) -> None:
        self._replaced = replaced

    def __getattr__(self, name: str) -> object:
        return self._replaced.get(name) or getattr(os, name)


def test_split_command() -> None:
    """AC-7: POSIX rules, nothing interpreted."""
    assert split_command("a 'b c' \"d e\" f\\ g $X | *") == [
        "a",
        "b c",
        "d e",
        "f g",
        "$X",
        "|",
        "*",
    ]
    with pytest.raises(ValueError, match="empty"):
        split_command("   ")


def test_no_process_starts_after_an_interruption(tmp_path: Path) -> None:
    """EC-4."""
    tracker = ProcessTracker()
    tracker.kill_all()
    with pytest.raises(InterruptedRunError):
        run_adapter([sys.executable, "-c", "pass"], tmp_path, tmp_path, 10, tracker)


def test_interruption_kills_a_running_process(tmp_path: Path) -> None:
    """EC-4."""
    tracker = ProcessTracker()
    timer = threading.Timer(0.5, tracker.kill_all)
    timer.start()
    started = time.monotonic()
    with pytest.raises(InterruptedRunError):
        run_adapter(
            [sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, tmp_path, 60, tracker
        )
    assert time.monotonic() - started < 15
    assert tracker.interrupted


def test_output_is_truncated(tmp_path: Path) -> None:
    call = run_adapter(
        [sys.executable, "-c", "import sys; sys.stdout.write('y' * 70000)"],
        tmp_path,
        tmp_path,
        30,
        ProcessTracker(),
    )
    assert call.exit_code == 0
    assert call.stdout.size == 70000
    assert len(call.stdout.data) == 64 * 1024


def test_result_that_is_not_a_regular_file(tmp_path: Path) -> None:
    (tmp_path / "out").mkdir()
    with pytest.raises(HarnessFailure, match="got another kind of file"):
        read_result(tmp_path / "out")


def test_result_that_cannot_be_opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "result.json"
    target.write_text("{}", encoding="utf-8")

    def fail(error: int) -> None:
        def raising(*_args: object) -> int:
            raise OSError(error, os.strerror(error))

        monkeypatch.setattr("off_conformance.protocol.os", OsProxy(open=raising))

    fail(errno.ELOOP)
    with pytest.raises(HarnessFailure, match="got a symbolic link"):
        read_result(target)
    fail(errno.EACCES)
    with pytest.raises(HarnessFailure, match="got an unreadable file"):
        read_result(target)


def test_plain_numbers() -> None:
    parsed = parse_result(b'{"a":1,"b":1.5,"c":-0,"d":1e2}')
    assert parsed.value == {"a": 1, "b": 1.5, "c": 0, "d": 100.0}
    assert plain([parsed.raw]) == [parsed.value]
    assert parsed.warnings == (protocol.NOT_JCS,)


def test_protocol_version_must_be_an_integer_literal(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-15: 1.0 is a number, but not an integer protocol version."""
    suite = example_suite(tmp_path / "suite")
    info = {
        "classes": ["core-verifier"],
        "extensions": [],
        "genericSupport": "none",
        "name": "x",
        "protocolVersion": 1.0,
        "specVersion": "0.3-draft",
        "supportedDefinitions": [],
        "version": "1",
    }
    raw = json.dumps(info, separators=(",", ":"), sort_keys=True)
    adapter = Adapter(tmp_path / "adapter", infoBehaviour={"raw": raw})
    outcome = run(capsys, suite, adapter)
    assert outcome.code == 2
    assert "protocolVersion must be an integer; got 1.0" in outcome.err


def test_issuer_case_without_index_entry_is_an_internal_problem(tmp_path: Path) -> None:
    suite = example_suite(tmp_path / "suite")
    path = next(suite.glob("cases/core-issuer/*"))
    document = json.loads((path / "case.json").read_bytes())
    document["expected"]["payload"]["id"] = "https://x.example/unknown"
    case = Case(document["id"], "core-issuer", "active", path, document)
    jws = b"e30.e30.AAAA"
    with pytest.raises(LookupError, match="no index entry"):
        compare_issuer(case, jws)


@posix_only("shell scripts to run as an adapter")
def test_adapter_vanishing_after_info(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A case whose adapter cannot be started is a harness failure."""
    suite = example_suite(tmp_path / "suite")
    adapter = Adapter(tmp_path / "adapter")
    script = tmp_path / "adapter.sh"
    script.write_text(f'#!/bin/sh\n{adapter.command} "$@"\nrm -f "$0"\n', encoding="utf-8")
    script.chmod(0o755)
    reports_dir = tmp_path / "reports"
    outcome = run_cli(
        capsys,
        "run",
        str(suite),
        "--adapter",
        str(script),
        "--class",
        "core-verifier",
        "--report-dir",
        str(reports_dir),
    )
    assert outcome.code == 1
    summary = json.loads((reports_dir / "summary.json").read_bytes())
    [message] = summary["cases"][0]["messages"]
    assert "harness failure: adapter cannot be started" in message


def test_keyboard_interrupt_in_the_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-4: exit 3, no reports."""
    suite = example_suite(tmp_path / "suite")

    def interrupted(self: Runner) -> object:
        raise KeyboardInterrupt

    monkeypatch.setattr(Runner, "run", interrupted)
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"), report_dir=tmp_path / "reports")
    assert outcome.code == 3
    assert "interrupted" in outcome.err
    assert not (tmp_path / "reports").exists()


def test_failure_while_cases_run_kills_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = example_suite(tmp_path / "suite")

    def broken(self: Runner, case: Case) -> object:
        raise RuntimeError(f"broken {case.id}")

    monkeypatch.setattr(Runner, "run_case", broken)
    outcome = run(capsys, suite, Adapter(tmp_path / "adapter"), "--jobs", "2")
    assert outcome.code == 3
    assert "internal error: RuntimeError: broken" in outcome.err


def test_write_failure_leaves_no_temporary_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    suite = example_suite(tmp_path / "suite")
    target = tmp_path / "reports"

    def failing(*_args: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr("off_conformance.reports.os", OsProxy(replace=failing))
    outcome = run(
        capsys, suite, Adapter(tmp_path / "adapter"), "--class", "core-verifier", report_dir=target
    )
    assert outcome.code == 3
    assert "internal error: OSError" in outcome.err
    assert [path.name for path in target.iterdir()] == []
