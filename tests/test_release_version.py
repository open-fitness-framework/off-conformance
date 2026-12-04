"""PROJ-13: the version scheme, CHANGELOG.md sections and the helper that sets the version
(AC-1, AC-2, EC-1)."""

import re
from pathlib import Path

import pytest

from off_conformance._version import SPEC_VERSION, TOOL_VERSION
from off_conformance.release import version
from off_conformance.release.version import VersionError
from release_support import CHANGELOG, LOCK, PYPROJECT, ROOT


@pytest.mark.parametrize("text", ["0.3.0.dev1", "0.3.0.dev2", "0.3.0.dev10"])
def test_draft_scheme_accepts_dev_versions(text: str) -> None:
    """While the specification is 0.3-draft, releases are 0.3.0.devN."""
    assert version.scheme_error(text, "0.3-draft") is None


@pytest.mark.parametrize(
    "text",
    [
        "v0.3.0.dev1",  # EC-1: no v prefix
        "0.3-draft.1",  # EC-1: the old tag form
        "0.3.0",  # final only once the specification is final
        "0.3.0.post1",
        "0.3.0.dev0",
        "0.3.0.dev01",
        "0.4.0.dev1",
        "0.3.1.dev1",
        "0.3.0.dev1 ",
        "0.3.0.rc1",
        "",
    ],
)
def test_draft_scheme_rejects_everything_else(text: str) -> None:
    """EC-1: anything but 0.3.0.devN is rejected with the expected form in the message."""
    error = version.scheme_error(text, "0.3-draft")
    assert error is not None
    assert "0.3.0.devN" in error
    assert "no 'v' prefix" in error


@pytest.mark.parametrize("text", ["0.3.0", "0.3.0.post1", "0.3.0.post12"])
def test_final_scheme_accepts_final_and_post(text: str) -> None:
    """Once the specification publishes 0.3.0, releases are 0.3.0 and 0.3.0.postN."""
    assert version.scheme_error(text, "0.3.0") is None


@pytest.mark.parametrize("text", ["0.3.0.dev1", "0.3.1", "0.3.0.post0", "1.0.0"])
def test_final_scheme_rejects_others(text: str) -> None:
    """A final specification has no dev versions and no other release segment."""
    error = version.scheme_error(text, "0.3.0")
    assert error is not None
    assert "0.3.0 or 0.3.0.postN" in error


def test_unknown_spec_version_has_no_scheme() -> None:
    """A specification version of another form cannot be released."""
    assert "has no version scheme" in str(version.scheme_error("0.3.0", "draft"))


def test_order_follows_pep_440() -> None:
    """dev < final < post, numbers compared as numbers."""
    texts = ["0.3.0.post2", "0.3.0", "0.3.0.dev10", "0.3.0.dev2", "0.3.0.post10", "0.4.0.dev1"]
    parsed = [version.parse(text) for text in texts]
    assert all(item is not None for item in parsed)
    ordered = sorted(item for item in parsed if item is not None)
    assert [item.text for item in ordered] == [
        "0.3.0.dev2",
        "0.3.0.dev10",
        "0.3.0",
        "0.3.0.post2",
        "0.3.0.post10",
        "0.4.0.dev1",
    ]
    assert version.parse("0.3-draft.1") is None


def test_previous_release_is_the_highest_lower_version_tag() -> None:
    """The previous release ignores other tags and versions that are not lower."""
    tags = ["0.3.0.dev1", "0.3.0.dev3", "0.3.0.dev12", "v0.3.0.dev4", "0.3-draft.9", "nightly"]
    assert version.previous_release("0.3.0.dev12", tags) == "0.3.0.dev3"
    assert version.previous_release("0.3.0.dev13", tags) == "0.3.0.dev12"
    assert version.previous_release("0.3.0", tags) == "0.3.0.dev12"
    assert version.previous_release("0.3.0.dev1", tags) is None
    assert version.previous_release("not-a-version", tags) is None


def test_changelog_section() -> None:
    """The body of a version's section, up to the next level-2 heading."""
    assert (
        version.changelog_section(CHANGELOG, "0.3.0.dev2") == "### Changed\n\n- Second release.\n"
    )
    assert version.changelog_section(CHANGELOG, "0.3.0.dev1") == "### Added\n\n- First release.\n"
    assert version.changelog_section(CHANGELOG, "Unreleased") == "\n"
    assert version.changelog_section(CHANGELOG, "0.3.0.dev3") is None
    assert version.changelog_section("## [0.3.0.dev1]\nText\n", "0.3.0.dev1") == "Text\n"


