"""``off-conformance run``: run the suite against an adapter (docs/adapter-protocol.md, PROJ-5).

The runner checks the suite, generates a fresh copy of it in a temporary directory, asks the
adapter for ``info``, selects the cases, calls the adapter once per case (each call with its own
copy of the case directory and its own output directory as working directory) and compares
every result with the case's ``expected``. Results are sorted by case id, so the reports do not
depend on ``--jobs`` or on timing.
"""

import shutil
import sys
import tempfile
from collections.abc import Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from off_conformance.adapter import (
    AdapterStartError,
    Call,
    ProcessTracker,
    run_adapter,
)
from off_conformance.compare import JSON_COMPARERS, Comparison, compare_issuer
from off_conformance.findings import Finding
from off_conformance.generator import generate_suite
from off_conformance.layout import CLASSES
from off_conformance.protocol import (
    DECISION_SCHEMA,
    DECISION_SHAPE,
    VALIDATE_SCHEMA,
    VALIDATE_SHAPE,
    VERIFY_SCHEMA,
    VERIFY_SHAPE,
    HarnessFailure,
    Shape,
    check_schema,
    parse_result,
    read_result,
    unknown_members,
)
from off_conformance.selection import (
    AdapterInfo,
    Case,
    InfoError,
    Plan,
    SelectionError,
    load_cases,
    plan,
    read_info,
    select,
)
from off_conformance.suite_check import check_suite

DEFAULT_TIMEOUT = 60.0
"""Seconds an adapter process may run (from start to exit)."""

_RESULT_SCHEMAS: dict[str, tuple[str, Shape]] = {
    "core-evaluator": (DECISION_SCHEMA, DECISION_SHAPE),
    "core-verifier": (VERIFY_SCHEMA, VERIFY_SHAPE),
    "core-validator": (VALIDATE_SCHEMA, VALIDATE_SHAPE),
}


class RunError(Exception):
    """The run cannot start or has nothing to run (exit 2); ``findings`` of ``check``, if any."""

    def __init__(self, message: str, findings: Sequence[Finding] = ()) -> None:
        super().__init__(message)
        self.message = message
        self.findings = tuple(findings)


@dataclass(frozen=True)
class Options:
    """The options of ``run``."""

    adapter: Sequence[str]
    suite: Path
    classes: Sequence[str] = ()
    cases: Sequence[str] = ()
    timeout: float = DEFAULT_TIMEOUT
    jobs: int = 1


@dataclass(frozen=True)
class Diagnostics:
    """What the adapter left behind for a failed case (AC-39)."""

    stdout: bytes
    stderr: bytes
    result_name: str
    result: bytes | None


@dataclass(frozen=True)
class CaseResult:
    """The result of one selected case."""

    case: Case
    outcome: str
    """``passed``, ``failed``, ``harness-failure``, ``skipped`` or ``withdrawn``."""
    failures: tuple[str, ...] = ()
    """Failure texts "<expectation>; got <actual>"."""
    additional_codes: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()
    protocol_warnings: tuple[str, ...] = ()
    unknown_members: tuple[str, ...] = ()
    skip_reason: str | None = None
    duration: float = 0.0
    diagnostics: Diagnostics | None = None

    @property
    def messages(self) -> tuple[str, ...]:
        """The failure messages ``FAIL <id> (§x.y): <expectation>; got <actual>`` (AC-30)."""
        return tuple(
            f"FAIL {self.case.id} (§{self.case.section}): {failure}" for failure in self.failures
        )

    @property
    def counts_as_failure(self) -> bool:
        """Whether this result fails the run (an active case failed or had a harness failure)."""
        return self.case.status == "active" and self.outcome in ("failed", "harness-failure")


@dataclass(frozen=True)
class RunResult:
    """Everything the reports need, sorted by case id."""

    info: AdapterInfo
    suite_version: str
    classes: tuple[str, ...]
    results: tuple[CaseResult, ...]

    @property
    def exit_code(self) -> int:
        """``1`` if an active case failed or had a harness failure, else ``0``."""
        return 1 if any(result.counts_as_failure for result in self.results) else 0


