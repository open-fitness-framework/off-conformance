"""PROJ-13: the reproducible release archives (AC-4, AC-5, AC-7, EC-8)."""

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from off_conformance.release import archive, gitio
from off_conformance.release.archive import ArchiveError, Entry
from release_support import REQUIRES_GIT_CHECKOUT, ROOT, suite_repo

VERSION = "0.3.0.dev1"
TOP = f"off-conformance-{VERSION}"


def _tar(path: Path) -> dict[str, tarfile.TarInfo]:
    with tarfile.open(path, "r:gz") as opened:
        return {info.name: info for info in opened.getmembers()}


def _zip(path: Path) -> dict[str, zipfile.ZipInfo]:
    with zipfile.ZipFile(path) as opened:
        return {info.filename.rstrip("/"): info for info in opened.infolist()}


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, int]:
    """Both archives of the small example suite, built twice and compared."""
    base = tmp_path_factory.mktemp("archive")
    repo = suite_repo(base / "repo")
    repo.write("uncommitted.txt", "not in the archive\n")
    tar_path, zip_path = archive.build_twice(repo.path, "HEAD", VERSION, base / "dist")
    return tar_path, zip_path, gitio.commit_time(repo.path, "HEAD")


def test_names_and_top_level_folder(built: tuple[Path, Path, int]) -> None:
    """AC-4: off-conformance-<version>.tar.gz and .zip with one top-level folder."""
    tar_path, zip_path, _time = built
    assert (tar_path.name, zip_path.name) == (f"{TOP}.tar.gz", f"{TOP}.zip")
    for names in (_tar(tar_path), _zip(zip_path)):
        assert {name.split("/")[0] for name in names} == {TOP}


def test_content_is_the_tree_without_factory_folders_plus_generated_and_version(
    built: tuple[Path, Path, int],
) -> None:
    """AC-4: committed files except features/, .factory/, .github/; generated files; VERSION."""
    tar_path, zip_path, _time = built
    names = set(_tar(tar_path))
    assert set(_zip(zip_path)) == names
    assert f"{TOP}/LICENSE" in names
    assert f"{TOP}/CHANGELOG.md" in names
    assert f"{TOP}/scripts/tool.sh" in names
    assert not any(
        name.split("/")[1] in ("features", ".factory", ".github", "uncommitted.txt", ".git")
        for name in names
        if "/" in name
    )
    assert any(name.endswith(".jws") for name in names)
    assert any("/keys/TEST-ONLY-" in name for name in names)
    with tarfile.open(tar_path, "r:gz") as opened:
        member = opened.extractfile(f"{TOP}/VERSION")
        assert member is not None
        assert member.read() == f"{VERSION}\n".encode()


def test_entries_are_sorted_with_fixed_metadata(built: tuple[Path, Path, int]) -> None:
    """AC-5: sorted entries, the commit time, fixed modes and owner, Unix zip attributes."""
    tar_path, zip_path, commit_time = built
    infos = list(_tar(tar_path).values())
    assert [info.name.split("/") for info in infos] == sorted(
        info.name.split("/") for info in infos
    )
    for info in infos:
        assert info.mtime == commit_time
        assert (info.uid, info.gid, info.uname, info.gname) == (0, 0, "", "")
        expected = 0o755 if info.isdir() or info.name.endswith("tool.sh") else 0o644
        assert info.mode == expected, info.name
    for name, zip_info in _zip(zip_path).items():
        assert zip_info.create_system == 3
        mode = (zip_info.external_attr >> 16) & 0o777
        expected = 0o755 if zip_info.is_dir() or name.endswith("tool.sh") else 0o644
        assert mode == expected, name
        assert zip_info.extra == b""
    raw = tar_path.read_bytes()
    assert int.from_bytes(raw[4:8], "little") == commit_time  # gzip MTIME
    assert raw[3] & 0x08 == 0  # no file name in the gzip header


def test_two_builds_are_byte_identical(built: tuple[Path, Path, int], tmp_path: Path) -> None:
    """AC-5: a second build of the same commit gives the same bytes."""
    tar_path, zip_path, _time = built
    repo_path = tar_path.parent.parent / "repo"
    again = archive.build(repo_path, "HEAD", VERSION, tmp_path)
    assert again[0].read_bytes() == tar_path.read_bytes()
    assert again[1].read_bytes() == zip_path.read_bytes()


def test_sha256sums(built: tuple[Path, Path, int]) -> None:
    """SHA256SUMS: one line per archive, sorted by name, two spaces as sha256sum writes it."""
    tar_path, zip_path, _time = built
    lines = archive.sha256sums([zip_path, tar_path]).splitlines()
    assert [line.split("  ")[1] for line in lines] == [tar_path.name, zip_path.name]
    assert all(len(line.split("  ")[0]) == 64 for line in lines)


def _entries(data: bytes = b"a") -> list[Entry]:
    return [Entry("top", None, 0o755), Entry("top/a.txt", data, 0o644)]


