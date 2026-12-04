"""The version scheme of the suite and the version in ``pyproject.toml``, ``uv.lock`` and
``CHANGELOG.md`` (PROJ-13).

One PEP 440 version string is the git tag, the package version, the archive's ``VERSION`` file
and part of the archive names. While the tracked specification version is ``A.B-draft`` the
versions are ``A.B.0.devN``; once it is ``A.B.C`` they are ``A.B.C`` and ``A.B.C.postN``.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from off_conformance._version import SPEC_VERSION

_VERSION = re.compile(
    r"(?P<major>0|[1-9][0-9]*)\.(?P<minor>0|[1-9][0-9]*)\.(?P<micro>0|[1-9][0-9]*)"
    r"(?:\.(?P<kind>dev|post)(?P<number>[1-9][0-9]*))?"
)
_DRAFT_SPEC = re.compile(r"(?P<major>0|[1-9][0-9]*)\.(?P<minor>0|[1-9][0-9]*)-draft")
_FINAL_SPEC = re.compile(
    r"(?P<major>0|[1-9][0-9]*)\.(?P<minor>0|[1-9][0-9]*)\.(?P<micro>0|[1-9][0-9]*)"
)
_PYPROJECT_VERSION = re.compile(r'^version = "(?P<version>[^"]*)"$', re.MULTILINE)
_LOCK_ENTRY = re.compile(
    r'(?P<head>^\[\[package\]\]\nname = "off-conformance"\nversion = ")'
    r'(?P<version>[^"]*)(?P<tail>")',
    re.MULTILINE,
)
_CHANGELOG_HEADING = re.compile(r"^## \[(?P<name>[^\]]+)\](?: - \d{4}-\d{2}-\d{2})?[ \t]*$")
_KIND_RANK = {"dev": 0, None: 1, "post": 2}


class VersionError(Exception):
    """A version, ``pyproject.toml``, ``uv.lock`` or ``CHANGELOG.md`` problem, with a message."""


@dataclass(frozen=True, order=True)
class Version:
    """A version of the scheme, ordered like PEP 440 (``.devN`` < final < ``.postN``)."""

    key: tuple[int, int, int, int, int]
    text: str

    @property
    def release(self) -> tuple[int, int, int]:
        """The release segment ``(major, minor, micro)``."""
        return self.key[0], self.key[1], self.key[2]


def parse(text: str) -> Version | None:
    """The version ``text`` if it has the form ``X.Y.Z``, ``X.Y.Z.devN`` or ``X.Y.Z.postN``."""
    match = _VERSION.fullmatch(text)
    if match is None:
        return None
    kind = match["kind"]
    number = int(match["number"]) if match["number"] else 0
    key = (int(match["major"]), int(match["minor"]), int(match["micro"]), _KIND_RANK[kind], number)
    return Version(key, text)


def scheme_error(text: str, spec_version: str = SPEC_VERSION) -> str | None:
    """Why ``text`` is not a version of the scheme for ``spec_version``, or ``None``."""
    version = parse(text)
    draft = _DRAFT_SPEC.fullmatch(spec_version)
    if draft is not None:
        expected = f"{draft['major']}.{draft['minor']}.0.devN"
        release = (int(draft["major"]), int(draft["minor"]), 0)
        allowed = version is not None and version.key[3] == 0
    else:
        final = _FINAL_SPEC.fullmatch(spec_version)
        if final is None:
            return f"the specification version {spec_version!r} has no version scheme"
        expected = f"{spec_version} or {spec_version}.postN"
        release = (int(final["major"]), int(final["minor"]), int(final["micro"]))
        allowed = version is not None and version.key[3] != 0
    if version is None or not allowed or version.release != release:
        return (
            f"{text!r} is not a version of the scheme: the specification is {spec_version}, so "
            f"the version must be {expected} (N = 1, 2, …; PEP 440, no 'v' prefix)"
        )
    return None


def previous_release(version: str, tag_names: list[str]) -> str | None:
    """The highest tag of the version form that is lower than ``version``."""
    current = parse(version)
    if current is None:
        return None
    lower = [tag for tag in map(parse, tag_names) if tag is not None and tag < current]
    return max(lower).text if lower else None


def pyproject_version(text: str) -> str:
    """The ``version`` of the ``[project]`` table of ``pyproject.toml``."""
    match = _PYPROJECT_VERSION.search(text)
    if match is None:
        raise VersionError("pyproject.toml has no line 'version = \"…\"'")
    return match["version"]


def changelog_section(text: str, version: str) -> str | None:
    """The body of the ``## [version]`` section of ``CHANGELOG.md`` (without the heading), or
    ``None`` if there is no such section."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        heading = _CHANGELOG_HEADING.match(line)
        if heading is None or heading["name"] != version:
            continue
        body: list[str] = []
        for following in lines[index + 1 :]:
            if following.startswith("## "):
                break
            body.append(following)
        return "\n".join(body).strip("\n") + "\n"
    return None


def set_version(root: Path, version: str, spec_version: str = SPEC_VERSION) -> list[str]:
    """Set ``version`` in ``pyproject.toml`` and ``uv.lock`` of ``root``.

    Checks the scheme and the ``CHANGELOG.md`` section first and changes nothing if one fails.
    Returns the files that were changed.
    """
    error = scheme_error(version, spec_version)
    if error is not None:
        raise VersionError(error)
    changelog = root / "CHANGELOG.md"
    try:
        log = changelog.read_text(encoding="utf-8")
    except OSError as error_:
        raise VersionError(f"CHANGELOG.md cannot be read: {error_}") from error_
    if changelog_section(log, version) is None:
        raise VersionError(
            f"CHANGELOG.md has no section for {version}: add a heading "
            f"'## [{version}] - YYYY-MM-DD' (Keep a Changelog) with the changes of the release"
        )
    pyproject = root / "pyproject.toml"
    lock = root / "uv.lock"
    project_text = pyproject.read_text(encoding="utf-8")
    pyproject_version(project_text)
    lock_text = lock.read_text(encoding="utf-8")
    if _LOCK_ENTRY.search(lock_text) is None:
        raise VersionError("uv.lock has no entry for the package off-conformance")
    new_project = _PYPROJECT_VERSION.sub(f'version = "{version}"', project_text, count=1)
    new_lock = _LOCK_ENTRY.sub(rf"\g<head>{version}\g<tail>", lock_text, count=1)
    changed: list[str] = []
    for path, old, new in ((pyproject, project_text, new_project), (lock, lock_text, new_lock)):
        if new != old:
            path.write_bytes(new.encode("utf-8"))
            changed.append(path.name)
    return changed
