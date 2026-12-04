"""docs/generator.md and the repository files of the generator (PROJ-4 AC-32, AC-33, EC-11)."""

import json
import re
from pathlib import Path

import pytest

from helpers import EXAMPLES
from off_conformance.jsonio import parse_json
from off_conformance.manifest import parse_manifest
from off_conformance.operations import CATALOGUE, Stage

REPO = Path(__file__).resolve().parents[1]
DOC = (REPO / "docs" / "generator.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "term",
    [
        "src/manifest.json",
        "`credentialOutput`",
        "`raw`",
        "`index`",
        "fixtures:<path>",
        "@digest:<output>",
        "@key:<name>.x",
        "`@@`",
        'int(SHA-256("off-conformance test key: " + name)) mod n',
        "`/1`, `/2`",
        "`rfc6979`",
        "`label:<text>`",
        "`short-r`",
        "`short-s`",
        "two-space indentation",
        "LF line endings",
        "one final newline",
        "Committed and generated",
        "off-conformance generate [<suite dir>] [--case <id>]... [--out <dir>]",
        "off-conformance check [<suite dir>] [--case <id>]...",
        "$ off-conformance generate",
        "$ off-conformance check",
    ],
)
def test_doc_describes(term: str) -> None:
    """AC-33."""
    assert term in DOC


def test_doc_lists_every_operation_with_its_stage() -> None:
    """AC-33."""
    found = {
        name: stage
        for stage, name in re.findall(
            r"^\| (before|after) \| `([a-z0-9-]+)` \|", DOC, flags=re.MULTILINE
        )
    }
    assert found == {name: spec.stage.value for name, spec in CATALOGUE.items()}
    assert {Stage.BEFORE.value, Stage.AFTER.value} == set(found.values())


def test_doc_examples_are_valid() -> None:
    """AC-33: the manifest example is the committed one; the sign examples are valid."""
    blocks = re.findall(r"```json\n(.*?)```", DOC, flags=re.DOTALL)
    manifest = (
        EXAMPLES / "cases/core-verifier/verifier-invalid-time-001/src/manifest.json"
    ).read_text(encoding="utf-8")
    assert blocks[0] == manifest
    issuer = REPO / "cases/core-issuer/issuer-e2e-appendix-a-report-001/src/manifest.json"
    assert blocks[-1] == issuer.read_text(encoding="utf-8")  # PROJ-11, section 10
    for block in blocks[1:-1]:
        sign = json.loads("{" + block + "}")["sign"]
        document = {
            "artifacts": [
                {"id": "https://x.example/r", "source": "c.json", "output": "r.jwt", "sign": sign}
            ]
        }
        entries, problems = parse_manifest(
            parse_json(json.dumps(document).encode()), "core-verifier"
        )
        assert problems == []
        assert len(entries) == 1


def test_operations_runbook_names_the_generator() -> None:
    """EC-11."""
    operations = (REPO / "docs" / "operations.md").read_text(encoding="utf-8")
    assert "cryptography" in operations
    assert "every signed output" in operations


def test_gitignore_patterns() -> None:
    """AC-32."""
    lines = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    for pattern in ("**/cases/**/*.jws", "**/cases/**/*.jwt", "**/cases/**/keys/TEST-ONLY-*"):
        assert pattern in lines
