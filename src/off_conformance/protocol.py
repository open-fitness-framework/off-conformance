"""The adapter protocol, version 1 (docs/adapter-protocol.md): reading and checking results.

A result is read from the ``--out`` file the adapter wrote: never through a symbolic link, at
most ``MAX_RESULT_BYTES``, as strict JSON (docs/stack.md). A missing file, a non-strict JSON
result or a missing or mistyped protocol member (the schemas in ``schema/``) is a harness
failure; a result that is valid JSON but not in JCS form (RFC 8785) is a protocol warning.
Members the protocol does not define are allowed and listed as JSON Pointers.
"""

import errno
import os
import stat
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from jsonschema import ValidationError

from off_conformance.findings import pointer
from off_conformance.jsonio import Json, JsonNumber, JsonSourceError, jcs, parse_json
from off_conformance.schemas import validator

PROTOCOL_VERSION = 1
"""The newest adapter protocol version this runner implements."""

MAX_RESULT_BYTES = 16 * 1024 * 1024
"""A result file larger than this is a harness failure (EC-2)."""

INFO_SCHEMA = "info.schema.json"
VERIFY_SCHEMA = "verify-result.schema.json"
VALIDATE_SCHEMA = "validate-result.schema.json"
DECISION_SCHEMA = "fitness-decision.schema.json"
SUMMARY_SCHEMA = "summary.schema.json"

NOT_JCS = "the result is not in JCS form (RFC 8785)"


class HarnessFailure(Exception):
    """An adapter call produced no usable result; ``reason``: "<expectation>; got <actual>"."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


Shape = Mapping[str, "Shape"] | list["Shape"] | None
"""The members the protocol defines: an object maps member names to their shapes, a one-element
list is an array of that shape, ``None`` is a value whose content is not examined."""

_REF: Shape = {"id": None, "digest": {"algorithm": None, "value": None}}

INFO_SHAPE: Shape = {
    "protocolVersion": None,
    "name": None,
    "version": None,
    "specVersion": None,
    "classes": None,
    "supportedDefinitions": [_REF],
    "genericSupport": None,
    "extensions": None,
}
VERIFY_SHAPE: Shape = {
    "accepted": None,
    "reasons": None,
    "details": [{"code": None, "pointer": None}],
}
VALIDATE_SHAPE: Shape = {"valid": None, "errors": [{"code": None, "pointer": None, "detail": None}]}
DECISION_SHAPE: Shape = {
    "specVersion": None,
    "type": None,
    "id": None,
    "request": _REF,
    "evaluator": {"id": None, "version": None},
    "decidedAt": None,
    "evaluationStatus": None,
    "result": None,
    "requirementResults": [
        {
            "id": None,
            "outcome": None,
            "reasons": None,
            "acceptedTrace": [{"report": None, "assertion": None, "predicate": None}],
            "excludedTrace": [{"report": None, "assertion": None, "reasons": None}],
            "advisory": None,
        }
    ],
    "errors": [{"code": None, "message": None}],
    "limitations": None,
    "statusChecks": None,
}


@dataclass(frozen=True)
class JsonResult:
    """A strict JSON result: the plain value, the parsed value with number texts, warnings."""

    value: object
    raw: Json
    warnings: tuple[str, ...]


def plain(value: Json) -> object:
    """``value`` with every ``JsonNumber`` converted to ``int`` (integer literal) or ``float``."""
    if isinstance(value, Mapping):
        return {name: plain(member) for name, member in value.items()}
    if isinstance(value, list):
        return [plain(item) for item in value]
    if isinstance(value, JsonNumber):
        text = value.text
        if "." in text or "e" in text or "E" in text:
            return float(text)
        return int(text)
    return value


def read_result(path: Path, what: str = "the result") -> bytes:
    """The bytes of the result file ``path``, never following a symbolic link (EC-2, EC-3).

    Raises ``HarnessFailure`` if the file is missing, not a regular file, a symbolic link,
    unreadable or larger than ``MAX_RESULT_BYTES``.
    """
    expectation = f"the adapter must write {what} to --out"
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        raise HarnessFailure(f"{expectation}; got no output file") from None
    if stat.S_ISLNK(info.st_mode):
        raise HarnessFailure(f"{expectation} as a regular file; got a symbolic link") from None
    if not stat.S_ISREG(info.st_mode):
        raise HarnessFailure(f"{expectation} as a regular file; got another kind of file")
    # O_NOFOLLOW does not exist on Windows (the lstat check above rejects links there);
    # O_BINARY exists only there and keeps the C runtime from translating line endings.
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as error:
        if error.errno == errno.ELOOP:
            raise HarnessFailure(f"{expectation} as a regular file; got a symbolic link") from None
        raise HarnessFailure(f"{expectation}; got an unreadable file ({error.strerror})") from None
    with os.fdopen(descriptor, "rb") as stream:
        data = stream.read(MAX_RESULT_BYTES + 1)
    if len(data) > MAX_RESULT_BYTES:
        raise HarnessFailure(
            f"result too large: {what} must be at most {MAX_RESULT_BYTES} bytes; got more"
        )
    return data


def parse_result(data: bytes, what: str = "the result") -> JsonResult:
    """Parse ``data`` as a strict JSON result with a JCS form.

    Raises ``HarnessFailure`` for a byte order mark, invalid UTF-8, invalid JSON, duplicate
    members, non-finite numbers or a value without a JCS form (AC-31). A valid result whose bytes
    differ from its JCS form gets the warning ``NOT_JCS`` (AC-34).
    """
    try:
        raw = parse_json(data)
    except JsonSourceError as error:
        where = f" at {error.pointer}" if error.pointer else ""
        raise HarnessFailure(f"{what} must be strict JSON; got {error.message}{where}") from None
    try:
        canonical = jcs(raw)
    except ValueError as error:
        raise HarnessFailure(f"{what} must have a JCS form (RFC 8785); got {error}") from None
    warnings = () if canonical == data else (NOT_JCS,)
    return JsonResult(plain(raw), raw, warnings)


def _sort_key(error: ValidationError) -> tuple[str, str]:
    return (pointer(list(error.absolute_path)), error.message)


def check_schema(schema: str, value: object, what: str = "the result") -> None:
    """Raise ``HarnessFailure`` naming the first problem if ``value`` breaks ``schema`` (AC-31)."""
    errors = sorted(validator(schema).iter_errors(value), key=_sort_key)
    if errors:
        first = errors[0]
        at = pointer(list(first.absolute_path)) or "/"
        raise HarnessFailure(
            f"{what} must match {schema} (a missing or mistyped protocol member); "
            f"got {at}: {first.message}"
        )


def _unknown(value: object, shape: Shape, tokens: list[str | int]) -> Iterator[str]:
    if shape is None:
        return
    if isinstance(shape, list):
        if isinstance(value, list):
            for index, item in enumerate(value):
                yield from _unknown(item, shape[0], [*tokens, index])
        return
    if isinstance(value, Mapping):
        for name, member in value.items():
            if name in shape:
                yield from _unknown(member, shape[name], [*tokens, name])
            else:
                yield pointer([*tokens, name])


def unknown_members(value: object, shape: Shape) -> tuple[str, ...]:
    """JSON Pointers of the members of ``value`` that ``shape`` does not define (AC-16, AC-35)."""
    return tuple(_unknown(value, shape, []))
