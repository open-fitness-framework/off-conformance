"""The release archives (PROJ-13): ``off-conformance-<version>.tar.gz`` and ``.zip``.

Both hold one top-level folder ``off-conformance-<version>/`` with every file of the commit
(read from git, so the checkout and its line endings do not matter) except ``features/``,
``.factory/`` and ``.github/``, every file ``off-conformance generate`` writes, and ``VERSION``.
They are byte-reproducible: entries sorted by path, every timestamp the commit time, fixed modes,
owner ``0`` without names, no platform-specific metadata.
"""

import datetime
import gzip
import hashlib
import io
import os
import stat
import tarfile
import tempfile
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from off_conformance.generator import generate_suite
from off_conformance.release import gitio

EXCLUDED = ("features", ".factory", ".github")
"""Top-level folders of the repository that are not part of an archive."""

FILE_MODE = 0o644
EXECUTABLE_MODE = 0o755
DIRECTORY_MODE = 0o755
COMPRESS_LEVEL = 9


class ArchiveError(Exception):
    """The archive cannot be built, or two builds differ."""


@dataclass(frozen=True)
class Entry:
    """One archive entry: path inside the archive (``/``-separated), content, mode."""

    name: str
    data: bytes | None
    mode: int

    @property
    def is_dir(self) -> bool:
        """Whether the entry is a directory."""
        return self.data is None


def root_name(version: str) -> str:
    """The top-level folder (and base name of both archives) of ``version``."""
    return f"off-conformance-{version}"


def archive_names(version: str) -> tuple[str, str]:
    """The file names of the ``.tar.gz`` and the ``.zip`` archive."""
    return f"{root_name(version)}.tar.gz", f"{root_name(version)}.zip"


def included(path: str) -> bool:
    """Whether a file of the repository belongs into an archive."""
    return path.split("/", 1)[0] not in EXCLUDED


def stage(repo: Path, rev: str, version: str, target: Path) -> dict[str, int]:
    """Write the files of ``rev`` into ``target``, generate the suite there and write ``VERSION``.

    Returns the modes of the committed files (generated files get ``FILE_MODE``).
    """
    entries = [entry for entry in gitio.tree(repo, rev) if included(entry.path)]
    blobs = gitio.read_blobs(repo, [entry.oid for entry in entries])
    modes: dict[str, int] = {}
    for entry in entries:
        path = target.joinpath(*entry.path.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blobs[entry.oid])
        modes[entry.path] = EXECUTABLE_MODE if entry.executable else FILE_MODE
    result = generate_suite(target)
    if result.errors:
        details = "; ".join(str(finding) for finding in result.errors[:5])
        raise ArchiveError(f"off-conformance generate failed in the archive: {details}")
    (target / "VERSION").write_bytes(f"{version}\n".encode())
    modes["VERSION"] = FILE_MODE
    return modes


def collect(target: Path, root: str, modes: dict[str, int]) -> list[Entry]:
    """Every directory and file below ``target`` as entries under ``root``, sorted by path."""
    entries = [Entry(root, None, DIRECTORY_MODE)]
    for directory, dirnames, filenames in os.walk(target):
        dirnames.sort()
        relative = Path(directory).relative_to(target).as_posix()
        prefix = "" if relative == "." else f"{relative}/"
        for name in dirnames:
            entries.append(Entry(f"{root}/{prefix}{name}", None, DIRECTORY_MODE))
        for name in filenames:
            path = f"{prefix}{name}"
            data = (Path(directory) / name).read_bytes()
            entries.append(Entry(f"{root}/{path}", data, modes.get(path, FILE_MODE)))
    return sorted(entries, key=lambda entry: entry.name.split("/"))


def tar_gz(entries: list[Entry], mtime: int) -> bytes:
    """The ``.tar.gz`` of ``entries`` (POSIX pax format, gzip without file name)."""
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for entry in entries:
            info = tarfile.TarInfo(entry.name)
            info.mtime = mtime
            info.mode = entry.mode
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            if entry.data is None:
                info.type = tarfile.DIRTYPE
                archive.addfile(info)
            else:
                info.size = len(entry.data)
                archive.addfile(info, io.BytesIO(entry.data))
    packed = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=packed, mtime=mtime, compresslevel=COMPRESS_LEVEL
    ) as stream:
        stream.write(raw.getvalue())
    return packed.getvalue()


