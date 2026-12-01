"""JSON for the generator: reading sources, the output format and JCS.

Sources are read strictly (UTF-8 without byte order mark, no duplicate members, no non-finite
numbers) and keep the source text of every number literal (docs/stack.md, "Strict JSON"), so a
readable output never changes a number. Outputs use the format of docs/design-system.md: UTF-8
without escaping non-ASCII characters, two-space indentation, LF, one final newline, members in
source order. JWS payloads use JCS (RFC 8785), which converts numbers as its section 3.2.2.3
requires.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

import rfc8785

from off_conformance.findings import pointer

_INTEGER = re.compile(r"-?(?:0|[1-9][0-9]*)")


@dataclass(frozen=True)
class JsonNumber:
    """A JSON number with its literal source text."""

    text: str


Json = object
"""A parsed JSON value: dict, list, str, bool, None or JsonNumber."""


class JsonSourceError(ValueError):
    """A source is not strict JSON; ``pointer`` locates the problem (empty: the whole file)."""

    def __init__(self, at: str, message: str) -> None:
        super().__init__(message)
        self.pointer = at
        self.message = message


class _Object(dict[str, object]):
    duplicate: str | None = None


def _pairs(pairs: list[tuple[str, object]]) -> _Object:
    result = _Object()
    for name, value in pairs:
        if name in result and result.duplicate is None:
            result.duplicate = name
        result[name] = value
    return result


def _reject_constant(text: str) -> object:
    raise JsonSourceError("", f"{text} is not a JSON number")


def _plain(value: object, tokens: list[str | int]) -> Json:
    if isinstance(value, _Object):
        if value.duplicate is not None:
            raise JsonSourceError(
                pointer([*tokens, value.duplicate]),
                f"member {json.dumps(value.duplicate)} appears more than once",
            )
        return {name: _plain(member, [*tokens, name]) for name, member in value.items()}
    if isinstance(value, list):
        return [_plain(item, [*tokens, index]) for index, item in enumerate(value)]
    return value


def parse_json(data: bytes) -> Json:
    """Parse ``data`` as strict JSON, keeping number literals as ``JsonNumber``.

    Raises ``JsonSourceError`` for a byte order mark, invalid UTF-8, invalid JSON, duplicate
    members or non-finite numbers.
    """
    if data.startswith(b"\xef\xbb\xbf"):
        raise JsonSourceError("", "starts with a byte order mark (mark the source raw to keep it)")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise JsonSourceError("", f"invalid UTF-8 at byte offset {error.start}") from None
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_pairs,
            parse_int=JsonNumber,
            parse_float=JsonNumber,
            parse_constant=_reject_constant,
        )
    except json.JSONDecodeError as error:
        raise JsonSourceError(
            "", f"invalid JSON at line {error.lineno} column {error.colno}: {error.msg}"
        ) from None
    return _plain(parsed, [])


def _string(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _format(value: Json, indent: str | None, parts: list[str]) -> None:
    """Append ``value``; ``indent`` is the current indentation, ``None`` for compact form."""
    if isinstance(value, Mapping | list):
        items = list(value.items()) if isinstance(value, Mapping) else list(value)
        opening, closing = ("{", "}") if isinstance(value, Mapping) else ("[", "]")
        if not items:
            parts.append(opening + closing)
            return
        inner = None if indent is None else indent + "  "
        parts.append(opening if inner is None else opening + "\n")
        for position, item in enumerate(items):
            if position:
                parts.append("," if inner is None else ",\n")
            if inner is not None:
                parts.append(inner)
            if isinstance(value, Mapping):
                name, item = item
                parts.append(_string(name) + (":" if inner is None else ": "))
            _format(item, inner, parts)
        parts.append(closing if indent is None else f"\n{indent}{closing}")
    elif isinstance(value, JsonNumber):
        parts.append(value.text)
    elif isinstance(value, str):
        parts.append(_string(value))
    elif value is True:
        parts.append("true")
    elif value is False:
        parts.append("false")
    elif value is None:
        parts.append("null")
    elif isinstance(value, int):
        parts.append(str(value))
    else:
        raise TypeError(f"not a JSON value: {type(value).__name__}")


def _encode(parts: list[str]) -> bytes:
    try:
        return "".join(parts).encode("utf-8")
    except UnicodeEncodeError:
        raise ValueError("a string contains an unpaired surrogate") from None


def format_json(value: Json) -> bytes:
    """Serialize ``value`` in the output format (docs/design-system.md, "Committed files").

    Raises ``ValueError`` if a string contains an unpaired surrogate.
    """
    parts: list[str] = []
    _format(value, "", parts)
    parts.append("\n")
    return _encode(parts)


def compact_json(value: Json) -> bytes:
    """Serialize ``value`` compactly in member order, UTF-8 without escaping non-ASCII.

    Raises ``ValueError`` if a string contains an unpaired surrogate.
    """
    parts: list[str] = []
    _format(value, None, parts)
    return _encode(parts)


def _to_jcs(value: Json) -> object:
    if isinstance(value, Mapping):
        return {name: _to_jcs(member) for name, member in value.items()}
    if isinstance(value, list):
        return [_to_jcs(item) for item in value]
    if isinstance(value, JsonNumber):
        if _INTEGER.fullmatch(value.text):
            return int(value.text)
        return float(value.text)
    return value


def jcs(value: Json) -> bytes:
    """The JCS form (RFC 8785) of ``value``.

    Raises ``ValueError`` if the value has no JCS form (an integer outside the IEEE 754 safe
    range, a number that overflows, an unpaired surrogate).
    """
    try:
        return rfc8785.dumps(_to_jcs(value))  # type: ignore[arg-type]
    except (rfc8785.CanonicalizationError, OverflowError, UnicodeEncodeError) as error:
        raise ValueError(f"no JCS form: {error}") from None