@dataclass
class _Progress:
    stream: TextIO
    total: int
    done: int = 0

    def report(self, result: CaseResult) -> None:
        self.done += 1
        print(
            f"off-conformance run: [{self.done}/{self.total}] {result.case.id}: {result.outcome}",
            file=self.stream,
            flush=True,
        )


def suite_version(suite: Path) -> str:
    """The content of the suite's ``VERSION`` file, or ``"dev"`` without one (AC-37)."""
    try:
        text = (suite / "VERSION").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return "dev"
    return text or "dev"


def _seconds(value: float) -> str:
    return f"{value:g} s"


class Runner:
    """One run: the adapter command, the options and the running processes."""

    def __init__(self, options: Options, progress: TextIO | None = None) -> None:
        self.options = options
        self.tracker = ProcessTracker()
        self.progress = sys.stderr if progress is None else progress

    def interrupt(self) -> None:
        """Kill every running adapter process; nothing further starts (EC-4)."""
        self.tracker.kill_all()

    # -------------------------------------------------------------- the run

    def run(self) -> RunResult:
        """Run the suite. Raises ``RunError`` for the exit-2 conditions."""
        options = self.options
        check = check_suite(options.suite)
        if check.findings:
            raise RunError(
                "the suite has findings of off-conformance check; the adapter was not called",
                check.findings,
            )
        with tempfile.TemporaryDirectory(prefix="off-conformance-run-") as temporary:
            generated = Path(temporary) / "suite"
            result = generate_suite(options.suite, (), generated)
            if result.errors:  # pragma: no cover - check reports the same errors first
                raise RunError("the suite cannot be generated", result.errors)
            cases = load_cases(generated)
            try:
                selected = select(cases, options.classes, options.cases)
            except SelectionError as error:
                raise RunError(str(error)) from None
            info = self.info(Path(temporary))
            plans = plan(selected, info)
            if not any(item.runs and item.case.status == "active" for item in plans):
                raise RunError(
                    "nothing to run: no active case of the selection can run with this adapter"
                )
            results = self.execute(plans)
        classes = tuple(cls for cls in CLASSES if any(case.cls == cls for case in selected))
        return RunResult(info, suite_version(options.suite), classes, results)

    def info(self, temporary: Path) -> AdapterInfo:
        """Call ``info`` once (AC-12 to AC-16, EC-1); raise ``RunError`` if it is unusable."""
        root = temporary / "info"
        out_dir = root / "out"
        capture = root / "capture"
        out_dir.mkdir(parents=True)
        capture.mkdir()
        out_file = out_dir / "info.json"
        try:
            call = run_adapter(
                [*self.options.adapter, "info", "--out", str(out_file)],
                out_dir,
                capture,
                self.options.timeout,
                self.tracker,
            )
        except AdapterStartError as error:
            raise RunError(str(error)) from None
        try:
            problem = self._call_problem(call)
            if problem is not None:
                raise HarnessFailure(problem)
            parsed = parse_result(read_result(out_file, "info"), "info")
        except HarnessFailure as failure:
            message = f"info failed: {failure.reason}"
            if call.stderr.size:
                stderr = call.stderr.data[:4096].decode("utf-8", "replace").rstrip("\n")
                message += f"\nadapter stderr:\n{stderr}"
            raise RunError(message) from None
        try:
            return read_info(parsed, self._stdout_warnings(call, "info: "))
        except InfoError as error:
            raise RunError(str(error)) from None

    def execute(self, plans: Sequence[Plan]) -> tuple[CaseResult, ...]:
        """Run every plan that runs, up to ``jobs`` at a time; results sorted by case id."""
        results: list[CaseResult] = []
        runnable = [item for item in plans if item.runs]
        for item in plans:
            if item.case.status == "withdrawn":
                results.append(CaseResult(item.case, "withdrawn"))
            elif item.skip_reason is not None:
                results.append(CaseResult(item.case, "skipped", skip_reason=item.skip_reason))
        progress = _Progress(self.progress, len(runnable))
        with ThreadPoolExecutor(max_workers=self.options.jobs) as pool:
            futures: list[Future[CaseResult]] = [
                pool.submit(self.run_case, item.case) for item in runnable
            ]
            try:
                for future in as_completed(futures):
                    result = future.result()
                    progress.report(result)
                    results.append(result)
            except BaseException:
                self.interrupt()
                for pending in futures:
                    pending.cancel()
                raise
        return tuple(sorted(results, key=lambda result: result.case.id))

    # -------------------------------------------------------------- one case

    def run_case(self, case: Case) -> CaseResult:
        """Call the adapter for ``case`` with its own copies and compare the result."""
        with tempfile.TemporaryDirectory(prefix="off-conformance-call-") as temporary:
            root = Path(temporary)
            case_copy = root / "case" / case.id
            shutil.copytree(case.path, case_copy)
            out_dir = root / "out"
            capture = root / "capture"
            out_dir.mkdir()
            capture.mkdir()
            out_file = out_dir / ("result.jws" if case.cls == "core-issuer" else "result.json")
            argv = [
                *self.options.adapter,
                case.command,
                "--case",
                str(case_copy),
                "--out",
                str(out_file),
            ]
            try:
                call = run_adapter(argv, out_dir, capture, self.options.timeout, self.tracker)
            except AdapterStartError as error:
                return CaseResult(case, "harness-failure", failures=(f"harness failure: {error}",))
            return self._judge(case, call, out_file)

    def _call_problem(self, call: Call) -> str | None:
        if call.exit_code is None:
            return (
                f"the adapter must finish within {_seconds(self.options.timeout)}; "
                "got a timeout (the process tree was killed)"
            )
        if call.exit_code < 0:
            return f"the adapter must exit 0; got termination by signal {-call.exit_code}"
        if call.exit_code != 0:
            return f"the adapter must exit 0; got exit code {call.exit_code}"
        return None

    @staticmethod
    def _stdout_warnings(call: Call, prefix: str = "") -> tuple[str, ...]:
        if call.stdout.size:
            return (f"{prefix}the adapter wrote {call.stdout.size} bytes to stdout",)
        return ()

    def _judge(self, case: Case, call: Call, out_file: Path) -> CaseResult:
        warnings = list(self._stdout_warnings(call))
        unknown: tuple[str, ...] = ()
        data: bytes | None = None
        problem = self._call_problem(call)
        comparison = Comparison()
        try:
            if problem is not None:
                raise HarnessFailure(problem)
            data = read_result(out_file)
            if case.cls == "core-issuer":
                comparison = compare_issuer(case, data)
            else:
                parsed = parse_result(data)
                warnings.extend(parsed.warnings)
                schema, shape = _RESULT_SCHEMAS[case.cls]
                check_schema(schema, parsed.value)
                value: Mapping[str, Any] = parsed.value  # type: ignore[assignment]
                unknown = unknown_members(value, shape)
                comparison = JSON_COMPARERS[case.cls](case, value)
        except HarnessFailure as failure:
            if data is None and problem is not None:
                data = _maybe_read(out_file)
            return CaseResult(
                case,
                "harness-failure",
                failures=(f"harness failure: {failure.reason}",),
                protocol_warnings=tuple(warnings),
                duration=call.duration,
                diagnostics=Diagnostics(call.stdout.data, call.stderr.data, out_file.name, data),
            )
        outcome = "failed" if comparison.failures else "passed"
        return CaseResult(
            case,
            outcome,
            failures=tuple(comparison.failures),
            additional_codes=tuple(comparison.additional_codes),
            notes=tuple(comparison.notes),
            protocol_warnings=tuple(warnings),
            unknown_members=unknown,
            duration=call.duration,
            diagnostics=(
                Diagnostics(call.stdout.data, call.stderr.data, out_file.name, data)
                if comparison.failures
                else None
            ),
        )


def _maybe_read(path: Path) -> bytes | None:
    try:
        return read_result(path)
    except HarnessFailure:
        return None
