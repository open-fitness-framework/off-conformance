"""JWS building and the adversarial operations (PROJ-4 AC-17, AC-20, AC-22 to AC-26, EC-4;
OFF §8.1; RFC 7515; RFC 7518 §3.4)."""

import base64
import hashlib
import hmac
import json
from typing import Any

import pytest
import rfc8785
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from off_conformance import ecdsa
from off_conformance.jsonio import JsonNumber, parse_json
from off_conformance.jws import Jws, JwsError, SignatureCheckError, build_jws
from off_conformance.keys import CURVE_ORDER, TestKey, derive_key
from off_conformance.operations import (
    CATALOGUE,
    Operation,
    Problem,
    Stage,
    combination_problems,
    parse_operation,
)

KID = "https://validator.example/issuer#key-1"
CREDENTIAL = parse_json(
    json.dumps(
        {
            "id": "https://validator.example/reports/1",
            "issuer": "https://validator.example/issuer",
            "validFrom": "2026-01-01T00:00:00Z",
            "credentialSubject": {"score": 1},
        }
    ).encode()
)
KEY = derive_key("issuer-a")


def b64decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


def op(raw: Any, at: str = "/operations/0") -> Operation:
    parsed = parse_operation(raw, at)
    assert isinstance(parsed, Operation), parsed
    return parsed


def build(*operations: Any, nonce: str = "rfc6979") -> Jws:
    return build_jws(
        CREDENTIAL,
        KEY,
        KID,
        nonce,
        [op(raw, f"/operations/{index}") for index, raw in enumerate(operations)],
    )


def parts(jws: Jws) -> list[str]:
    return jws.compact.decode("ascii").split(".")


def verifies(header: str, payload: str, signature: bytes, key: TestKey = KEY) -> bool:
    if len(signature) != 64:
        return False
    r, s = int.from_bytes(signature[:32]), int.from_bytes(signature[32:])
    return ecdsa.verify(key, f"{header}.{payload}".encode(), (r, s))


VALID = parts(build())


def test_valid_jws() -> None:
    """AC-17."""
    jws = build()
    header, payload, signature = parts(jws)
    assert json.loads(b64decode(header)) == {
        "alg": "ES256",
        "typ": "vc+jwt",
        "cty": "vc",
        "kid": KID,
    }
    assert b64decode(header) == (
        b'{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":"' + KID.encode() + b'"}'
    )
    expected_payload = rfc8785.dumps(json.loads(json.dumps(json.loads(b64decode(payload)))))
    assert b64decode(payload) == expected_payload
    assert json.loads(b64decode(payload))["credentialSubject"] == {"score": 1}
    raw = b64decode(signature)
    assert len(raw) == 64
    assert verifies(header, payload, raw)
    assert not jws.compact.endswith(b"\n")
    assert jws.compact == build().compact


def test_signature_that_does_not_verify_is_an_error() -> None:
    """AC-20 (signing level; the generator level is in test_generator.py)."""

    def broken(key: TestKey, k: int, message: bytes) -> ecdsa.Signature:
        r, s = ecdsa.sign_with_nonce(key, k, message)
        return r, (s + 1) % CURVE_ORDER

    with pytest.raises(SignatureCheckError, match="does not verify"):
        build_jws(CREDENTIAL, KEY, KID, "label:x", [], broken)


# AC-22: every "before" operation alone ------------------------------------------------------


