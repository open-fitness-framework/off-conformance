"""Command-line entry point ``off-conformance``.

Subcommands are added by the features that implement them (docs/stack.md, features/INDEX.md):
``check`` validates the suite itself (PROJ-3, docs/case-format.md).
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

from off_conformance._version import SPEC_VERSION, TOOL_VERSION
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
            "Check case.json and artifacts.json of every case under <suite dir>/cases against "
            "the case format (docs/case-format.md). Prints every finding, one per line, and "
            "exits 1 if there is any; exits 0 with the number of cases per class otherwise."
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
    check.set_defaults(usage=check.format_usage())
    return parser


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


def _check(args: argparse.Namespace) -> int:
    suite = Path(args.suite)
    if not suite.is_dir():
        print(args.usage, end="", file=sys.stderr)
        print(
            f"off-conformance check: error: suite directory {args.suite!r} does not exist",
            file=sys.stderr,
        )
        return EXIT_USAGE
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


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` and run the selected command; return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("off-conformance: error: no command given", file=sys.stderr)
        return EXIT_USAGE
    return _check(args)


def run() -> NoReturn:
    """Console-script entry point."""
    sys.exit(main())
