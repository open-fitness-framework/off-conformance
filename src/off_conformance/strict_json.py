"""Strict JSON reading with the limits of the case format.

Implements the strict parsing of docs/stack.md for ``case.json`` and ``artifacts.json``: raw
bytes, UTF-8 without byte order mark, no duplicate members, no non-finite numbers, no unpaired
surrogates (OFF §4.1, I-JSON), and the limits of the case format (docs/case-format.md, "Limits").
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from off_conformance.findings import pointer

MAX_FILE_BYTES = 256 * 1024
"""Largest allowed ``case.json`` or ``artifacts.json`` in bytes (256 KiB)."""
MAX_DEPTH = 16
"""Deepest allowed nesting of objects and arrays (the top-level object is depth 1)."""
MAX_STRING_BYTES = 8 * 1024
"""Longest allowed string or member name in UTF-8 bytes, after unescaping (8 KiB)."""
MAX_NUMBER_CHARS = 40
"""Longest allowed number literal in characters."""

_BOMS = (b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")


@dataclass(frozen=True)
class JsonProblem:
    """A problem found while reading a JSON file."""

    pointer: str
    rule: str
    message: str


@dataclass(frozen=True)
class StrictJson:
    """The result of strict reading: the top-level object, or ``None`` with the problems."""

    value: dict[str, object] | None
    problems: tuple[JsonProblem, ...]


class _Object(dict[str, object]):
    """A parsed object that remembers duplicate member names."""

    duplicates: tuple[str, ...] = ()


@dataclass(frozen=True)
class _NonFinite:
    text: str


@dataclass(frozen=True)
class _LongNumber:
    text: str


def _object_hook(pairs: list[tuple[str, object]]) -> _Object:
    result = _Object()
    duplicates: list[str] = []
    for name, value in pairs:
        if name in result:
            duplicates.append(name)
        result[name] = value
    result.duplicates = tuple(duplicates)
    return result


def _parse_int(text: str) -> object:
    return _LongNumber(text) if len(text) > MAX_NUMBER_CHARS else int(text)


def _parse_float(text: str) -> object:
    return _LongNumber(text) if len(text) > MAX_NUMBER_CHARS else Decimal(text)


def _max_depth(text: str) -> int:
    """Deepest nesting of objects and arrays, scanning outside of strings only."""
    depth = deepest = 0
    in_string = escaped = False
    for char in text:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            deepest = max(deepest, depth)
        elif char in "]}":
            depth -= 1
    return deepest


def _check_string(text: str, tokens: list[str | int], what: str) -> Iterator[JsonProblem]:
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        yield JsonProblem(
            pointer(tokens), "json-lone-surrogate", f"{what} contains an unpaired surrogate"
        )
        size = len(text.encode("utf-8", "surrogatepass"))
    if size > MAX_STRING_BYTES:
        yield JsonProblem(
            pointer(tokens),
            "limit-string",
            f"{what} is {size} bytes long in UTF-8, the limit is 8 KiB ({MAX_STRING_BYTES} bytes)",
        )


def _walk(value: object, tokens: list[str | int], problems: list[JsonProblem]) -> object:
    """Collect problems below ``value`` and return it with plain ``dict`` objects."""
    if isinstance(value, _Object):
        for name in value.duplicates:
            problems.append(
                JsonProblem(
                    pointer([*tokens, name]),
                    "json-duplicate-member",
                    f"member {json.dumps(name)} appears more than once",
                )
            )
        result: dict[str, object] = {}
        for name, member in value.items():
            problems.extend(_check_string(name, [*tokens, name], "member name"))
            result[name] = _walk(member, [*tokens, name], problems)
        return result
    if isinstance(value, list):
        return [_walk(item, [*tokens, index], problems) for index, item in enumerate(value)]
    if isinstance(value, str):
        problems.extend(_check_string(value, tokens, "string"))
    elif isinstance(value, _NonFinite):
        problems.append(
            JsonProblem(pointer(tokens), "json-non-finite", f"{value.text} is not a JSON number")
        )
    elif isinstance(value, _LongNumber):
        problems.append(
            JsonProblem(
                pointer(tokens),
                "limit-number",
                f"number literal is {len(value.text)} characters long, "
                f"the limit is {MAX_NUMBER_CHARS} characters",
            )
        )
    return value


def _problem(rule: str, message: str) -> StrictJson:
    return StrictJson(None, (JsonProblem("", rule, message),))


def parse_strict(data: bytes) -> StrictJson:
    """Parse ``data`` strictly as a JSON object within the limits of the case format."""
    if len(data) > MAX_FILE_BYTES:
        return _problem(
            "limit-size",
            f"file is larger than 256 KiB ({MAX_FILE_BYTES} bytes); reading stopped at the limit",
        )
    if data.startswith(_BOMS):
        return _problem("json-bom", "file starts with a byte order mark")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        return _problem("json-utf8", f"invalid UTF-8 at byte offset {error.start}")
    depth = _max_depth(text)
    if depth > MAX_DEPTH:
        return _problem("limit-depth", f"nesting depth is {depth}, the limit is {MAX_DEPTH} levels")
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_object_hook,
            parse_constant=_NonFinite,
            parse_int=_parse_int,
            parse_float=_parse_float,
        )
    except json.JSONDecodeError as error:
        return _problem("json-syntax", f"line {error.lineno} column {error.colno}: {error.msg}")
    problems: list[JsonProblem] = []
    value = _walk(parsed, [], problems)
    if problems:
        return StrictJson(None, tuple(problems))
    if not isinstance(value, dict):
        return _problem("json-top-level", "top-level value is not an object")
    return StrictJson(value, ())


def read_strict(path: Path) -> StrictJson:
    """Read ``path`` strictly; never reads more than the size limit plus one byte (EC-7).

    Raises ``OSError`` if the file cannot be read.
    """
    with path.open("rb") as stream:
        data = stream.read(MAX_FILE_BYTES + 1)
    return parse_strict(data)