@pytest.mark.parametrize(
    ("operation", "header_check", "payload_check"),
    [
        (
            {"op": "header-set", "member": "typ", "value": "JWT"},
            lambda h: h == {"alg": "ES256", "typ": "JWT", "cty": "vc", "kid": KID},
            None,
        ),
        (
            {"op": "header-set", "member": "crit", "value": ["b64"]},
            lambda h: list(h) == ["alg", "typ", "cty", "kid", "crit"],
            None,
        ),
        (
            {"op": "header-remove", "member": "cty"},
            lambda h: h == {"alg": "ES256", "typ": "vc+jwt", "kid": KID},
            None,
        ),
        (
            "embed-jwk",
            lambda h: h["jwk"] == KEY.public_jwk() and "d" not in h["jwk"],
            None,
        ),
        ("payload-wrap-vc", None, lambda p: list(p) == ["vc"] and p["vc"]["issuer"]),
        (
            {"op": "payload-set", "member": "iat", "value": 1767225600},
            None,
            lambda p: p["iat"] == 1767225600,
        ),
        (
            {"op": "payload-remove", "member": "issuer"},
            None,
            lambda p: "issuer" not in p and "id" in p,
        ),
    ],
)
def test_before_operations_sign_the_changed_segments(
    operation: Any, header_check: Any, payload_check: Any
) -> None:
    """AC-22, AC-25 (embed-jwk): the signature verifies over the changed segments."""
    header, payload, signature = parts(build(operation))
    assert verifies(header, payload, b64decode(signature))
    if header_check is None:
        assert header == VALID[0]
    else:
        assert header != VALID[0]
        assert header_check(json.loads(b64decode(header)))
    if payload_check is None:
        assert payload == VALID[1]
    else:
        assert payload != VALID[1]
        assert payload_check(json.loads(b64decode(payload)))


def test_header_bytes_are_used_literally() -> None:
    """AC-22."""
    literal = '{"alg":"ES256","alg":"ES256","typ":"vc+jwt","cty":"vc","kid":"x"}'
    header, payload, signature = parts(build({"op": "header-bytes", "value": literal}))
    assert b64decode(header) == literal.encode()
    assert payload == VALID[1]
    assert verifies(header, payload, b64decode(signature))


def test_payload_bytes_are_signed_as_they_are() -> None:
    """AC-22."""
    literal = '{ "issuer": "x",\n  "issuer": "y" }'
    jws = build({"op": "payload-bytes", "value": literal})
    header, payload, signature = parts(jws)
    assert header == VALID[0]
    assert b64decode(payload) == literal.encode()
    assert verifies(header, payload, b64decode(signature))
    assert jws.payload is None


# AC-22: every "after" operation alone ------------------------------------------------------


def _only(changed: list[str], expected_index: set[int]) -> None:
    differing = {index for index in range(3) if changed[index] != VALID[index]}
    assert differing == expected_index
    assert len(changed) == 3


def test_alg_none() -> None:
    """AC-22."""
    changed = parts(build("alg-none"))
    _only(changed, {0, 2})
    assert json.loads(b64decode(changed[0])) == {
        "alg": "none",
        "typ": "vc+jwt",
        "cty": "vc",
        "kid": KID,
    }
    assert changed[2] == ""


def test_hmac_is_keyed_with_the_public_point() -> None:
    """AC-24."""
    changed = parts(build("hmac"))
    _only(changed, {0, 2})
    assert json.loads(b64decode(changed[0]))["alg"] == "HS256"
    expected = hmac.new(
        KEY.point_bytes(), f"{changed[0]}.{changed[1]}".encode(), hashlib.sha256
    ).digest()
    assert b64decode(changed[2]) == expected
    assert KEY.point_bytes()[0] == 4
    assert len(KEY.point_bytes()) == 65


def test_der_signature() -> None:
    """AC-22."""
    changed = parts(build("der-signature"))
    _only(changed, {2})
    r, s = decode_dss_signature(b64decode(changed[2]))
    raw = b64decode(VALID[2])
    assert (r, s) == (int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))


def test_high_s_is_high_and_valid() -> None:
    """AC-23."""
    for nonce in ("rfc6979", "label:a", "label:b", "label:c"):
        header, payload, signature = parts(build("high-s", nonce=nonce))
        raw = b64decode(signature)
        assert int.from_bytes(raw[32:]) > CURVE_ORDER // 2
        assert raw[:32] == b64decode(parts(build(nonce=nonce))[2])[:32]
        assert verifies(header, payload, raw)