def zip_bytes(entries: list[Entry], mtime: int) -> bytes:
    """The ``.zip`` of ``entries`` (deflate, Unix modes, the commit time in UTC)."""
    stamp = datetime.datetime.fromtimestamp(mtime, tz=datetime.UTC)
    date_time = (stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, mode="w") as archive:
        for entry in entries:
            name = f"{entry.name}/" if entry.is_dir else entry.name
            info = zipfile.ZipInfo(name, date_time=date_time)
            info.create_system = 3  # Unix, so the modes below are meaningful everywhere
            if entry.data is None:
                info.external_attr = ((stat.S_IFDIR | entry.mode) << 16) | 0x10
                info.compress_type = zipfile.ZIP_STORED
                archive.writestr(info, b"")
            else:
                info.external_attr = (stat.S_IFREG | entry.mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, entry.data, compresslevel=COMPRESS_LEVEL)
    return packed.getvalue()


def build(repo: Path, rev: str, version: str, out: Path) -> tuple[Path, Path]:
    """Build both archives of ``rev`` as ``version`` into ``out``; returns their paths."""
    mtime = gitio.commit_time(repo, rev)
    root = root_name(version)
    with tempfile.TemporaryDirectory(prefix="off-conformance-archive-") as temporary:
        target = Path(temporary) / root
        target.mkdir()
        modes = stage(repo, rev, version, target)
        entries = collect(target, root, modes)
    out.mkdir(parents=True, exist_ok=True)
    tar_name, zip_name = archive_names(version)
    tar_path, zip_path = out / tar_name, out / zip_name
    tar_path.write_bytes(tar_gz(entries, mtime))
    zip_path.write_bytes(zip_bytes(entries, mtime))
    return tar_path, zip_path


def sha256sums(paths: list[Path]) -> str:
    """``SHA256SUMS`` over ``paths``: one ``<hex>  <name>`` line per file, sorted by name."""
    lines = [
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
        for path in sorted(paths, key=lambda path: path.name)
    ]
    return "".join(lines)


def _tar_members(data: bytes) -> Iterator[tuple[str, str]]:
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for info in archive:
            content = b""
            if info.isfile():
                extracted = archive.extractfile(info)
                content = extracted.read() if extracted is not None else b""
            meta = f"{info.type!r} {info.mode:o} {info.mtime} {info.uid} {info.gid} {info.uname}"
            yield info.name, f"{meta} {info.gname} {hashlib.sha256(content).hexdigest()}"


def _zip_members(data: bytes) -> Iterator[tuple[str, str]]:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for info in archive.infolist():
            digest = hashlib.sha256(archive.read(info)).hexdigest()
            meta = f"{info.date_time} {info.external_attr:x} {info.create_system} {info.extra!r}"
            yield info.filename.rstrip("/"), f"{meta} {info.compress_type} {digest}"


def first_difference(first: Path, second: Path) -> str | None:
    """``None`` if both files are byte-identical, else the first differing entry (EC-8)."""
    a, b = first.read_bytes(), second.read_bytes()
    if a == b:
        return None
    members = _zip_members if first.name.endswith(".zip") else _tar_members
    left, right = list(members(a)), list(members(b))
    for (name_a, meta_a), (name_b, meta_b) in zip(left, right, strict=False):
        if name_a != name_b:
            return f"entry {name_a} in the first build, {name_b} in the second"
        if meta_a != meta_b:
            return f"entry {name_a} differs ({meta_a} / {meta_b})"
    if len(left) != len(right):
        longer = left if len(left) > len(right) else right
        return f"entry {longer[min(len(left), len(right))][0]} is only in one build"
    return "the entries are equal but the archive bytes differ (compression or headers)"


def build_twice(repo: Path, rev: str, version: str, out: Path) -> tuple[Path, Path]:
    """Build both archives into ``out`` and once more into a temporary directory, and fail
    with the first differing entry if the two builds are not byte-identical (AC-5, EC-8)."""
    paths = build(repo, rev, version, out)
    with tempfile.TemporaryDirectory(prefix="off-conformance-rebuild-") as temporary:
        again = build(repo, rev, version, Path(temporary))
        for path, other in zip(paths, again, strict=True):
            difference = first_difference(path, other)
            if difference is not None:
                raise ArchiveError(f"{path.name}: the two builds differ: {difference}")
    return paths
