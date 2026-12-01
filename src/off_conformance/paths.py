"""Paths inside a case directory (accepted proposal #2: cases are self-contained).

An index path is a relative path with ``/`` separators that stays inside the case directory, also
after symbolic links are resolved. Every segment must match the name on disk exactly, so that a
case behaves the same on case-sensitive and case-insensitive file systems.
"""

import os
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from off_conformance.findings import quote


class PathProblem(Enum):
    """Why a path inside a case directory cannot be used."""

    SYNTAX = "syntax"
    OUTSIDE = "outside"
    MISSING = "missing"
    LETTER_CASE = "letter-case"
    NOT_A_FILE = "not-a-file"
    UNREADABLE = "unreadable"


@dataclass(frozen=True)
class PathIssue:
    """Why a path could not be located, with a message."""

    problem: PathProblem
    message: str


def path_syntax_problem(path: str) -> str | None:
    """Return why ``path`` is not a confined relative path, or ``None`` if it is."""
    if not path:
        return "must not be empty"
    if "\\" in path:
        return "must not contain a backslash"
    if ":" in path:
        return "must not contain a colon (drive letters and URIs are not allowed)"
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in path):
        return "must not contain control characters"
    if path.startswith("/"):
        return "must be relative, not absolute"
    for segment in path.split("/"):
        if not segment:
            return "must not contain empty segments"
        if segment in (".", ".."):
            return 'must not contain "." or ".." segments'
    return None


def locate(case_dir: Path, path: str) -> Path | PathIssue:
    """Locate the regular file ``path`` inside ``case_dir`` without reading it.

    Checks, in this order: the path syntax, confinement after resolving symbolic links, the exact
    name of every segment on disk, and that the target is a regular file. Returns the file or
    the issue.
    """
    syntax = path_syntax_problem(path)
    if syntax is not None:
        return PathIssue(PathProblem.SYNTAX, syntax)
    segments = path.split("/")
    target = case_dir.joinpath(*segments)
    try:
        root = case_dir.resolve(strict=True)
        resolved = target.resolve()
    except (OSError, RuntimeError) as error:
        return PathIssue(PathProblem.UNREADABLE, f"cannot resolve path: {error}")
    if not resolved.is_relative_to(root):
        return PathIssue(PathProblem.OUTSIDE, "resolves outside the case directory")
    current = case_dir
    for segment in segments:
        try:
            names = os.listdir(current)
        except NotADirectoryError:
            return PathIssue(PathProblem.MISSING, f"{path} does not exist")
        except OSError as error:
            return PathIssue(PathProblem.UNREADABLE, f"cannot list directory: {error.strerror}")
        if segment not in names:
            folded = sorted(name for name in names if name.casefold() == segment.casefold())
            if folded:
                return PathIssue(
                    PathProblem.LETTER_CASE,
                    f"{path} differs only in letter case from {quote(folded[0])} on disk",
                )
            return PathIssue(PathProblem.MISSING, f"{path} does not exist")
        current = current / segment
    if not current.is_file():
        return PathIssue(PathProblem.NOT_A_FILE, f"{path} is not a regular file")
    return current