def test_reformat_payload() -> None:
    """AC-22: the same JSON, indented."""
    changed = parts(build("reformat-payload"))
    _only(changed, {1})
    text = b64decode(changed[1])
    assert b"\n  " in text
    assert json.loads(text) == json.loads(b64decode(VALID[1]))


def test_tamper_payload() -> None:
    """AC-22: one value changed after signing."""
    changed = parts(build({"op": "tamper-payload", "member": "issuer", "value": "x"}))
    _only(changed, {1})
    tampered = json.loads(b64decode(changed[1]))
    original = json.loads(b64decode(VALID[1]))
    assert tampered == {**original, "issuer": "x"}
    assert not verifies(changed[0], changed[1], b64decode(changed[2]))


@pytest.mark.parametrize(("name", "length"), [("truncate-signature", 63), ("extend-signature", 65)])
def test_signature_length(name: str, length: int) -> None:
    """AC-22."""
    changed = parts(build(name))
    _only(changed, {2})
    raw = b64decode(changed[2])
    assert len(raw) == length
    assert raw[:63] == b64decode(VALID[2])[:63]


def test_b64_padding() -> None:
    """AC-22."""
    changed = parts(build({"op": "b64-padding", "segment": "signature"}))
    _only(changed, {2})
    assert changed[2] == VALID[2] + "=="


def test_b64_standard_alphabet() -> None:
    """AC-22."""
    segment = next(
        name for name, value in zip("hps", VALID, strict=True) if "-" in value or "_" in value
    )
    target = {"h": "header", "p": "payload", "s": "signature"}[segment]
    index = "hps".index(segment)
    changed = parts(build({"op": "b64-standard-alphabet", "segment": target}))
    _only(changed, {index})
    assert changed[index] == VALID[index].replace("-", "+").replace("_", "/")


def test_b64_noncanonical_bits() -> None:
    """AC-22: the decoded bytes are the same, the encoding is not canonical."""
    changed = parts(build({"op": "b64-noncanonical-bits", "segment": "signature"}))
    _only(changed, {2})
    assert changed[2][:-1] == VALID[2][:-1]
    assert changed[2][-1] != VALID[2][-1]
    assert base64.urlsafe_b64decode(changed[2] + "==") == b64decode(VALID[2])


def test_b64_whitespace() -> None:
    """AC-22."""
    changed = parts(build({"op": "b64-whitespace", "segment": "payload"}))
    _only(changed, {1})
    assert changed[1].replace(" ", "") == VALID[1]
    assert changed[1].count(" ") == 1


@pytest.mark.parametrize(("count", "expected"), [(2, VALID[:2]), (4, [*VALID, VALID[2]])])
def test_segments(count: int, expected: list[str]) -> None:
    """AC-22."""
    jws = build({"op": "segments", "count": JsonNumber(str(count))})
    assert jws.compact.decode().split(".") == expected


def test_every_operation_has_a_test_above() -> None:
    """AC-22: the catalogue is the one of the spec."""
    assert sorted(CATALOGUE) == sorted(
        [
            "header-set",
            "header-remove",
            "header-bytes",
            "payload-wrap-vc",
            "payload-set",
            "payload-remove",
            "payload-bytes",
            "embed-jwk",
            "alg-none",
            "hmac",
            "der-signature",
            "high-s",
            "reformat-payload",
            "tamper-payload",
            "truncate-signature",
            "extend-signature",
            "b64-padding",
            "b64-standard-alphabet",
            "b64-noncanonical-bits",
            "b64-whitespace",
            "segments",
        ]
    )
    stages = {name: spec.stage for name, spec in CATALOGUE.items()}
    assert {name for name, stage in stages.items() if stage is Stage.BEFORE} == {
        "header-set",
        "header-remove",
        "header-bytes",
        "payload-wrap-vc",
        "payload-set",
        "payload-remove",
        "payload-bytes",
        "embed-jwk",
    }


# AC-26: order ------------------------------------------------------------------------------


