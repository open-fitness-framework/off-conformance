"""Replace the vendored OFF worked examples with those of an off-specification commit (PROJ-11).

Usage::

    uv run python scripts/sync_examples.py <commit> [--repository <url or path>] [--suite <dir>]

The script clones the specification repository into a temporary directory, takes every file of
``spec/0.3/examples/`` at ``<commit>`` exactly as Git stores it (no checkout, so no line-ending
conversion), replaces ``vendor/off-specification/examples/`` with it, and rewrites
``vendor/off-specification/SOURCE.md`` (repository, commit, path, dates, license) and
``vendor/off-specification/SHA256SUMS``. It is run by a person; it is the only command of the
repository that downloads anything (``generate``, ``check`` and ``run`` never do).

After a sync, run ``off-conformance generate`` and ``off-conformance check``: a changed example
changes the digests of the end-to-end cases, which must then be reviewed.
"""

import argparse
import datetime
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPOSITORY = "https://github.com/open-fitness-framework/off-specification.git"
EXAMPLES_PATH = "spec/0.3/examples"
VENDOR = Path("vendor") / "off-specification"
EXAMPLES = "examples"
SOURCE_NOTE = "SOURCE.md"
DIGESTS = "SHA256SUMS"


class SyncError(Exception):
    """The sync cannot be completed; nothing in the suite was changed."""


def _git(*args: str, cwd: Path | None = None) -> bytes:
    try:
        completed = subprocess.run(  # noqa: S603 - fixed git command, arguments are not a shell
            ["git", *args],  # noqa: S607 - git from PATH is the documented requirement
            cwd=cwd,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise SyncError(f"cannot run git: {error}") from None
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", "replace").strip()
        raise SyncError(f"git {args[0]} failed: {message}")
    return completed.stdout


def _files(clone: Path, commit: str) -> dict[str, bytes]:
    """Every file below ``EXAMPLES_PATH`` at ``commit``: path relative to it → exact bytes."""
    listing = _git("ls-tree", "-r", "-z", "--full-tree", commit, "--", EXAMPLES_PATH, cwd=clone)
    files: dict[str, bytes] = {}
    for record in listing.split(b"\0"):
        if not record:
            continue
        meta, _, raw_path = record.partition(b"\t")
        _mode, kind, blob = meta.decode("ascii").split(" ")
        path = raw_path.decode("utf-8")
        if kind != "blob":
            raise SyncError(f"{path} is a {kind}, not a file")
        relative = path[len(EXAMPLES_PATH) + 1 :]
        files[relative] = _git("cat-file", "blob", blob, cwd=clone)
    if not files:
        raise SyncError(f"{EXAMPLES_PATH} does not exist at commit {commit}")
    return files


def digest_list(files: dict[str, bytes]) -> str:
    """``SHA256SUMS`` text: one ``<sha256>  examples/<path>`` line per file, sorted by path."""
    return "".join(
        f"{hashlib.sha256(files[path]).hexdigest()}  {EXAMPLES}/{path}\n" for path in sorted(files)
    )


def source_note(repository: str, commit: str, committed: str, synced: str) -> str:
    """The text of ``SOURCE.md``."""
    return f"""# Vendored OFF worked examples

`examples/` is an unchanged copy of the worked examples of the OFF specification. Do not edit it
by hand: a defect in an example is raised on the specification repository, and the copy is
updated only with `scripts/sync_examples.py` (see `docs/operations.md`).

| | |
|---|---|
| Repository | {repository} |
| Commit | `{commit}` |
| Path | `{EXAMPLES_PATH}/` |
| Commit date | {committed} |
| Synced | {synced} |

`SHA256SUMS` lists the SHA-256 of every file of `examples/`; the tests compare the copy with it.

## License

The specification repository licenses its code components under the Apache License 2.0: "Examples,
JSON Schemas, JSON-LD contexts, test vectors and conformance tests are licensed under the Apache
License 2.0" (README of the repository, section "License"). The vendored files keep this license;
its text is in `LICENSE` next to this note. The cases of this suite that are built from them are
licensed like every case (CC-BY-SA-4.0, `LICENSE-DATA`) and name the example they come from.

## Test keys

`examples/*/src/keys/TEST-ONLY-*.private.jwk.json` are private keys the specification publishes
for testing only. They are not secret and carry no authority. They are the only private keys
committed to this repository; `off-conformance check` reports a private JWK anywhere else.
"""


def sync(commit: str, repository: str, suite: Path, today: datetime.date) -> str:
    """Replace the vendored examples with those of ``commit``; return the full commit id."""
    vendor = suite / VENDOR
    with tempfile.TemporaryDirectory(prefix="off-conformance-sync-") as temporary:
        clone = Path(temporary) / "off-specification"
        _git("clone", "--quiet", "--bare", repository, str(clone))
        full = _git("rev-parse", "--verify", f"{commit}^{{commit}}", cwd=clone).decode().strip()
        committed = _git("show", "-s", "--format=%cs", full, cwd=clone).decode().strip()
        files = _files(clone, full)
    target = vendor / EXAMPLES
    if target.exists():
        shutil.rmtree(target)
    for path, data in sorted(files.items()):
        destination = target.joinpath(*path.split("/"))
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    note = source_note(repository, full, committed, today.isoformat())
    (vendor / SOURCE_NOTE).write_bytes(note.encode("utf-8"))
    (vendor / DIGESTS).write_bytes(digest_list(files).encode("utf-8"))
    return full


def main(argv: list[str] | None = None) -> int:
    """Command line entry point; exit 0 on success, 1 if the sync failed."""
    parser = argparse.ArgumentParser(
        description="Replace the vendored OFF worked examples with those of a commit."
    )
    parser.add_argument("commit", help="commit of off-specification (full or abbreviated)")
    parser.add_argument("--repository", default=REPOSITORY, help="URL or path to clone")
    parser.add_argument("--suite", type=Path, default=Path(), help="suite directory")
    args = parser.parse_args(argv)
    try:
        full = sync(
            args.commit, args.repository, args.suite, datetime.datetime.now(datetime.UTC).date()
        )
    except SyncError as error:
        print(f"sync failed: {error}", file=sys.stderr)
        return 1
    print(f"vendored {EXAMPLES_PATH}/ of {full} into {VENDOR / EXAMPLES}")
    print("next: off-conformance generate, then off-conformance check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
