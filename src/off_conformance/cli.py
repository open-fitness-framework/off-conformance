"""Command-line entry point ``off-conformance``.

Subcommands are added by the features that implement them (docs/stack.md, features/INDEX.md):
``check`` validates the suite itself (PROJ-3, docs/case-format.md, extended by PROJ-4);
``generate`` builds every derived file of the cases from their sources (PROJ-4,
docs/generator.md); ``run`` runs the suite against an adapter (PROJ-5,
docs/adapter-protocol.md); ``coverage`` reports the normative-statement coverage (PROJ-12,
docs/coverage.md).
"""

import argparse
import re
import sys
from collections.abc import Callable, Sequence
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

from off_conformance._version import SPEC_VERSION, TOOL_VERSION
from off_conformance.adapter import InterruptedRunError, split_command
from off_conformance.coverage import (
    CoverageError,
    coverage_report,
    text_report,
    write_report_dir,
)
from off_conformance.findings import printable
from off_conformance.generator import GenerateResult, OutDirError, generate_suite
from off_conformance.reports import stdout_lines, write_reports
from off_conformance.runner import DEFAULT_TIMEOUT, Options, RunError, Runner
from off_conformance.suite_check import CLASSES, CheckResult, UnknownCaseError, check_suite

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_USAGE = 2
EXIT_INTERNAL = 3


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser of ``off-conformance``."""
    parser = argparse.ArgumentParser(
        prog="off-conformance",
        description=f"Conformance suite of the Open Fitness Framework (OFF {SPEC_VERSION}).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"off-conformance {TOOL_VERSION} (OFF {SPEC_VERSION})",
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>")
    check = commands.add_parser(
        "check",
        help="check the format of every case in the suite",
        description=(
            "Regenerate every case under <suite dir>/cases in a temporary directory, compare it "
            "with the working tree, and check case.json and artifacts.json against the case "
            "format (docs/case-format.md, docs/generator.md). Writes nothing. Prints every "
            "finding, one per line, and exits 1 if there is any; exits 0 with the number of "
            "cases per class otherwise."
        ),
    )
    check.add_argument(
        "suite",
        nargs="?",
        default=".",
        metavar="<suite dir>",
        help="directory that contains cases/ (default: the current directory)",
    )
    check.add_argument(
        "--case",
        action="append",
        default=[],
        dest="cases",
        metavar="<id>",
        help="check only this case (repeatable); suite-wide rules still consider every case",
    )
    check.set_defaults(usage=check.format_usage(), handler=_check)
    generate = commands.add_parser(
        "generate",
        help="build every derived file of the cases from their sources",
        description=(
            "Build case.json, artifacts.json, digests, test keys, signed reports and copies of "
            "shared fixtures of every case under <suite dir>/cases from src/manifest.json "
            "(docs/generator.md). Files that are neither under src/ nor outputs are removed. "
            "Exits 1 if a case has an error; that case is not written."
        ),
    )
    generate.add_argument(
        "suite",
        nargs="?",
        default=".",
        metavar="<suite dir>",
        help="directory that contains cases/ and fixtures/ (default: the current directory)",
    )
    generate.add_argument(
        "--case",
        action="append",
        default=[],
        dest="cases",
        metavar="<id>",
        help="build only this case (repeatable)",
    )
    generate.add_argument(
        "--out",
        metavar="<dir>",
        help=(
            "write a complete generated copy of the suite to this new or empty directory "
            "instead of generating in place"
        ),
    )
    generate.set_defaults(usage=generate.format_usage(), handler=_generate)
    _add_run(commands)
    _add_coverage(commands)
    return parser


def _add_coverage(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    coverage = commands.add_parser(
        "coverage",
        help="report which normative statements the cases cover",
        description=(
            "Read inventory/statements.json and the case.json of every case under <suite "
            "dir>/cases and report for every statement whether it is covered, covered-disputed, "
            "justified or a gap, the counts per class, level and status, and the gate value: "
            "the share of core MUST statements that are not a gap (docs/coverage.md). Exit 0: "
            "the report was written; 1: the gate value is below --fail-under; 2: usage error or "
            "invalid inventory; 3: internal error."
        ),
    )
    coverage.add_argument(
        "suite",
        nargs="?",
        default=".",
        metavar="<suite dir>",
        help="directory that contains cases/ and inventory/ (default: the current directory)",
    )
    coverage.add_argument(
        "--report-dir",
        metavar="<dir>",
        help="also write coverage.json and coverage.txt here",
    )
    coverage.add_argument(
        "--fail-under",
        metavar="<p>",
        help="exit 1 when the gate value is below p (a percentage from 0 to 100)",
    )
    coverage.set_defaults(usage=coverage.format_usage(), handler=_coverage)


def _add_run(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    run = commands.add_parser(
        "run",
        help="run the suite against an adapter and report per case",
        description=(
            "Check the suite, generate it into a temporary directory, ask the adapter for info "
            "and call it once per selected case (docs/adapter-protocol.md). Prints one line per "
            "class and a total line; progress goes to stderr. Exit 0: every selected active "
            "case passed; 1: an active case failed or had a harness failure; 2: usage error, "
            "invalid suite, unusable info, incompatible protocol or nothing to run; 3: internal "
            "error or interruption."
        ),
    )
    run.add_argument(
        "suite",
        nargs="?",
        default=".",
        metavar="<suite dir>",
        help="directory that contains cases/ and fixtures/ (default: the current directory)",
    )
    run.add_argument(
        "--adapter",
        required=True,
        metavar="<command>",
        help="adapter command, split into arguments by POSIX shell rules (never run by a shell)",
    )
    run.add_argument(
        "--class",
        action="append",
        default=[],
        dest="classes",
        metavar="<class>",
        help=f"run only cases of this class (repeatable): {', '.join(CLASSES)}",
    )
    run.add_argument(
        "--case",
        action="append",
        default=[],
        dest="cases",
        metavar="<id>",
        help="run only this case (repeatable)",
    )
    run.add_argument(
        "--report-dir",
        metavar="<dir>",
        help="write summary.json, junit.xml, report-<class>.txt and diagnostics here",
    )
    run.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        metavar="<seconds>",
        help=f"time limit per adapter process (default: {DEFAULT_TIMEOUT:g})",
    )
    run.add_argument(
        "--jobs",
        type=int,
        default=1,
        metavar="<n>",
        help="number of adapter calls running at the same time (default: 1)",
    )
    run.set_defaults(usage=run.format_usage(), handler=_run)


def _plural(count: int) -> str:
    return f"{count} case" if count == 1 else f"{count} cases"


def _report(result: CheckResult) -> int:
    if result.findings:
        for finding in result.findings:
            print(finding.line())
        noun = "finding" if len(result.findings) == 1 else "findings"
        print(
            f"off-conformance check: {len(result.findings)} {noun} "
            f"({_plural(result.total)} checked)",
            file=sys.stderr,
        )
        return EXIT_FINDINGS
    for cls in CLASSES:
        print(f"{cls}: {_plural(result.counts.get(cls, 0))}")
    print(f"{_plural(result.total)} checked, no findings")
    return EXIT_OK


def _usage_error(args: argparse.Namespace, message: str) -> int:
    print(args.usage, end="", file=sys.stderr)
    print(f"off-conformance {args.command}: error: {message}", file=sys.stderr)
    return EXIT_USAGE


def _check(args: argparse.Namespace) -> int:
    suite = Path(args.suite)
    if not suite.is_dir():
        return _usage_error(args, f"suite directory {args.suite!r} does not exist")
    try:
        result = check_suite(suite, tuple(args.cases))
    except UnknownCaseError as error:
        print(
            f"off-conformance check: error: no such case: {', '.join(error.names)}",
            file=sys.stderr,
        )
        return EXIT_USAGE
    except Exception as error:
        print(
            f"off-conformance check: internal error: {type(error).__name__}: {error}\n"
            "off-conformance check: the check did not complete; no findings are reported",
            file=sys.stderr,
        )
        return EXIT_INTERNAL
    return _report(result)


def _files(count: int) -> str:
    return f"{count} file" if count == 1 else f"{count} files"


def _generate_line(built: int, failed: int, written: int, removed: int) -> str:
    noun = "case" if built == 1 else "cases"
    line = f"{built} {noun} built, {_files(written)} written, {_files(removed)} removed"
    if failed:
        line += f", {failed} {'case' if failed == 1 else 'cases'} with errors"
    return line


def _report_generate(result: GenerateResult, out: str | None) -> int:
    for error in result.errors:
        print(error.line())
    for path in result.removed:
        print(printable(f"removed {path}"))
    for cls in CLASSES:
        item = result.summary[cls]
        print(f"{cls}: {_generate_line(item.built, item.failed, item.written, item.removed)}")
    print(
        _generate_line(
            result.total("built"),
            result.total("failed"),
            result.total("written"),
            result.total("removed"),
        )
    )
    if out is not None:
        print(printable(f"generated copy of the suite in {out}"))
    if result.errors:
        noun = "error" if len(result.errors) == 1 else "errors"
        print(f"off-conformance generate: {len(result.errors)} {noun}", file=sys.stderr)
        return EXIT_FINDINGS
    return EXIT_OK


def _generate(args: argparse.Namespace) -> int:
    suite = Path(args.suite)
    if not suite.is_dir():
        return _usage_error(args, f"suite directory {args.suite!r} does not exist")
    out = None if args.out is None else Path(args.out)
    try:
        result = generate_suite(suite, tuple(args.cases), out)
    except UnknownCaseError as error:
        return _usage_error(args, f"no such case: {', '.join(error.names)}")
    except OutDirError as error:
        return _usage_error(args, str(error))
    except Exception as error:
        print(
            f"off-conformance generate: internal error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return EXIT_INTERNAL
    return _report_generate(result, args.out)


def _report_dir_problem(suite: Path, report_dir: Path) -> str | None:
    resolved = report_dir.resolve()
    root = suite.resolve()
    if resolved == root:
        return "--report-dir must not be the suite directory"
    for name in ("cases", "fixtures", "schema"):
        if resolved.is_relative_to(root / name):
            return f"--report-dir must not lie inside the suite's {name}/"
    return None


def _run_options(args: argparse.Namespace) -> Options | str:
    suite = Path(args.suite)
    if not suite.is_dir():
        return f"suite directory {args.suite!r} does not exist"
    try:
        adapter = split_command(args.adapter)
    except ValueError as error:
        return f"--adapter: {error}"
    if not args.timeout > 0:
        return "--timeout must be a positive number of seconds"
    if args.jobs < 1:
        return "--jobs must be at least 1"
    if args.report_dir is not None:
        problem = _report_dir_problem(suite, Path(args.report_dir))
        if problem is not None:
            return problem
    return Options(adapter, suite, tuple(args.classes), tuple(args.cases), args.timeout, args.jobs)


def _run(args: argparse.Namespace) -> int:
    options = _run_options(args)
    if isinstance(options, str):
        return _usage_error(args, options)
    runner = Runner(options)
    try:
        result = runner.run()
        if args.report_dir is not None:
            write_reports(Path(args.report_dir), result)
    except RunError as error:
        for finding in error.findings:
            print(finding.line(), file=sys.stderr)
        print(f"off-conformance run: error: {error.message}", file=sys.stderr)
        return EXIT_USAGE
    except (KeyboardInterrupt, InterruptedRunError):
        runner.interrupt()
        print(
            "off-conformance run: interrupted; adapter processes were terminated and no "
            "reports were written",
            file=sys.stderr,
        )
        return EXIT_INTERNAL
    except Exception as error:
        runner.interrupt()
        print(
            f"off-conformance run: internal error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return EXIT_INTERNAL
    for line in stdout_lines(result):
        print(line)
    return result.exit_code


_PERCENT = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def _threshold(text: str | None) -> Decimal | str | None:
    """The --fail-under value, or an error message."""
    if text is None:
        return None
    if _PERCENT.fullmatch(text) is None or Decimal(text) > 100:
        return f"--fail-under must be a number from 0 to 100, not {text!r}"
    return Decimal(text)


def _coverage(args: argparse.Namespace) -> int:
    suite = Path(args.suite)
    if not suite.is_dir():
        return _usage_error(args, f"suite directory {args.suite!r} does not exist")
    threshold = _threshold(args.fail_under)
    if isinstance(threshold, str):
        return _usage_error(args, threshold)
    if args.report_dir is not None:
        problem = _report_dir_problem(suite, Path(args.report_dir))
        if problem is not None:
            return _usage_error(args, problem)
    try:
        report = coverage_report(suite)
        if args.report_dir is not None:
            write_report_dir(Path(args.report_dir), report)
    except CoverageError as error:
        print(f"off-conformance coverage: error: {error}", file=sys.stderr)
        return EXIT_USAGE
    except Exception as error:
        print(
            f"off-conformance coverage: internal error: {type(error).__name__}: {error}",
            file=sys.stderr,
        )
        return EXIT_INTERNAL
    sys.stdout.flush()
    sys.stdout.buffer.write(text_report(report).encode("utf-8"))
    sys.stdout.buffer.flush()
    if threshold is not None and report.gate.below(threshold):
        print(
            f"off-conformance coverage: gate value {report.gate.text} is below "
            f"--fail-under {args.fail_under}",
            file=sys.stderr,
        )
        return EXIT_FINDINGS
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` and run the selected command; return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("off-conformance: error: no command given", file=sys.stderr)
        return EXIT_USAGE
    handler: Callable[[argparse.Namespace], int] = args.handler
    return handler(args)


def run() -> NoReturn:
    """Console-script entry point."""
    sys.exit(main())
