"""Tests of the ``off-conformance`` entry point."""

import runpy
import sys

import pytest

from off_conformance import SPEC_VERSION
from off_conformance.cli import EXIT_USAGE, main


def test_version_names_the_tracked_spec_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip().endswith(f"(OFF {SPEC_VERSION})")


def test_no_command_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no command given" in captured.err


def test_module_entry_point_exits_with_usage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["off-conformance"])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_module("off_conformance", run_name="__main__")
    assert exit_info.value.code == EXIT_USAGE
