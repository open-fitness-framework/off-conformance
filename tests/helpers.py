"""Helpers for the tests of ``off-conformance check``: the example suite and mutations of it."""

import hashlib
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

from off_conformance.findings import Finding
from off_conformance.generator import generate_suite
from off_conformance.suite_check import CheckResult, check_format

EXAMPLES = Path(__file__).parent / "examples" / "valid"
"""The committed example suite: one valid case per class (also the examples of the docs)."""
GENERATOR_EXAMPLES = Path(__file__).parent / "examples" / "generator"
"""The generator's example suite: one case per operation and per nonce mode."""

CASES = {
    "core-evaluator": "evaluator-expired-report-001",
    "core-verifier": "verifier-invalid-time-001",
    "core-validator": "validator-profile-unknown-member-001",
    "core-issuer": "issuer-report-credential-001",
}
"""Class → id of its example case."""

Json = Any


def _symlinks_supported() -> bool:
    """Whether this process may create symbolic links (on Windows only with extra rights)."""
    with tempfile.TemporaryDirectory() as directory:
        try:
            os.symlink(directory, Path(directory) / "link", target_is_directory=True)
        except (OSError, NotImplementedError):
            return False
    return True


SYMLINKS = _symlinks_supported()
"""Whether the tests can create symbolic links here."""

REQUIRES_SYMLINKS = pytest.mark.skipif(
    not SYMLINKS,
    reason="creating symbolic links needs Developer Mode or administrator rights on Windows",
)
"""Skips a test that creates symbolic links where that is not allowed."""


def posix_only(reason: str) -> pytest.MarkDecorator:
    """Skips a test on Windows, which lacks what it needs (``reason`` says what)."""
    return pytest.mark.skipif(sys.platform == "win32", reason=f"Windows has no {reason}")


def sha256(data: bytes) -> str:
    """Hex SHA-256 of ``data``."""
    return hashlib.sha256(data).hexdigest()


class Suite:
    """A writable copy of the example suite."""

    def __init__(self, root: Path) -> None:
        self.root = root

    @classmethod
    def create(cls, target: Path, source: Path = EXAMPLES, generate: bool = True) -> "Suite":
        """Copy the sources of an example suite to ``target`` and generate it.

        Only ``src/`` of every case and ``fixtures/`` are copied, so the copy is what a fresh
        checkout contains before ``generate`` (generated files in the working tree of the
        repository do not leak into tests).
        """
        copy_sources(source, target)
        if generate:
            result = generate_suite(target)
            assert not result.errors, result.errors
        return cls(target)

    def case_dir(self, cls: str) -> Path:
        """Directory of the example case of class ``cls``."""
        return self.root / "cases" / cls / CASES[cls]

    def path(self, cls: str, file: str = "case.json") -> Path:
        """A file of the example case of class ``cls``."""
        return self.case_dir(cls) / file

    def load(self, cls: str, file: str = "case.json") -> Json:
        """Parse a JSON file of the example case of class ``cls``."""
        return json.loads(self.path(cls, file).read_text(encoding="utf-8"))

    def save(self, cls: str, document: Json, file: str = "case.json") -> None:
        """Write a JSON file of the example case of class ``cls``."""
        text = json.dumps(document, indent=2, ensure_ascii=False) + "\n"
        self.path(cls, file).write_text(text, encoding="utf-8")

    def write(self, cls: str, file: str, data: bytes) -> None:
        """Write raw bytes to a file of the example case of class ``cls``."""
        path = self.path(cls, file)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def check(self, *cases: str) -> CheckResult:
        """Apply the PROJ-3 rules to this suite as it is on disk."""
        return check_format(self.root, cases)

    def findings(self, *cases: str) -> tuple[Finding, ...]:
        """The findings of ``check`` on this suite."""
        return self.check(*cases).findings


E2E_MARK = "-e2e-"
"""Part of every id of the PROJ-11 end-to-end cases, which use the vendored specification examples
(and therefore the specification's own example names, not only ``.example`` hosts)."""


def is_e2e(path: Path) -> bool:
    """Whether ``path`` is (or lies in) a PROJ-11 end-to-end case directory."""
    return any(E2E_MARK in part for part in path.parts)


def copy_sources(source: Path, target: Path) -> None:
    """Copy ``fixtures/``, the vendored examples and spec text (``vendor/``), the statement
    inventory (``inventory/``) and the ``src/`` directory of every case from ``source`` to
    ``target``."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ("fixtures", "vendor", "inventory"):
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name)
    for src in sorted((source / "cases").glob("*/*/src")):
        shutil.copytree(src, target / src.relative_to(source))


def ref(ident: str, data: bytes) -> Json:
    """An ArtifactRef for ``data``."""
    return {"id": ident, "digest": {"algorithm": "sha-256", "value": sha256(data)}}


INVENTORY = Path(__file__).parent.parent / "inventory" / "statements.json"
"""The committed statement inventory (PROJ-12)."""


def statement_sections(case: Json) -> set[str]:
    """The sections of the inventory statements a case names (PROJ-12). A case adds such a
    section to its ``specRefs`` when the statement decides its expected result."""
    inventory = json.loads(INVENTORY.read_bytes())
    sections = {s["id"]: s["section"] for s in inventory["statements"]}
    return {sections[ident] for ident in case.get("statements", [])}


def assert_deciding_sections(case: Json, expected: list[str]) -> None:
    """``specRefs`` starts with the ``expected`` sections of the case's own feature; every
    further reference is the section of a statement the case names (PROJ-12), without repeats."""
    sections = [ref["section"] for ref in case["specRefs"]]
    assert sections[: len(expected)] == expected, sections
    extra = sections[len(expected) :]
    assert len(set(sections)) == len(sections), sections
    assert set(extra) <= statement_sections(case), (extra, case.get("statements"))
