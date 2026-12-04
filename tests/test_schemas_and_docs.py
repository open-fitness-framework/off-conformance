"""Schemas and the case format document (PROJ-3 AC-1, AC-2, AC-3)."""

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from helpers import CASES, EXAMPLES, GENERATOR_EXAMPLES, REQUIRES_SYMLINKS, Suite
from off_conformance.findings import RULES
from off_conformance.jsonio import format_json, parse_json
from off_conformance.paths import PathIssue, PathProblem, locate, path_syntax_problem
from off_conformance.schemas import ARTIFACTS_SCHEMA, CASE_SCHEMA, SCHEMA_DIR, json_type

REPO = Path(__file__).resolve().parents[1]
DOC = (REPO / "docs" / "case-format.md").read_text(encoding="utf-8")


def _refs(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for name, member in value.items():
            if name == "$ref" and isinstance(member, str):
                yield member
            yield from _refs(member)
    elif isinstance(value, list):
        for item in value:
            yield from _refs(item)


@pytest.mark.parametrize(
    "name", [CASE_SCHEMA, ARTIFACTS_SCHEMA, "statements.schema.json", "coverage.schema.json"]
)
def test_schema_is_valid_2020_12_without_remote_refs(name: str) -> None:
    """AC-1."""
    schema = json.loads((REPO / "schema" / name).read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    Draft202012Validator.check_schema(schema)
    refs = list(_refs(schema))
    assert refs
    assert all(ref.startswith("#/") for ref in refs)


def test_check_reads_the_committed_schemas() -> None:
    assert SCHEMA_DIR == REPO / "schema"


def test_schema_codes_are_the_core_code_list() -> None:
    schema = json.loads((REPO / "schema" / CASE_SCHEMA).read_text(encoding="utf-8"))
    codes = schema["$defs"]["code"]["enum"]
    assert len(codes) == len(set(codes)) == 33
    for code in codes:
        assert f"`{code}`" in DOC


def _doc_examples() -> dict[str, str]:
    pattern = r"### 8\.\d Example: `([a-z-]+)`\n\n`cases/[^`]+`:\n\n```json\n(.*?)```"
    return dict(re.findall(pattern, DOC, flags=re.DOTALL))


def test_doc_has_one_example_per_class_identical_to_a_passing_case(tmp_path: Path) -> None:
    """AC-2: every example is a complete case.json that passes check."""
    examples = _doc_examples()
    assert sorted(examples) == sorted(CASES)
    for cls, text in examples.items():
        committed = (EXAMPLES / "cases" / cls / CASES[cls] / "case.json").read_text("utf-8")
        assert text == committed
    suite = Suite.create(tmp_path / "suite")
    assert suite.findings() == ()


def _raw_sources(suite: Path) -> set[Path]:
    raw: set[Path] = set()
    for manifest in suite.glob("cases/*/*/src/manifest.json"):
        for entry in json.loads(manifest.read_text(encoding="utf-8"))["artifacts"]:
            if entry.get("raw"):
                raw.add(manifest.parent / entry["source"])
                raw.add(manifest.parent.parent / entry["output"])
    return raw


@pytest.mark.parametrize("suite", [EXAMPLES, GENERATOR_EXAMPLES], ids=["valid", "generator"])
def test_examples_follow_the_committed_file_layout(suite: Path) -> None:
    """docs/design-system.md: UTF-8, 2-space indentation, trailing newline (raw sources and
    their outputs are byte-level examples and exempt)."""
    raw = _raw_sources(suite)
    for path in sorted(suite.rglob("*.json")):
        if path in raw or "TEST-ONLY-" in path.name:
            continue
        data = path.read_bytes()
        assert format_json(parse_json(data)) == data, path


def test_doc_lists_every_rule() -> None:
    """AC-2: every rule of check is documented."""
    for rule in RULES:
        assert f"| `{rule}` |" in DOC


@pytest.mark.parametrize(
    "term",
    [
        "schema/case.schema.json",
        "schema/artifacts.schema.json",
        "LICENSE-DATA",
        "CC BY-SA 4.0",
        "cases/\n  core-evaluator/<id>/case.json",
        "256 KiB",
        "at most 16",
        "8 KiB",
        "40 characters",
        "mustInclude",
        "mustNotInclude",
        "exact set",
        "JCS",
        "requiresDomainSupport",
        "replacedBy",
        "withdrawnReason",
        "off-conformance check",
    ],
)
def test_doc_names_what_a_third_party_needs(term: str) -> None:
    """AC-3."""
    assert term in DOC


@pytest.mark.parametrize(
    "path", ["a.json", "sub/dir/a.json", "a..b.json", ".hidden/a.json", "a b.json"]
)
def test_valid_index_paths(path: str) -> None:
    assert path_syntax_problem(path) is None


def test_locate_reports_missing_parent_directory(tmp_path: Path) -> None:
    result = locate(tmp_path, "missing/a.json")
    assert isinstance(result, PathIssue)
    assert result.problem is PathProblem.MISSING


@REQUIRES_SYMLINKS
def test_locate_follows_symlinks_inside_the_case(tmp_path: Path) -> None:
    (tmp_path / "real.json").write_text("{}")
    (tmp_path / "link.json").symlink_to(tmp_path / "real.json")
    assert locate(tmp_path, "link.json") == tmp_path / "link.json"


@REQUIRES_SYMLINKS
def test_locate_symlink_loop_is_unreadable(tmp_path: Path) -> None:
    (tmp_path / "loop").symlink_to(tmp_path / "loop")
    result = locate(tmp_path, "loop")
    assert isinstance(result, PathIssue)
    assert result.problem in (PathProblem.UNREADABLE, PathProblem.NOT_A_FILE)


@pytest.mark.parametrize(
    ("value", "name"),
    [
        ({}, "object"),
        ([], "array"),
        ("", "string"),
        (True, "boolean"),
        (None, "null"),
        (1, "number"),
    ],
)
def test_json_type_names(value: object, name: str) -> None:
    assert json_type(value) == name


def _annotations(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        rule = value.get("x-rule")
        if isinstance(rule, str):
            yield rule
        for member in value.values():
            yield from _annotations(member)
    elif isinstance(value, list):
        for item in value:
            yield from _annotations(item)


@pytest.mark.parametrize("name", [CASE_SCHEMA, ARTIFACTS_SCHEMA, "statements.schema.json"])
def test_schema_rules_are_known(name: str) -> None:
    schema = json.loads((REPO / "schema" / name).read_text(encoding="utf-8"))
    assert set(_annotations(schema)) <= set(RULES)
