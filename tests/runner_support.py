"""Helpers for the runner tests: the fake adapter, suites with extra cases, running the CLI."""

import json
import shlex
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from helpers import CASES, Suite
from off_conformance.cli import main
from off_conformance.generator import generate_suite

FAKE = Path(__file__).resolve().parent / "fake_adapter.py"
"""The configurable fake adapter."""
APPENDIX_A_INDEX = (
    Path(__file__).resolve().parents[1]
    / "vendor/off-specification/examples/appendix-a/artifacts.json"
)
APPENDIX_A_COMPLETENESS = "https://defs.example.org/off/attribute-completeness/1.0"
E2E_PASSED = {"core-evaluator": 8, "core-verifier": 7, "core-issuer": 7, "core-validator": 37}
"""The PROJ-11 end-to-end cases per class; all of them pass with ``full_support_adapter``."""
PROJ15_IDS = {
    "core-validator": (
        "validator-decision-without-request-001",
        "validator-profile-import-member-001",
    ),
    "core-evaluator": (
        "evaluator-undeclared-extension-report-001",
        "evaluator-profile-reformatted-001",
        "evaluator-decision-as-report-001",
    ),
}
"""The cases of PROJ-15 (core coverage gaps) per class; all of them are active."""
PROJ15_PASSED = {cls: len(ids) for cls, ids in PROJ15_IDS.items()}

Json = Any


class Adapter:
    """A configuration of the fake adapter, written to a file."""

    def __init__(self, directory: Path, **config: Json) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.config_path = directory / "adapter.json"
        self.log_path = directory / "adapter.log"
        self.config: dict[str, Json] = {"log": str(self.log_path), **config}
        self.save()

    def save(self) -> None:
        """Write the configuration."""
        self.config_path.write_text(json.dumps(self.config), encoding="utf-8")

    def case(self, ident: str, **behaviour: Json) -> "Adapter":
        """Set the behaviour of one case."""
        self.config.setdefault("cases", {})[ident] = behaviour
        self.save()
        return self

    @property
    def command(self) -> str:
        """The ``--adapter`` value."""
        return shlex.join([sys.executable, str(FAKE), "--config", str(self.config_path)])

    @property
    def calls(self) -> list[str]:
        """The calls so far, ``<command> <case id>``."""
        if not self.log_path.exists():
            return []
        return self.log_path.read_text(encoding="utf-8").splitlines()


def domain_support_info() -> dict[str, Json]:
    """``info`` members of an adapter with the plug-in for the Appendix A completeness definition,
    the only definition of the suite that needs domain support (PROJ-11 AC-7)."""
    index = json.loads(APPENDIX_A_INDEX.read_bytes())["artifacts"]
    refs = [
        {"id": entry["id"], "digest": entry["digest"]}
        for entry in index
        if entry["id"] == APPENDIX_A_COMPLETENESS
    ]
    return {"supportedDefinitions": refs}


def full_support_adapter(directory: Path, **config: Json) -> "Adapter":
    """The fake adapter, declaring the domain support every case of the suite needs."""
    return Adapter(directory, info=domain_support_info(), **config)


@dataclass(frozen=True)
class Outcome:
    """Exit code and output of one CLI call."""

    code: int
    out: str
    err: str


def run_cli(capsys: pytest.CaptureFixture[str], *args: str) -> Outcome:
    """Run ``off-conformance`` in-process."""
    capsys.readouterr()
    code = main(list(args))
    captured = capsys.readouterr()
    return Outcome(code, captured.out, captured.err)


def run(
    capsys: pytest.CaptureFixture[str],
    suite: Path,
    adapter: Adapter,
    *args: str,
    report_dir: Path | None = None,
) -> Outcome:
    """``off-conformance run <suite> --adapter <fake> [--report-dir <dir>] <args>``."""
    extra = [] if report_dir is None else ["--report-dir", str(report_dir)]
    return run_cli(capsys, "run", str(suite), "--adapter", adapter.command, *extra, *args)


def source_case(suite: Path, ident: str) -> Path:
    """The ``src/case.json`` of the case ``ident``."""
    return next(suite.glob(f"cases/*/{ident}/src/case.json"))


def edit_case(suite: Path, ident: str, change: Callable[[dict[str, Json]], None]) -> None:
    """Change ``src/case.json`` of a case and regenerate the suite."""
    path = source_case(suite, ident)
    document = json.loads(path.read_text(encoding="utf-8"))
    change(document)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    regenerate(suite)


def clone_case(suite: Path, ident: str, new_id: str, **members: Json) -> None:
    """Add a case ``new_id`` with the sources of ``ident`` and ``members`` set; regenerate."""
    source = source_case(suite, ident).parent
    target = source.parent.parent / new_id / "src"
    shutil.copytree(source, target)
    path = target / "case.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["id"] = new_id
    document.update(members)
    path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    regenerate(suite)


def regenerate(suite: Path) -> None:
    """Run ``generate`` on ``suite``."""
    result = generate_suite(suite)
    assert not result.errors, result.errors


def example_suite(directory: Path) -> Path:
    """A generated copy of the example suite (one case per class)."""
    return Suite.create(directory).root


def domain_supported() -> Json:
    """``info`` members that support the evaluator example's domain definition."""
    case = json.loads(
        next(
            (Path(__file__).parent / "examples" / "valid" / "cases").glob(
                f"core-evaluator/{CASES['core-evaluator']}/case.json"
            )
        ).read_text(encoding="utf-8")
    )
    return {"supportedDefinitions": case["requiresDomainSupport"]}


def load_summary(report_dir: Path) -> Json:
    """The parsed ``summary.json``."""
    return json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))


def case_entry(report_dir: Path, ident: str) -> Json:
    """The entry of ``ident`` in ``summary.json``."""
    return next(case for case in load_summary(report_dir)["cases"] if case["id"] == ident)
