"""Strict JSON reading and limits (OFF §4.1, PROJ-3 AC-12, AC-13, EC-7)."""

from decimal import Decimal
from pathlib import Path

import pytest

from off_conformance.strict_json import MAX_FILE_BYTES, parse_strict, read_strict


def _rules(data: bytes) -> list[tuple[str, str]]:
    return [(problem.pointer, problem.rule) for problem in parse_strict(data).problems]


def test_valid_object() -> None:
    result = parse_strict(b'{"a": [1, 2.5, true, null, "x"], "b": {"c": -0}}')
    assert result.problems == ()
    assert result.value == {"a": [1, Decimal("2.5"), True, None, "x"], "b": {"c": 0}}
    assert type(result.value["b"]) is dict


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\xef\xbb\xbf{}", [("", "json-bom")]),
        (b"\xff\xfe{\x00}\x00", [("", "json-bom")]),
        (b'{"a": "\xc3"}', [("", "json-utf8")]),
        (b"{", [("", "json-syntax")]),
        (b'{"a": 1} x', [("", "json-syntax")]),
        (b'{"a": "\x01"}', [("", "json-syntax")]),
        (b"1", [("", "json-top-level")]),
        (b"null", [("", "json-top-level")]),
        (b'{"a": {"b": 1, "b": 2}}', [("/a/b", "json-duplicate-member")]),
        (b'{"a/b": {"~": 1, "~": 1}}', [("/a~1b/~0", "json-duplicate-member")]),
        (b'{"a": Infinity, "b": NaN}', [("/a", "json-non-finite"), ("/b", "json-non-finite")]),
        (b'{"\\udc00": 1}', [("/\udc00", "json-lone-surrogate")]),
    ],
)
def test_strict_problems(data: bytes, expected: list[tuple[str, str]]) -> None:
    assert _rules(data) == expected
    assert parse_strict(data).value is None


def test_brackets_inside_strings_do_not_count_as_depth() -> None:
    data = b'{"a": "' + b"[{" * 40 + b'\\"' + b'"}'
    assert parse_strict(data).problems == ()


def test_string_limit_counts_utf8_bytes() -> None:
    ok = '{"a": "' + "é" * 4096 + '"}'
    too_long = '{"a": "' + "é" * 4097 + '"}'
    assert parse_strict(ok.encode()).problems == ()
    assert _rules(too_long.encode()) == [("/a", "limit-string")]


def test_string_limit_applies_after_unescaping() -> None:
    escaped = b'{"a": "' + b"\\u0041" * 8192 + b'"}'
    assert parse_strict(escaped).problems == ()


def test_number_limit_is_inclusive() -> None:
    assert parse_strict(b'{"a": ' + b"9" * 40 + b"}").problems == ()
    assert parse_strict(b'{"a": -' + b"9" * 39 + b"}").problems == ()
    assert _rules(b'{"a": -' + b"9" * 40 + b"}") == [("/a", "limit-number")]


def test_size_limit_is_inclusive() -> None:
    data = b"{" + b" " * (MAX_FILE_BYTES - 2) + b"}"
    assert parse_strict(data).problems == ()


def test_read_stops_after_the_size_limit(tmp_path: Path) -> None:
    """EC-7: never more than the limit plus one byte is read."""
    path = tmp_path / "big.json"
    path.write_bytes(b"{" + b" " * (4 * MAX_FILE_BYTES) + b"}")
    reads: list[int] = []
    original = Path.open

    class Spy:
        def __init__(self, stream: object) -> None:
            self.stream = stream

        def __enter__(self) -> "Spy":
            return self

        def __exit__(self, *args: object) -> None:
            self.stream.close()  # type: ignore[attr-defined]

        def read(self, size: int = -1) -> bytes:
            reads.append(size)
            return self.stream.read(size)  # type: ignore[attr-defined,no-any-return]

    def spy_open(self: Path, *args: object, **kwargs: object) -> Spy:
        return Spy(original(self, *args, **kwargs))  # type: ignore[call-overload]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "open", spy_open)
        result = read_strict(path)
    assert reads == [MAX_FILE_BYTES + 1]
    assert [problem.rule for problem in result.problems] == ["limit-size"]
