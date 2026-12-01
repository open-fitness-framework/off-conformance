"""Source reading, the output format and placeholders (PROJ-4 "Output format", "Placeholders")."""

import pytest

from off_conformance.jsonio import (
    JsonNumber,
    JsonSourceError,
    compact_json,
    format_json,
    jcs,
    parse_json,
)
from off_conformance.placeholders import (
    Placeholder,
    PlaceholderError,
    interpret,
    scan_raw,
    substitute_raw,
)


def test_output_format() -> None:
    value = parse_json(
        '{"b": [1, 2.50, {}], "a": {"ü": false, "n": null, "t": true}, "e": []}'.encode()
    )
    assert (
        format_json(value)
        == (
            '{\n  "b": [\n    1,\n    2.50,\n    {}\n  ],\n'
            '  "a": {\n    "ü": false,\n    "n": null,\n    "t": true\n  },\n  "e": []\n}\n'
        ).encode()
    )
    assert (
        compact_json(value) == '{"b":[1,2.50,{}],"a":{"ü":false,"n":null,"t":true},"e":[]}'.encode()
    )
    assert jcs(value) == '{"a":{"n":null,"t":true,"ü":false},"b":[1,2.5,{}],"e":[]}'.encode()


def test_python_ints_and_unknown_types() -> None:
    assert format_json({"a": 3}) == b'{\n  "a": 3\n}\n'
    with pytest.raises(TypeError):
        format_json({"a": 1.5})


def test_numbers_keep_their_text() -> None:
    assert parse_json(b'{"a": 1e2}') == {"a": JsonNumber("1e2")}
    assert jcs({"a": JsonNumber("1e2")}) == b'{"a":100}'


def test_strict_reading() -> None:
    with pytest.raises(JsonSourceError) as error:
        parse_json(b'[{"a": 1, "a": 2}]')
    assert error.value.pointer == "/0/a"
    with pytest.raises(JsonSourceError, match="not a JSON number"):
        parse_json(b'{"a": -Infinity}')


def test_jcs_rejects_unsafe_integers() -> None:
    with pytest.raises(ValueError, match="no JCS form"):
        jcs({"a": JsonNumber("9007199254740993")})


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("@@x", "@x"),
        ("@@@digest:x", "@@digest:x"),
        ("@note", "@note"),
        ("@", "@"),
        ("plain", "plain"),
        ("@digest:a/b.json", Placeholder("digest", "a/b.json", "", "/p")),
        ("@key:issuer-a.y", Placeholder("key", "issuer-a", "y", "/p")),
    ],
)
def test_interpret(text: str, expected: object) -> None:
    assert interpret(text, "/p") == expected


@pytest.mark.parametrize("text", ["@key:issuer-a", "@key:.x", "@Digest:x", "@url:https"])
def test_malformed_placeholders(text: str) -> None:
    with pytest.raises(PlaceholderError):
        interpret(text, "")


def test_raw_tokens_with_invalid_utf8_are_left_alone() -> None:
    data = b'{"a": "@\xff", "b": "@digest:x", "c": "@@y", "d": "@z"}'
    assert [p.target for p in scan_raw(data)] == ["x"]
    assert substitute_raw(data, lambda p: "H") == b'{"a": "@\xff", "b": "H", "c": "@y", "d": "@z"}'
