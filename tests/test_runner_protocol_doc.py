"""The protocol document and the result schemas (PROJ-5 AC-1 to AC-3)."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from off_conformance.protocol import (
    DECISION_SCHEMA,
    INFO_SCHEMA,
    PROTOCOL_VERSION,
    SUMMARY_SCHEMA,
    VALIDATE_SCHEMA,
    VERIFY_SCHEMA,
    HarnessFailure,
    check_schema,
)
from off_conformance.schemas import validator

REPO = Path(__file__).resolve().parents[1]
DOC = (REPO / "docs" / "adapter-protocol.md").read_text(encoding="utf-8")
SCHEMAS = [INFO_SCHEMA, VERIFY_SCHEMA, VALIDATE_SCHEMA, DECISION_SCHEMA, SUMMARY_SCHEMA]


def test_document_is_version_1_and_covers_every_topic() -> None:
    """AC-1."""
    assert "**Protocol version 1.**" in DOC
    assert PROTOCOL_VERSION == 1
    for command in ("evaluate", "verify", "validate", "sign"):
        assert f"`{command} --case <dir> --out <file>`" in DOC
    assert "`info --out <file>`" in DOC
    for heading in (
        "## 2. Process",
        "## 3. Exit codes",
        "## 4. Inputs",
        "## 5. Definition support",
        "## 6. Results",
        "### 6.1 `evaluate`",
        "### 6.2 `verify`",
        "### 6.3 `validate`",
        "### 6.4 `sign`",
        "### 6.5 `info`",
        "## 10. Versioning",
        "## History",
    ):
        assert heading in DOC, heading
    assert "**Timeout:**" in DOC
    assert "**No network.**" in DOC
    assert "RFC 8785 JCS" in DOC
    assert "`genericSupport`" in DOC
    assert "`supportedDefinitions`" in DOC
    history = DOC.split("## History", 1)[1]
    assert re.search(r"^\| 0 \|.*#3", history, flags=re.MULTILINE)
    assert re.search(r"^\| 1 \|.*protocolVersion", history, flags=re.MULTILINE)


def _refs(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for name, member in value.items():
            if name == "$ref" and isinstance(member, str):
                yield member
            yield from _refs(member)
    elif isinstance(value, list):
        for item in value:
            yield from _refs(item)


@pytest.mark.parametrize("name", SCHEMAS)
def test_schema_is_valid_2020_12_without_remote_refs(name: str) -> None:
    """AC-2."""
    schema = json.loads((REPO / "schema" / name).read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    Draft202012Validator.check_schema(schema)
    assert all(ref.startswith("#/") for ref in _refs(schema))
    assert f"schema/{name}" in DOC or name in DOC


def _examples() -> list[tuple[str, str]]:
    return re.findall(r"<!-- example: ([a-z-]+\.schema\.json) -->\n```json\n(.*?)\n```", DOC)


def test_document_examples_validate_against_their_schemas() -> None:
    """AC-3: every result example in the document validates (and is JCS)."""
    examples = _examples()
    assert {name for name, _text in examples} == {
        INFO_SCHEMA,
        VERIFY_SCHEMA,
        VALIDATE_SCHEMA,
        DECISION_SCHEMA,
    }
    for name, text in examples:
        value = json.loads(text)
        assert list(validator(name).iter_errors(value)) == [], (name, text)
        assert json.dumps(value, separators=(",", ":"), sort_keys=True) == text


@pytest.mark.parametrize(
    ("schema", "value"),
    [
        (VERIFY_SCHEMA, {"accepted": False}),
        (VERIFY_SCHEMA, {"accepted": "no"}),
        (VALIDATE_SCHEMA, {"valid": False}),
        (VALIDATE_SCHEMA, {"valid": False, "errors": [{"pointer": "/a"}]}),
        (INFO_SCHEMA, {"name": "x"}),
        (DECISION_SCHEMA, {"type": "FitnessDecision"}),
    ],
)
def test_schemas_reject_missing_or_mistyped_members(schema: str, value: object) -> None:
    with pytest.raises(HarnessFailure, match="missing or mistyped protocol member"):
        check_schema(schema, value)


def test_schemas_allow_unknown_members() -> None:
    check_schema(VERIFY_SCHEMA, {"accepted": True, "x-extra": 1})
    check_schema(VALIDATE_SCHEMA, {"valid": True, "x-extra": 1})
