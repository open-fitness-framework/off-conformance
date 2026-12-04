"""The read-only git calls of the release tooling: tags, trees, blobs, ancestry, commit times."""

import subprocess
from dataclasses import dataclass
from pathlib import Path


class GitError(Exception):
    """A git call failed; the message names the call and git's output."""


@dataclass(frozen=True)
class TreeEntry:
    """One file of a commit: its path, git mode (``100644``, ``100755``) and object id."""

    path: str
    mode: str
    oid: str

    @property
    def executable(self) -> bool:
        """Whether git records the file as executable."""
        return self.mode == "100755"


def _run(
    repo: Path, args: tuple[str, ...], stdin: bytes | None
) -> "subprocess.CompletedProcess[bytes]":
    try:
        return subprocess.run(  # noqa: S603 - fixed program, arguments are not a shell
            ["git", "-C", str(repo), *args],  # noqa: S607 - git from PATH, like every developer
            input=stdin,
            capture_output=True,
            check=False,
        )
    except OSError as error:  # pragma: no cover - git is always installed where this runs
        raise GitError(f"git {' '.join(args)}: {error}") from error


def _git(repo: Path, *args: str, stdin: bytes | None = None) -> bytes:
    completed = _run(repo, args, stdin)
    if completed.returncode != 0:
        message = completed.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args)}: {message}")
    return completed.stdout


def rev_parse(repo: Path, rev: str) -> str:
    """The commit id of ``rev``."""
    return _git(repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}").decode().strip()


def commit_time(repo: Path, rev: str) -> int:
    """The committer time of ``rev`` in seconds since the epoch."""
    return int(_git(repo, "log", "-1", "--format=%ct", rev).decode().strip())


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    """Whether ``ancestor`` is reachable from ``descendant``."""
    completed = _run(repo, ("merge-base", "--is-ancestor", ancestor, descendant), None)
    if completed.returncode in (0, 1):
        return completed.returncode == 0
    message = completed.stderr.decode("utf-8", "replace").strip()
    raise GitError(f"git merge-base --is-ancestor {ancestor} {descendant}: {message}")


def tags(repo: Path) -> list[str]:
    """Every tag name of the repository."""
    return [line for line in _git(repo, "tag", "--list").decode().splitlines() if line]


def tree(repo: Path, rev: str, prefix: str = "") -> list[TreeEntry]:
    """Every file of ``rev`` (below ``prefix`` if given), sorted by path.

    Raises ``GitError`` for symbolic links and submodules: a release holds plain files only.
    """
    args = ["ls-tree", "-r", "-z", "--full-tree", rev]
    if prefix:
        args += ["--", prefix]
    entries: list[TreeEntry] = []
    for record in _git(repo, *args).split(b"\0"):
        if not record:
            continue
        meta, path = record.decode("utf-8").split("\t", 1)
        mode, kind, oid = meta.split(" ")
        if kind != "blob" or mode not in ("100644", "100755"):
            raise GitError(f"{path}: unsupported entry {mode} {kind} in {rev}")
        entries.append(TreeEntry(path, mode, oid))
    return sorted(entries, key=lambda entry: entry.path)


def read_blobs(repo: Path, oids: list[str]) -> dict[str, bytes]:
    """The content of every blob in ``oids`` (one ``git cat-file --batch`` call)."""
    unique = sorted(set(oids))
    if not unique:
        return {}
    output = _git(repo, "cat-file", "--batch", stdin="".join(f"{oid}\n" for oid in unique).encode())
    blobs: dict[str, bytes] = {}
    position = 0
    for oid in unique:
        end = output.index(b"\n", position)
        header = output[position:end].decode().split(" ")
        size = int(header[2])
        start = end + 1
        blobs[oid] = output[start : start + size]
        position = start + size + 1
    return blobs


def read_files(repo: Path, rev: str, prefix: str = "") -> dict[str, bytes]:
    """Path → bytes of every file of ``rev`` below ``prefix``."""
    entries = tree(repo, rev, prefix)
    blobs = read_blobs(repo, [entry.oid for entry in entries])
    return {entry.path: blobs[entry.oid] for entry in entries}


def show(repo: Path, rev: str, path: str) -> bytes:
    """The bytes of ``path`` at ``rev``."""
    return _git(repo, "show", f"{rev}:{path}")


def toplevel(path: Path) -> Path:
    """The root of the working tree that contains ``path``."""
    return Path(_git(path, "rev-parse", "--show-toplevel").decode().strip())
