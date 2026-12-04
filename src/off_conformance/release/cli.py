"""Subcommands of ``scripts/release.py`` (PROJ-13, docs/operations.md section 10).

``set-version``  set the version in pyproject.toml and uv.lock (needs its CHANGELOG.md section)
``guard``        tag format, tag on main, tag = pyproject.toml version, CHANGELOG.md section
``immutability`` compare the cases with the previous release tag
``archive``      build the reproducible .tar.gz and .zip and SHA256SUMS
``notes``        write the release notes: CHANGELOG.md section and generated summary
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from off_conformance.release import archive, gitio, immutability, notes, version
from off_conformance.release.version import VersionError

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2


def build_parser() -> argparse.ArgumentParser:
    """The argument parser of ``scripts/release.py``."""
    parser = argparse.ArgumentParser(
        prog="release.py",
        description="Release tooling of off-conformance (PROJ-13, docs/operations.md).",
    )
    parser.add_argument(
        "--repo", default=".", metavar="<dir>", help="the repository (default: current directory)"
    )
    commands = parser.add_subparsers(dest="command", metavar="<command>", required=True)

    set_version = commands.add_parser(
        "set-version",
        help="set the version in pyproject.toml and uv.lock",
        description=(
            "Set <version> in pyproject.toml and uv.lock. Fails, changing nothing, if the "
            "version is not of the scheme or CHANGELOG.md has no section for it."
        ),
    )
    set_version.add_argument("version", metavar="<version>")
    set_version.set_defaults(handler=_set_version)

    guard = commands.add_parser(
        "guard",
        help="check tag, version and CHANGELOG.md before a release is built",
        description=(
            "Check that <version> is of the scheme, equals the tag (if given), that the tag "
            "commit is reachable from the main branch, that pyproject.toml carries the version "
            "and that CHANGELOG.md has its section. Without --tag (dry run) the main-branch "
            "check is skipped with a message."
        ),
    )
    guard.add_argument("--version", required=True, dest="release_version", metavar="<version>")
    guard.add_argument("--tag", metavar="<tag>", help="the pushed tag (omit for a dry run)")
    guard.add_argument("--main-ref", default="origin/main", metavar="<ref>")
    guard.add_argument("--rev", default="HEAD", metavar="<rev>")
    guard.set_defaults(handler=_guard)

    check = commands.add_parser(
        "immutability",
        help="compare the cases with the previous release tag",
        description=(
            "Compare every case of the previous release tag (the highest version tag lower "
            "than <version>) with <rev>. Skipped with a message if there is none."
        ),
    )
    check.add_argument("--version", dest="release_version", metavar="<version>")
    check.add_argument("--rev", default="HEAD", metavar="<rev>")
    check.set_defaults(handler=_immutability)

    build = commands.add_parser(
        "archive",
        help="build the release archives and SHA256SUMS",
        description=(
            "Build off-conformance-<version>.tar.gz and .zip of <rev> into <out> and write "
            "SHA256SUMS. Rebuild a release from a checkout of its tag with the defaults and "
            "compare SHA256SUMS with the published one."
        ),
    )
    build.add_argument("--version", dest="release_version", metavar="<version>")
    build.add_argument("--rev", default="HEAD", metavar="<rev>")
    build.add_argument("--out", default="dist", metavar="<dir>")
    build.add_argument(
        "--twice",
        action="store_true",
        help="build twice and fail, naming the first differing entry, if the bytes differ",
    )
    build.set_defaults(handler=_archive)

    write_notes = commands.add_parser(
        "notes",
        help="write the release notes",
        description=(
            "Write the CHANGELOG.md section of <version> followed by the generated summary "
            "(specification, vendored commit, protocol version, cases, coverage gate, changes "
            "since the previous release). The working tree must be generated or not, either "
            "works; it must be the checkout of <rev>."
        ),
    )
    write_notes.add_argument("--version", dest="release_version", metavar="<version>")
    write_notes.add_argument("--rev", default="HEAD", metavar="<rev>")
    write_notes.add_argument("--out", metavar="<file>", help="default: standard output")
    write_notes.set_defaults(handler=_notes)
    return parser


def _release_version(repo: Path, args: argparse.Namespace) -> str:
    given: str | None = args.release_version
    if given:
        return given
    return version.pyproject_version(gitio.show(repo, args.rev, "pyproject.toml").decode())


def _set_version(repo: Path, args: argparse.Namespace) -> int:
    changed = version.set_version(repo, args.version)
    print(
        f"release.py: version {args.version} set"
        + (f" ({', '.join(changed)} changed)" if changed else " (already set)")
    )
    return EXIT_OK


def _guard(repo: Path, args: argparse.Namespace) -> int:
    wanted: str = args.release_version
    failures: list[str] = []
    error = version.scheme_error(wanted)
    if error is not None:
        failures.append(f"tag format: {error}")
    if args.tag is None:
        print("release.py: no tag (dry run): the check 'tag commit is on main' is skipped")
    else:
        if args.tag != wanted:
            failures.append(f"the tag {args.tag!r} is not the version {wanted!r}")
        commit = gitio.rev_parse(repo, args.tag)
        if not gitio.is_ancestor(repo, commit, args.main_ref):
            failures.append(
                f"the tag {args.tag} points to {commit[:12]}, which is not reachable from "
                f"{args.main_ref}: release tags are pushed on a commit of main"
            )
    project = version.pyproject_version(gitio.show(repo, args.rev, "pyproject.toml").decode())
    if project != wanted:
        failures.append(
            f"pyproject.toml carries {project!r}, not {wanted!r}: prepare the release with "
            f"'scripts/release.py set-version {wanted}' in a pull request"
        )
    try:
        log = gitio.show(repo, args.rev, "CHANGELOG.md").decode("utf-8")
    except gitio.GitError:
        log = ""
    if version.changelog_section(log, wanted) is None:
        failures.append(f"CHANGELOG.md has no section '## [{wanted}] - YYYY-MM-DD'")
    for failure in failures:
        print(f"release.py: guard: {failure}", file=sys.stderr)
    if failures:
        return EXIT_FAILED
    print(f"release.py: guard: {wanted} may be released from {args.tag or args.rev}")
    return EXIT_OK


def _previous(repo: Path, wanted: str) -> str | None:
    return version.previous_release(wanted, gitio.tags(repo))


def _immutability(repo: Path, args: argparse.Namespace) -> int:
    wanted = _release_version(repo, args)
    previous = _previous(repo, wanted)
    if previous is None:
        print(
            f"release.py: immutability: no release tag lower than {wanted}: first release, "
            "the check is skipped"
        )
        return EXIT_OK
    result = immutability.check(repo, previous, args.rev)
    for finding in result.findings:
        print(f"release.py: immutability: {finding}", file=sys.stderr)
    if result.findings:
        print(
            f"release.py: immutability: {len(result.findings)} difference(s) to {previous}; "
            "a released case is never changed: withdraw it and add a new case id",
            file=sys.stderr,
        )
        return EXIT_FAILED
    print(
        f"release.py: immutability: every case of {previous} is unchanged "
        f"({len(result.added)} new, {len(result.transitions)} status transition(s))"
    )
    return EXIT_OK


def _archive(repo: Path, args: argparse.Namespace) -> int:
    wanted = _release_version(repo, args)
    out = Path(args.out)
    make = archive.build_twice if args.twice else archive.build
    paths = list(make(repo, args.rev, wanted, out))
    (out / "SHA256SUMS").write_bytes(archive.sha256sums(paths).encode())
    for path in paths:
        print(f"release.py: archive: {path}")
    if args.twice:
        print("release.py: archive: two builds are byte-identical")
    return EXIT_OK


def _notes(repo: Path, args: argparse.Namespace) -> int:
    wanted = _release_version(repo, args)
    previous = _previous(repo, wanted)
    comparison = None if previous is None else immutability.check(repo, previous, args.rev)
    text = notes.release_notes(repo, wanted, comparison, previous)
    if args.out:
        Path(args.out).write_bytes(text.encode("utf-8"))
    else:
        sys.stdout.write(text)
    return EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Run ``scripts/release.py``; returns the exit code."""
    args = build_parser().parse_args(argv)
    try:
        repo = gitio.toplevel(Path(args.repo))
        code: int = args.handler(repo, args)
    except (VersionError, gitio.GitError, archive.ArchiveError, OSError) as error:
        print(f"release.py: {args.command}: {error}", file=sys.stderr)
        return EXIT_FAILED
    return code
