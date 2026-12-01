"""The JSON Schemas of ``case.json`` and ``artifacts.json`` and their findings.

Both schemas are JSON Schema 2020-12 and live in ``schema/`` of the source checkout. They are
validated without any remote retrieval: the validator gets an empty reference registry, and the
schemas use only local ``#/$defs`` references.

Schema parts carry the annotations ``x-rule`` (the rule of ``check``) and ``x-message`` (the
message, ``{value}`` is replaced by the offending value). Without them the rule follows from the
keyword.
"""

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError
from jsonschema.exceptions import SchemaError
from referencing import Registry

from off_conformance.findings import pointer, quote

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"
"""Directory of the schemas in the source checkout."""

CASE_SCHEMA = "case.schema.json"
ARTIFACTS_SCHEMA = "artifacts.schema.json"

_JSON_TYPES = {
    dict: "object",
    list: "array",
    str: "string",
    bool: "boolean",
    type(None): "null",
}


class SchemaUnavailableError(RuntimeError):
    """A schema of the suite is missing or not valid JSON Schema 2020-12."""


@dataclass(frozen=True)
class SchemaProblem:
    """A schema finding: pointer, rule and message."""

    pointer: str
    rule: str
    message: str


def json_type(value: object) -> str:
    """The JSON type name of a parsed value."""
    for python_type, name in _JSON_TYPES.items():
        if isinstance(value, python_type):
            return name
    return "number"


@cache
def validator(name: str) -> Draft202012Validator:
    """Load the schema ``name`` from ``schema/`` and return its validator (no remote retrieval)."""
    path = SCHEMA_DIR / name
    try:
        schema = json.loads(path.read_bytes())
        Draft202012Validator.check_schema(schema)
    except (OSError, ValueError, SchemaError) as error:
        raise SchemaUnavailableError(f"schema {path} is unavailable: {error}") from error
    return Draft202012Validator(schema, registry=Registry())


def _annotation(error: ValidationError, key: str) -> str | None:
    schema = error.schema
    if isinstance(schema, Mapping):
        value = schema.get(key)
        if isinstance(value, str):
            return value
    return None


def _default_message(error: ValidationError) -> str:
    keyword = error.validator
    expected = error.validator_value
    instance = error.instance
    if keyword == "type":
        return f"must be of type {expected}, not {json_type(instance)}"
    if keyword == "enum" and isinstance(expected, list):
        allowed = ", ".join(quote(item) for item in expected)
        return f"{quote(instance)} is not one of {allowed}"
    if keyword == "const":
        return f"must be {quote(expected)}, not {quote(instance)}"
    if keyword == "minItems":
        return "must not be empty" if expected == 1 else f"must have at least {expected} entries"
    if keyword == "maxItems":
        return f"must have at most {expected} entries"
    if keyword == "minLength":
        return "must not be empty" if expected == 1 else f"must be at least {expected} characters"
    if keyword == "maxLength":
        return f"must be at most {expected} characters long"
    return error.message  # pragma: no cover - every keyword used by the schemas is handled


_DEFAULT_RULES = {"required": "missing-member", "type": "type", "pattern": "value"}


def _problems(error: ValidationError) -> Iterator[SchemaProblem]:
    tokens: list[str | int] = list(error.absolute_path)
    rule = _annotation(error, "x-rule")
    message = _annotation(error, "x-message")
    instance = error.instance
    if error.validator == "additionalProperties" and isinstance(instance, Mapping):
        schema = error.schema if isinstance(error.schema, Mapping) else {}
        known = schema.get("properties", {})
        for name in instance:
            if name not in known:
                yield SchemaProblem(
                    pointer([*tokens, name]),
                    "unknown-member",
                    f"member {quote(name)} is not defined by the case format",
                )
        return
    if error.validator == "required" and isinstance(instance, Mapping):
        required = error.validator_value if isinstance(error.validator_value, list) else []
        for name in required:
            if name not in instance:
                yield SchemaProblem(
                    pointer(tokens),
                    rule or "missing-member",
                    message or f"required member {quote(name)} is missing",
                )
        return
    if message is not None:
        message = message.replace("{value}", quote(instance))
    yield SchemaProblem(
        pointer(tokens),
        rule or _DEFAULT_RULES.get(str(error.validator), "value"),
        message or _default_message(error),
    )


def schema_problems(name: str, instance: object) -> list[SchemaProblem]:
    """Validate ``instance`` against the schema ``name``; one problem per offending member."""
    problems: list[SchemaProblem] = []
    for error in validator(name).iter_errors(instance):
        problems.extend(_problems(error))
    return problems
