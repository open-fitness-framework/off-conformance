"""Helpers for the tests of the release tooling (PROJ-13): small git repositories."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
"""The repository of the suite."""
EXAMPLE_SUITE = Path(__file__).parent / "examples" / "valid"
"""A small valid suite (one case per class) to build archives from."""

REQUIRES_GIT_CHECKOUT = pytest.mark.skipif(
    not (ROOT / ".git").exists() or shutil.which("git") is None,
    reason="needs a git checkout of the suite (not an unpacked release archive)",
)
"""Skips a test that reads the suite's own git history."""

CHANGELOG = """# Changelog

## [Unreleased]

## [0.3.0.dev2] - 2026-12-10

### Changed

- Second release.

## [0.3.0.dev1] - 2026-12-04

### Added

- First release.
"""

PYPROJECT = """[project]
name = "off-conformance"
version = "0.3.0.dev1"
"""

LOCK = """version = 1

[[package]]
name = "cryptography"
version = "46.0.0"

[[package]]
name = "off-conformance"
version = "0.3.0.dev1"
source = { editable = "." }
"""


class GitRepo:
    """A git repository in a temporary directory with helpers to write, commit and tag."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True, exist_ok=True)
        self.git("init", "--quiet", "--initial-branch=main")

    def git(self, *args: str) -> str:
        """Run git in the repository; returns its standard output."""
        completed = subprocess.run(  # noqa: S603 - test helper with fixed arguments
            [  # noqa: S607 - git from PATH
                "git",
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "tag.gpgsign=false",
                "-c",
                "core.autocrlf=false",
                *args,
            ],
            cwd=self.path,
            capture_output=True,
            text=True,
            check=True,
            env={"GIT_COMMITTER_DATE": "2026-12-04T12:00:00+00:00", **_env()},
        )
        return completed.stdout

    def write(self, path: str, data: str | bytes) -> Path:
        """Write a file (``str`` as UTF-8 with ``\\n``)."""
        target = self.path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode() if isinstance(data, str) else data)
        return target

    def remove(self, path: str) -> None:
        """Remove a file or directory from the working tree."""
        target = self.path / path
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()

    def commit(self, message: str = "change") -> str:
        """Commit everything; returns the commit id."""
        self.git("add", "--all")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def tag(self, name: str, rev: str = "HEAD") -> None:
        """Create a lightweight tag."""
        self.git("tag", name, rev)


def _env() -> dict[str, str]:
    return {
        key: value
        for key, value in os.environ.items()
        if not key.startswith("GIT_") or key == "GIT_EXEC_PATH"
    }


def project_repo(path: Path) -> GitRepo:
    """A repository with pyproject.toml, uv.lock and CHANGELOG.md at 0.3.0.dev1."""
    repo = GitRepo(path)
    repo.write("pyproject.toml", PYPROJECT)
    repo.write("uv.lock", LOCK)
    repo.write("CHANGELOG.md", CHANGELOG)
    return repo


def suite_repo(path: Path) -> GitRepo:
    """A project repository that also holds the small example suite and the excluded folders,
    committed (``scripts/tool.sh`` executable in git)."""
    repo = project_repo(path)
    ignore = shutil.ignore_patterns("*.jws", "*.jwt", "keys")
    shutil.copytree(EXAMPLE_SUITE / "cases", path / "cases", ignore=ignore)
    shutil.copytree(EXAMPLE_SUITE / "fixtures", path / "fixtures", ignore=ignore)
    repo.write("LICENSE", "license\n")
    repo.write("features/INDEX.md", "features\n")
    repo.write(".factory/setup.json", "{}\n")
    repo.write(".github/workflows/ci.yml", "name: CI\n")
    repo.write("scripts/tool.sh", "#!/bin/sh\n")
    repo.git("add", "--all")
    repo.git("update-index", "--chmod=+x", "scripts/tool.sh")
    repo.git("commit", "--quiet", "-m", "suite")
    return repo
