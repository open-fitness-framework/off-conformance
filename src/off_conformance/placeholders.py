"""Placeholders in generator sources (the notation of the ``off-specification`` example build).

A JSON string value is a placeholder if it is ``@digest:<output>`` (the SHA-256 of another output
of the same case), ``@key:<name>.x`` / ``@key:<name>.y`` (a base64url public coordinate of a
name-derived key) or ``@key:<name>.d`` (its base64url private scalar; the generator allows it only
in shared fixtures, whose copies are git-ignored). A string that starts with ``@@`` stands for
itself with one ``@`` less. Any other string of the form ``@<word>:...`` is an error, so a
misspelt placeholder never passes. In raw sources the same tokens, including their quotes, are
replaced on the bytes.
"""

import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass

from off_conformance.findings import escape_token
from off_conformance.jsonio import Json
from off_conformance.keys import key_name_problem

_UNKNOWN_KIND = re.compile(r"@[A-Za-z][A-Za-z0-9-]*:")
_RAW_TOKEN = re.compile(rb'"@([^"\\\x00-\x1f]*)"')


@dataclass(frozen=True)
class Placeholder:
    """A placeholder: ``kind`` is ``digest`` or ``key`` (``coordinate`` ``x``, ``y`` or ``d``);
    ``at`` locates it in its file."""

    kind: str
    target: str
    coordinate: str
    at: str


class PlaceholderError(ValueError):
    """A malformed placeholder; ``rule`` is ``placeholder-invalid`` or ``key-name``."""

    def __init__(self, at: str, rule: str, message: str) -> None:
        super().__init__(message)
        self.at = at
        self.rule = rule
        self.message = message


def interpret(text: str, at: str) -> Placeholder | str:
    """The placeholder ``text`` stands for, or the literal string it stands for.

    Raises ``PlaceholderError`` for a malformed placeholder.
    """
    if text.startswith("@@"):
        return text[1:]
    if text.startswith("@digest:"):
        target = text[len("@digest:") :]
        if not target:
            raise PlaceholderError(at, "placeholder-invalid", "@digest: needs an output path")
        return Placeholder("digest", target, "", at)
    if text.startswith("@key:"):
        name, dot, coordinate = text[len("@key:") :].rpartition(".")
        if not dot or coordinate not in ("x", "y", "d"):
            raise PlaceholderError(
                at,
                "placeholder-invalid",
                f"{text!r} must be @key:<name>.x, @key:<name>.y or @key:<name>.d",
            )
        problem = key_name_problem(name)
        if problem is not None:
            raise PlaceholderError(at, "key-name", problem)
        return Placeholder("key", name, coordinate, at)
    if _UNKNOWN_KIND.match(text):
        raise PlaceholderError(
            at,
            "placeholder-invalid",
            f"{text!r} is not a placeholder (@digest: or @key:); write @@ for a literal @",
        )
    return text


def scan_json(value: Json, at: str = "") -> Iterator[Placeholder]:
    """Every placeholder in the string values of ``value``, in document order; ``at`` is the
    JSON Pointer of ``value`` itself.

    Raises ``PlaceholderError`` for the first malformed one.
    """
    if isinstance(value, Mapping):
        for name, member in value.items():
            yield from scan_json(member, f"{at}/{escape_token(name)}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from scan_json(item, f"{at}/{index}")
    elif isinstance(value, str) and value.startswith("@"):
        found = interpret(value, at)
        if isinstance(found, Placeholder):
            yield found


def substitute_json(value: Json, resolve: Callable[[Placeholder], str]) -> Json:
    """``value`` with every placeholder replaced by ``resolve`` and every ``@@`` unescaped."""
    if isinstance(value, Mapping):
        return {name: substitute_json(member, resolve) for name, member in value.items()}
    if isinstance(value, list):
        return [substitute_json(item, resolve) for item in value]
    if isinstance(value, str) and value.startswith("@"):
        found = interpret(value, "")
        return resolve(found) if isinstance(found, Placeholder) else found
    return value


def scan_raw(data: bytes) -> Iterator[Placeholder]:
    """Every placeholder token in raw bytes. Raises ``PlaceholderError`` (with the byte offset
    in its message) for a malformed one."""
    for match in _RAW_TOKEN.finditer(data):
        try:
            text = "@" + match.group(1).decode("utf-8")
        except UnicodeDecodeError:
            continue
        try:
            found = interpret(text, "")
        except PlaceholderError as error:
            raise PlaceholderError(
                "", error.rule, f"at byte offset {match.start()}: {error.message}"
            ) from None
        if isinstance(found, Placeholder):
            yield found


def substitute_raw(data: bytes, resolve: Callable[[Placeholder], str]) -> bytes:
    """``data`` with every placeholder token replaced; all other bytes stay as they are."""
    parts: list[bytes] = []
    position = 0
    for match in _RAW_TOKEN.finditer(data):
        try:
            text = "@" + match.group(1).decode("utf-8")
        except UnicodeDecodeError:
            continue
        found = interpret(text, "")
        replacement = resolve(found) if isinstance(found, Placeholder) else found
        if replacement == text:
            continue
        parts.append(data[position : match.start()])
        parts.append(b'"' + replacement.encode("utf-8") + b'"')
        position = match.end()
    parts.append(data[position:])
    return b"".join(parts)


def is_private_key_placeholder(value: object) -> bool:
    """Whether ``value`` is exactly a well-formed ``@key:<name>.d`` placeholder string."""
    if not isinstance(value, str) or not value.startswith("@key:"):
        return False
    try:
        found = interpret(value, "")
    except PlaceholderError:
        return False
    return isinstance(found, Placeholder) and found.coordinate == "d"