def test_operations_apply_in_the_listed_order() -> None:
    """AC-26."""
    set_then_wrap = json.loads(
        b64decode(
            parts(build({"op": "payload-set", "member": "iss", "value": "x"}, "payload-wrap-vc"))[1]
        )
    )
    wrap_then_set = json.loads(
        b64decode(
            parts(build("payload-wrap-vc", {"op": "payload-set", "member": "iss", "value": "x"}))[1]
        )
    )
    assert list(set_then_wrap) == ["vc"]
    assert set_then_wrap["vc"]["iss"] == "x"
    assert sorted(wrap_then_set) == ["iss", "vc"]
    whitespace_then_padding = parts(
        build(
            {"op": "b64-padding", "segment": "signature"},
            {"op": "b64-whitespace", "segment": "signature"},
        )
    )[2]
    assert whitespace_then_padding.endswith("==")
    assert " " in whitespace_then_padding


def test_numbers_keep_their_text_in_operation_values() -> None:
    jws = build({"op": "payload-set", "member": "exp", "value": JsonNumber("1.0")})
    payload = b64decode(parts(jws)[1])
    assert b'"exp":1' in payload  # JCS


# Errors of single operations ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        ({"op": "header-remove", "member": "nope"}, "no member 'nope'"),
        ({"op": "payload-remove", "member": "nope"}, "no member 'nope'"),
        (
            {
                "op": "tamper-payload",
                "member": "issuer",
                "value": "https://validator.example/issuer",
            },
            "already",
        ),
    ],
)
def test_operations_without_effect_are_errors(operation: Any, message: str) -> None:
    with pytest.raises(JwsError, match=message) as error:
        build(operation)
    assert error.value.at == "/operations/0"


def test_payload_operations_need_an_object() -> None:
    with pytest.raises(JwsError, match="not a JSON object"):
        build_jws(
            ["x"], KEY, KID, "rfc6979", [op({"op": "payload-set", "member": "a", "value": 1})]
        )


@pytest.mark.parametrize(
    ("operation", "message"),
    [
        ({"op": "b64-padding", "segment": "header"}, None),
        ({"op": "b64-standard-alphabet", "segment": "header"}, None),
        ({"op": "b64-noncanonical-bits", "segment": "header"}, None),
    ],
)
def test_b64_operations_that_change_nothing_are_errors(operation: Any, message: str | None) -> None:
    """A b64-* operation must produce its defect; whether a segment allows it depends on its
    length and characters, so the header is tried with kids of every length class."""
    errors = 0
    for kid in ("a", "ab", "abc", "abcd"):
        try:
            build_jws(CREDENTIAL, KEY, kid, "rfc6979", [op(operation)])
        except JwsError:
            errors += 1
    assert errors >= 1


def test_b64_operation_on_an_empty_segment() -> None:
    with pytest.raises(JwsError, match="empty"):
        build_jws(
            CREDENTIAL,
            KEY,
            KID,
            "rfc6979",
            [
                op({"op": "payload-bytes", "value": ""}),
                op({"op": "b64-whitespace", "segment": "payload"}, "/operations/1"),
            ],
        )


# Parsing and contradicting combinations (AC-26, EC-4) -------------------------------------


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        (1, "a string or an object"),
        ({"member": "x"}, 'string "op"'),
        ("nope", "unknown operation"),
        ({"op": "header-set", "member": "x"}, "needs the parameter 'value'"),
        ({"op": "alg-none", "extra": 1}, "has no parameter 'extra'"),
        ({"op": "header-set", "member": "", "value": 1}, "nonempty string"),
        ({"op": "header-bytes", "value": 1}, "must be a string"),
        ({"op": "b64-padding", "segment": "body"}, "segment must be"),
        ({"op": "segments", "count": JsonNumber("3")}, "count must be 2 or 4"),
        ({"op": "segments", "count": "2"}, "count must be 2 or 4"),
    ],
)
def test_invalid_operations(raw: Any, message: str) -> None:
    parsed = parse_operation(raw, "/x")
    assert isinstance(parsed, Problem)
    assert parsed.rule == "operation-invalid"
    assert message in parsed.message