def _project(tmp_path: Path, changelog: str | None = CHANGELOG) -> Path:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT, encoding="utf-8")
    (tmp_path / "uv.lock").write_text(LOCK, encoding="utf-8")
    if changelog is not None:
        (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return tmp_path


def test_set_version_writes_pyproject_and_lock(tmp_path: Path) -> None:
    """AC-1: the helper sets the version in pyproject.toml and in the package entry of uv.lock."""
    root = _project(tmp_path)
    assert version.set_version(root, "0.3.0.dev2", "0.3-draft") == ["pyproject.toml", "uv.lock"]
    assert 'version = "0.3.0.dev2"' in (root / "pyproject.toml").read_text(encoding="utf-8")
    lock = (root / "uv.lock").read_text(encoding="utf-8")
    assert 'name = "off-conformance"\nversion = "0.3.0.dev2"' in lock
    assert 'name = "cryptography"\nversion = "46.0.0"' in lock
    assert version.set_version(root, "0.3.0.dev2", "0.3-draft") == []


@pytest.mark.parametrize(
    ("given", "changelog", "message"),
    [
        ("0.3-draft.2", CHANGELOG, "is not a version of the scheme"),
        ("0.3.0.dev3", CHANGELOG, "CHANGELOG.md has no section for 0.3.0.dev3"),
        ("0.3.0.dev2", None, "CHANGELOG.md cannot be read"),
    ],
)
def test_set_version_fails_and_changes_nothing(
    tmp_path: Path, given: str, changelog: str | None, message: str
) -> None:
    """AC-1: a version outside the scheme or without its CHANGELOG.md section changes nothing."""
    root = _project(tmp_path, changelog)
    with pytest.raises(VersionError, match=re.escape(message)):
        version.set_version(root, given, "0.3-draft")
    assert (root / "pyproject.toml").read_text(encoding="utf-8") == PYPROJECT
    assert (root / "uv.lock").read_text(encoding="utf-8") == LOCK


def test_set_version_needs_the_version_line_and_the_lock_entry(tmp_path: Path) -> None:
    """A pyproject.toml without a version or a uv.lock without the package is an error."""
    root = _project(tmp_path)
    (root / "uv.lock").write_text("version = 1\n", encoding="utf-8")
    with pytest.raises(VersionError, match=r"uv\.lock has no entry"):
        version.set_version(root, "0.3.0.dev2", "0.3-draft")
    (root / "pyproject.toml").write_text("[project]\n", encoding="utf-8")
    with pytest.raises(VersionError, match="no line 'version"):
        version.set_version(root, "0.3.0.dev2", "0.3-draft")


def test_the_repository_carries_one_version_of_the_scheme() -> None:
    """AC-2: pyproject.toml, uv.lock and --version carry the same version of the scheme
    (0.3.0.dev1 since PROJ-13), and CHANGELOG.md has its section and an Unreleased section."""
    current = version.pyproject_version((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    lock = (ROOT / "uv.lock").read_text(encoding="utf-8")
    assert f'name = "off-conformance"\nversion = "{current}"' in lock
    assert current == TOOL_VERSION
    assert SPEC_VERSION == "0.3-draft"
    assert version.scheme_error(current) is None
    log = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "keepachangelog.com" in log
    assert version.changelog_section(log, "Unreleased") is not None
    assert version.changelog_section(log, current) is not None
    section = version.changelog_section(log, "0.3.0.dev1")
    assert section is not None
    for name in ("core-evaluator", "core-verifier", "core-validator", "core-issuer", "0.3-draft"):
        assert name in section
    assert "without\nextensions" in section or "without extensions" in section


def test_no_document_names_the_old_tags() -> None:
    """AC-3: the documents describe the new scheme and no longer name 0.3-draft.N tags."""
    for name in ("docs/PRD.md", "docs/stack.md", "docs/operations.md", "CLAUDE.md", "README.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert re.search(r"0\.3-draft\.(N|[0-9])", text) is None, name
    for name in ("docs/stack.md", "docs/operations.md", "README.md"):
        assert "0.3.0.devN" in (ROOT / name).read_text(encoding="utf-8"), name
