"""Command-line entry point ``off-conformance``.

Subcommands (``run``, ``generate``, ``check``, ``coverage``) are added by the features that
implement them (docs/stack.md, features/INDEX.md).
"""

import argparse
import sys
from collections.abc import Sequence
from typing import NoReturn

from off_conformance._version import SPEC_VERSION, TOOL_VERSION

EXIT_OK = 0
EXIT_USAGE = 2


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
    parser.add_subparsers(dest="command", metavar="<command>")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse ``argv`` and run the selected command; return the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_usage(sys.stderr)
        print("off-conformance: error: no command given", file=sys.stderr)
        return EXIT_USAGE
    return EXIT_OK  # pragma: no cover - no subcommands exist yet


def run() -> NoReturn:
    """Console-script entry point."""
    sys.exit(main())