def _ops(*raws: Any) -> list[Operation]:
    return [op(raw, f"/operations/{index}") for index, raw in enumerate(raws)]


@pytest.mark.parametrize(
    ("raws", "nonce", "credential_output", "message"),
    [
        (["alg-none", "der-signature"], "rfc6979", False, "der-signature contradicts alg-none"),
        (["hmac", "high-s"], "rfc6979", False, "contradicts"),
        (["truncate-signature", "extend-signature"], "rfc6979", False, "contradicts"),
        (["alg-none", "alg-none"], "rfc6979", False, "listed twice"),
        (["der-signature", "embed-jwk"], "rfc6979", False, "cannot follow"),
        (
            [
                {"op": "header-bytes", "value": "{}"},
                {"op": "header-set", "member": "a", "value": 1},
            ],
            "rfc6979",
            False,
            "header-bytes contradicts header-set",
        ),
        (
            [{"op": "header-bytes", "value": "{}"}, "alg-none"],
            "rfc6979",
            False,
            "header-bytes contradicts alg-none",
        ),
        (
            [{"op": "payload-bytes", "value": "{}"}, "payload-wrap-vc"],
            "rfc6979",
            False,
            "payload-bytes contradicts payload-wrap-vc",
        ),
        ([{"op": "payload-bytes", "value": "{}"}], "rfc6979", True, "credentialOutput"),
        (
            ["reformat-payload", {"op": "tamper-payload", "member": "a", "value": 1}],
            "rfc6979",
            False,
            "reformat-payload contradicts tamper-payload",
        ),
        (["alg-none"], "label:x", False, "has no effect"),
        (["hmac"], "short-r", False, "has no effect"),
        (["high-s"], "short-s", False, "high-s contradicts nonce short-s"),
        (
            [{"op": "segments", "count": JsonNumber("2")}, "der-signature"],
            "rfc6979",
            False,
            "removes the signature that der-signature needs",
        ),
        (
            [
                {"op": "segments", "count": JsonNumber("2")},
                {"op": "b64-padding", "segment": "signature"},
            ],
            "rfc6979",
            False,
            "removes the signature that b64-padding needs",
        ),
        (
            ["alg-none", {"op": "b64-padding", "segment": "signature"}],
            "rfc6979",
            False,
            "alg-none removes it",
        ),
        (
            [
                {"op": "b64-padding", "segment": "payload"},
                {"op": "b64-padding", "segment": "payload"},
            ],
            "rfc6979",
            False,
            "listed twice",
        ),
        (
            [
                {"op": "segments", "count": JsonNumber("4")},
                {"op": "segments", "count": JsonNumber("2")},
            ],
            "rfc6979",
            False,
            "listed twice",
        ),
    ],
)
def test_contradicting_combinations(
    raws: list[Any], nonce: str, credential_output: bool, message: str
) -> None:
    """AC-26, EC-4."""
    problems = list(combination_problems(_ops(*raws), nonce, credential_output))
    assert problems
    assert all(problem.rule == "operations-conflict" for problem in problems)
    assert any(message in problem.message for problem in problems), problems


@pytest.mark.parametrize(
    "raws",
    [
        [],
        ["embed-jwk", "der-signature"],
        [
            {"op": "header-set", "member": "a", "value": 1},
            {"op": "header-set", "member": "b", "value": 2},
        ],
        ["payload-wrap-vc", {"op": "payload-set", "member": "iss", "value": "x"}, "high-s"],
        [
            {"op": "segments", "count": JsonNumber("4")},
            {"op": "b64-padding", "segment": "signature"},
        ],
    ],
)
def test_compatible_combinations(raws: list[Any]) -> None:
    assert list(combination_problems(_ops(*raws), "rfc6979", True)) == []