@pytest.mark.parametrize(
    ("suffix", "pack"),
    [(".tar.gz", archive.tar_gz), (".zip", archive.zip_bytes)],
)
def test_first_difference_names_the_entry(tmp_path: Path, suffix: str, pack: object) -> None:
    """EC-8: two builds that differ name the first differing entry."""
    assert callable(pack)
    first, second = tmp_path / f"a{suffix}", tmp_path / f"b{suffix}"
    first.write_bytes(pack(_entries(), 1_800_000_000))
    second.write_bytes(pack(_entries(), 1_800_000_000))
    assert archive.first_difference(first, second) is None
    second.write_bytes(pack(_entries(b"b"), 1_800_000_000))
    assert archive.first_difference(first, second) is not None
    assert "entry top/a.txt differs" in str(archive.first_difference(first, second))
    second.write_bytes(pack([*_entries(), Entry("top/b.txt", b"", 0o644)], 1_800_000_000))
    assert archive.first_difference(first, second) == "entry top/b.txt is only in one build"
    second.write_bytes(pack([Entry("other", None, 0o755)], 1_800_000_000))
    difference = archive.first_difference(first, second)
    assert difference == "entry top in the first build, other in the second"


def test_first_difference_of_equal_entries_with_other_bytes(tmp_path: Path) -> None:
    """EC-8: same entries but different archive bytes (compression) are reported as such."""
    first, second = tmp_path / "a.tar.gz", tmp_path / "b.tar.gz"
    first.write_bytes(archive.tar_gz(_entries(), 1_800_000_000))
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz", compresslevel=1) as opened:
        for entry in _entries():
            info = tarfile.TarInfo(entry.name)
            info.mtime, info.mode = 1_800_000_000, entry.mode
            if entry.data is None:
                info.type = tarfile.DIRTYPE
                opened.addfile(info)
            else:
                info.size = len(entry.data)
                opened.addfile(info, io.BytesIO(entry.data))
    second.write_bytes(raw.getvalue())
    assert "bytes differ" in str(archive.first_difference(first, second))


def test_build_twice_fails_when_the_builds_differ(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-8: the release fails naming the first differing entry."""
    repo = suite_repo(tmp_path / "repo")
    calls: list[int] = []
    original = archive.collect

    def changing(target: Path, root: str, modes: dict[str, int]) -> list[Entry]:
        calls.append(1)
        if len(calls) == 2:
            (target / "VERSION").write_bytes(b"other\n")
        return original(target, root, modes)

    monkeypatch.setattr(archive, "collect", changing)
    with pytest.raises(ArchiveError, match=f"entry {TOP}/VERSION differs"):
        archive.build_twice(repo.path, "HEAD", VERSION, tmp_path / "dist")


def test_generate_errors_stop_the_build(tmp_path: Path) -> None:
    """A suite that does not generate cannot be archived."""
    repo = suite_repo(tmp_path / "repo")
    manifest = next((repo.path / "cases").glob("*/*/src/manifest.json"))
    manifest.write_text("{", encoding="utf-8")
    repo.commit("broken")
    with pytest.raises(ArchiveError, match="off-conformance generate failed"):
        archive.build(repo.path, "HEAD", VERSION, tmp_path / "dist")


def test_symbolic_links_are_rejected(tmp_path: Path) -> None:
    """A release holds plain files only."""
    repo = suite_repo(tmp_path / "repo")
    oid = repo.git("hash-object", "-w", "LICENSE").strip()
    repo.git("update-index", "--add", "--cacheinfo", f"120000,{oid},link")
    repo.git("commit", "--quiet", "-m", "link")
    with pytest.raises(gitio.GitError, match="link: unsupported entry 120000"):
        gitio.tree(repo.path, "HEAD")


@REQUIRES_GIT_CHECKOUT
def test_archive_of_the_suite(tmp_path: Path) -> None:
    """AC-4, AC-7: the archive of the suite holds LICENSE, LICENSE-DATA, the vendored notices
    and every generated file, and nothing outside the listed content."""
    tar_path, zip_path = archive.build(ROOT, "HEAD", VERSION, tmp_path)
    names = set(_tar(tar_path))
    assert set(_zip(zip_path)) == names
    committed = {
        f"{TOP}/{entry.path}" for entry in gitio.tree(ROOT, "HEAD") if archive.included(entry.path)
    }
    for required in (
        "LICENSE",
        "LICENSE-DATA",
        "VERSION",
        "vendor/off-specification/LICENSE",
        "vendor/off-specification/SOURCE.md",
        "vendor/off-specification/SHA256SUMS",
    ):
        assert f"{TOP}/{required}" in names, required
    files = {name for name, info in _tar(tar_path).items() if info.isfile()}
    generated = files - committed - {f"{TOP}/VERSION"}
    assert generated, "generate wrote no file"
    for name in generated:
        relative = name.split("/", 1)[1]
        assert relative.startswith("cases/"), name
        assert "/src/" not in relative, name
    assert any(name.endswith(".jwt") for name in generated)
    assert any("/keys/TEST-ONLY-" in name for name in generated)
    for name in names:
        parts = name.split("/")
        assert len(parts) == 1 or parts[1] not in (
            "features",
            ".factory",
            ".github",
            ".git",
            ".venv",
            "reports",
        )
        assert not {"__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"} & set(parts)
        assert parts[-1] not in (".coverage", "coverage.xml")
