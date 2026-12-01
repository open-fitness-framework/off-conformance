"""Comparing results with expectations (PROJ-5 AC-24 to AC-30; docs/case-format.md section 7).

Each rule is shown by a passing and a failing example.
"""

import base64
import copy
import json
from pathlib import Path
from typing import Any

import pytest
import rfc8785
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

from fake_adapter import evaluate, sign, validate, verify
from helpers import CASES, Suite
from off_conformance.compare import (
    Comparison,
    b64url_decode,
    code_set,
    compare_evaluator,
    compare_issuer,
    compare_validator,
    compare_verifier,
)
from off_conformance.selection import Case

Json = Any
REQUEST = {
    "id": "https://evaluator.example/requests/expired-report",
    "digest": {"algorithm": "sha-256", "value": "1" * 64},
}
REPORT = "https://validator.example/reports/2026-0042"


@pytest.fixture(scope="module")
def suite(tmp_path_factory: pytest.TempPathFactory) -> Suite:
    return Suite.create(tmp_path_factory.mktemp("compare") / "suite")


def make_case(cls: str, inputs: Json, expected: Json, section: str = "11") -> Case:
    ident = CASES[cls]
    document = {
        "id": ident,
        "class": cls,
        "status": "active",
        "specRefs": [{"section": section}],
        "inputs": inputs,
        "expected": expected,
    }
    return Case(ident, cls, "active", Path("."), document)


def evaluator_case(**expected: Json) -> Case:
    base: dict[str, Json] = {
        "evaluationStatus": "completed",
        "result": "NOT_ASSESSABLE",
        "requirementResults": [
            {
                "id": "height-completeness",
                "outcome": "UNKNOWN",
                "reasons": {"mustInclude": ["NO_ADMISSIBLE_EVIDENCE"]},
                "acceptedTrace": [
                    {"report": REPORT, "assertion": "a2", "predicate": "PASS"},
                ],
                "excludedTrace": [
                    {"report": REPORT, "assertion": "a1", "reasons": {"mustInclude": ["EXPIRED"]}}
                ],
            }
        ],
    }
    base.update(expected)
    return make_case("core-evaluator", {"request": REQUEST}, base)


def decision(case: Case) -> dict[str, Json]:
    return evaluate(copy.deepcopy(dict(case.document)))


def failures(comparison: Comparison) -> list[str]:
    return comparison.failures


# ---------------------------------------------------------------- evaluator


def test_correct_decision_passes() -> None:
    case = evaluator_case()
    assert failures(compare_evaluator(case, decision(case))) == []


def test_unpredictable_members_are_not_compared() -> None:
    """AC-24: decision id, decidedAt, evaluator, limitations and error messages."""
    case = evaluator_case(
        evaluationStatus="error", result=None, errors={"mustInclude": ["INVALID_REQUEST"]}
    )
    value = decision(case)
    value.update(
        id="https://other.example/x",
        decidedAt="2030-01-01T00:00:00Z",
        evaluator={"id": "https://other.example/e", "version": "9"},
        limitations=["anything"],
        errors=[{"code": "INVALID_REQUEST", "message": "something else"}],
    )
    assert failures(compare_evaluator(case, value)) == []


@pytest.mark.parametrize(
    ("member", "value", "message"),
    [
        ("evaluationStatus", "error", "evaluationStatus must be completed; got error"),
        ("result", "FIT", 'result must be "NOT_ASSESSABLE"; got "FIT"'),
        ("result", None, 'result must be "NOT_ASSESSABLE"; got null'),
    ],
)
def test_status_and_result_are_compared_exactly(member: str, value: Json, message: str) -> None:
    """AC-24."""
    case = evaluator_case()
    result = decision(case)
    result[member] = value
    assert failures(compare_evaluator(case, result)) == [message]


def test_outcome_is_compared_exactly() -> None:
    case = evaluator_case()
    result = decision(case)
    result["requirementResults"][0]["outcome"] = "FAIL"
    assert failures(compare_evaluator(case, result)) == [
        "requirement height-completeness: outcome must be UNKNOWN; got FAIL"
    ]


def test_missing_requirement_result_fails() -> None:
    case = evaluator_case()
    result = decision(case)
    result["requirementResults"] = []
    assert failures(compare_evaluator(case, result)) == [
        "requirement height-completeness must have a result; got no result"
    ]


def test_reason_code_sets() -> None:
    """AC-24: mustInclude missing fails, mustNotInclude present fails, others are additional."""
    case = evaluator_case()
    case.document["expected"]["requirementResults"][0]["reasons"]["mustNotInclude"] = [
        "PREDICATE_SATISFIED"
    ]
    result = decision(case)
    result["requirementResults"][0]["reasons"] = ["EXPIRED"]
    comparison = compare_evaluator(case, result)
    assert failures(comparison) == [
        "requirement height-completeness: reasons must include NO_ADMISSIBLE_EVIDENCE; "
        "got [EXPIRED]"
    ]
    assert comparison.additional_codes == ["height-completeness: EXPIRED"]
    result["requirementResults"][0]["reasons"] = ["NO_ADMISSIBLE_EVIDENCE", "PREDICATE_SATISFIED"]
    assert failures(compare_evaluator(case, result)) == [
        "requirement height-completeness: reasons must not include PREDICATE_SATISFIED; "
        "got [NO_ADMISSIBLE_EVIDENCE, PREDICATE_SATISFIED]"
    ]


def test_error_codes_are_a_code_set() -> None:
    case = evaluator_case(
        evaluationStatus="error", result=None, errors={"mustInclude": ["INVALID_REQUEST"]}
    )
    result = decision(case)
    result["errors"] = [{"code": "INVALID_PROFILE", "message": "x"}]
    comparison = compare_evaluator(case, result)
    assert failures(comparison) == ["errors must include INVALID_REQUEST; got [INVALID_PROFILE]"]
    assert comparison.additional_codes == ["errors: INVALID_PROFILE"]


def test_accepted_trace_is_an_exact_set() -> None:
    """AC-24: no missing and no extra entry; order does not matter."""
    case = evaluator_case()
    result = decision(case)
    trace = result["requirementResults"][0]["acceptedTrace"]
    trace.append({"report": REPORT, "assertion": "a3", "predicate": "FAIL"})
    expected = (
        "requirement height-completeness: acceptedTrace must be exactly "
        f"[{{{REPORT}, a2, PASS}}]; got [{{{REPORT}, a2, PASS}}, {{{REPORT}, a3, FAIL}}]"
    )
    assert failures(compare_evaluator(case, result)) == [expected]
    trace.reverse()
    trace.pop(0)
    assert failures(compare_evaluator(case, result)) == []
    trace.clear()
    assert len(failures(compare_evaluator(case, result))) == 1


def test_excluded_trace_entries_must_appear() -> None:
    """AC-24: listed exclusions must appear with their codes; others are notes."""
    case = evaluator_case()
    result = decision(case)
    excluded = result["requirementResults"][0]["excludedTrace"]
    excluded.append({"report": "https://other.example/r", "reasons": ["UNTRUSTED_ISSUER"]})
    comparison = compare_evaluator(case, result)
    assert failures(comparison) == []
    assert comparison.notes == [
        "requirement height-completeness: additional exclusion of report "
        "https://other.example/r with reasons [UNTRUSTED_ISSUER]"
    ]
    excluded[0]["reasons"] = ["NOT_YET_VALID"]
    assert failures(compare_evaluator(case, result)) == [
        f"requirement height-completeness: excludedTrace report {REPORT} (assertion a1): "
        "reasons must include EXPIRED; got [NOT_YET_VALID]"
    ]
    excluded[0]["assertion"] = "a9"
    assert failures(compare_evaluator(case, result)) == [
        f"requirement height-completeness: excludedTrace must contain report {REPORT} "
        "(assertion a1); got no such exclusion"
    ]


def test_excluded_entry_without_assertion_matches_any_assertion() -> None:
    case = evaluator_case()
    del case.document["expected"]["requirementResults"][0]["excludedTrace"][0]["assertion"]
    result = decision(case)
    result["requirementResults"][0]["excludedTrace"] = [
        {"report": REPORT, "assertion": "zz", "reasons": ["NOT_YET_VALID"]},
        {"report": REPORT, "assertion": "a1", "reasons": ["EXPIRED", "STALE_ASSESSMENT"]},
    ]
    comparison = compare_evaluator(case, result)
    assert failures(comparison) == []
    assert comparison.additional_codes == [
        f"height-completeness: excluded report {REPORT} (assertion a1): STALE_ASSESSMENT"
    ]


def test_additional_requirement_results_are_listed() -> None:
    """EC-9."""
    case = evaluator_case()
    result = decision(case)
    extra = copy.deepcopy(result["requirementResults"][0])
    extra["id"] = "unknown-requirement"
    result["requirementResults"].append(extra)
    result["requirementResults"].append(copy.deepcopy(extra))
    comparison = compare_evaluator(case, result)
    assert failures(comparison) == []
    assert comparison.notes == [
        "requirement unknown-requirement has more than one result",
        "additional requirement result unknown-requirement",
    ]


@pytest.mark.parametrize(
    ("member", "value", "message"),
    [
        ("type", "FitnessReport", 'type must be FitnessDecision; got "FitnessReport"'),
        ("specVersion", "0.2", 'specVersion must be 0.3-draft; got "0.2"'),
        (
            "request",
            {"id": REQUEST["id"], "digest": {"algorithm": "sha-256", "value": "2" * 64}},
            f"request must be {REQUEST['id']} (sha-256:{'1' * 64}); "
            f"got {REQUEST['id']} (sha-256:{'2' * 64})",
        ),
        (
            "request",
            {"id": "https://x.example/r", "digest": REQUEST["digest"]},
            f"request must be {REQUEST['id']} (sha-256:{'1' * 64}); "
            f"got https://x.example/r (sha-256:{'1' * 64})",
        ),
    ],
)
def test_fixed_decision_members(member: str, value: Json, message: str) -> None:
    """AC-25: OFF §11 fixes type, specVersion and request."""
    case = evaluator_case()
    result = decision(case)
    result[member] = value
    assert failures(compare_evaluator(case, result)) == [message]


def test_error_case_compares_only_listed_requirements() -> None:
    """AC-26."""
    case = evaluator_case(
        evaluationStatus="error", result=None, errors={"mustInclude": ["INVALID_REQUEST"]}
    )
    case.document["expected"]["requirementResults"] = []
    result = decision(case)
    assert result["requirementResults"] == []
    assert failures(compare_evaluator(case, result)) == []
    partial = evaluator_case(
        evaluationStatus="error", result=None, errors={"mustInclude": ["INVALID_REQUEST"]}
    )
    result = decision(partial)
    result["requirementResults"].append({**result["requirementResults"][0], "id": "other"})
    assert failures(compare_evaluator(partial, result)) == []
    result["requirementResults"] = []
    assert failures(compare_evaluator(partial, result)) == [
        "requirement height-completeness must have a result; got no result"
    ]


# ---------------------------------------------------------------- verifier


def verifier_case(expected: Json) -> Case:
    return make_case("core-verifier", {}, expected, section="8.1")


def test_verifier_accepted() -> None:
    """AC-27."""
    case = verifier_case({"accepted": True})
    assert failures(compare_verifier(case, verify(dict(case.document)))) == []
    assert failures(compare_verifier(case, {"accepted": False, "reasons": ["EXPIRED"]})) == [
        "the report must be accepted; got accepted: false, reasons [EXPIRED]"
    ]
    assert failures(compare_verifier(case, {"accepted": True, "reasons": ["EXPIRED"]})) == [
        "an accepted report must have no reasons; got [EXPIRED]"
    ]


def test_verifier_rejected() -> None:
    """AC-27 and the design-system example message."""
    case = verifier_case(
        {"accepted": False, "reasons": {"mustInclude": ["EXPIRED"], "mustNotInclude": ["X"]}}
    )
    comparison = compare_verifier(case, {"accepted": False, "reasons": ["EXPIRED", "INVALID_TIME"]})
    assert failures(comparison) == []
    assert comparison.additional_codes == ["INVALID_TIME"]
    assert failures(compare_verifier(case, {"accepted": False, "reasons": ["INVALID_TIME"]})) == [
        "reasons must include EXPIRED; got [INVALID_TIME] (accepted: false)"
    ]
    assert failures(compare_verifier(case, {"accepted": True})) == [
        "the report must be rejected; got accepted: true",
        "reasons must include EXPIRED; got [] (accepted: true)",
    ]
    assert failures(compare_verifier(case, {"accepted": False, "reasons": ["EXPIRED", "X"]})) == [
        "reasons must not include X; got [EXPIRED, X] (accepted: false)"
    ]


def test_verifier_rejected_without_required_codes() -> None:
    case = verifier_case({"accepted": False, "reasons": {}})
    assert failures(compare_verifier(case, {"accepted": False, "reasons": []})) == []


# ---------------------------------------------------------------- validator


def validator_case(expected: Json) -> Case:
    return make_case("core-validator", {}, expected, section="4.1")


def test_validator_valid() -> None:
    """AC-28: valid true with any error fails."""
    case = validator_case({"valid": True})
    assert failures(compare_validator(case, validate(dict(case.document)))) == []
    assert failures(
        compare_validator(case, {"valid": True, "errors": [{"code": "INVALID_PROFILE"}]})
    ) == ["a valid object must have no errors; got [INVALID_PROFILE]"]
    assert failures(
        compare_validator(case, {"valid": False, "errors": [{"code": "INVALID_PROFILE"}]})
    ) == ["the object must be valid; got valid: false, errors [INVALID_PROFILE]"]


def test_validator_entries_with_and_without_pointer() -> None:
    """AC-28: a pointer must match exactly, no pointer matches any; detail is ignored."""
    case = validator_case(
        {
            "valid": False,
            "errors": {
                "mustInclude": [
                    {"code": "INVALID_PROFILE", "pointer": "/unexpected"},
                    {"code": "INVALID_VALUE"},
                ],
                "mustNotInclude": [{"code": "RESOURCE_LIMIT"}],
            },
        }
    )
    good: dict[str, Any] = {
        "valid": False,
        "errors": [
            {"code": "INVALID_PROFILE", "pointer": "/unexpected", "detail": "anything"},
            {"code": "INVALID_VALUE", "pointer": "/x/0", "detail": "other"},
            {"code": "UNIT_MISMATCH", "pointer": "/y"},
        ],
    }
    comparison = compare_validator(case, good)
    assert failures(comparison) == []
    assert comparison.additional_codes == ['UNIT_MISMATCH at "/y"']
    wrong_pointer = copy.deepcopy(good)
    wrong_pointer["errors"][0]["pointer"] = "/other"
    assert failures(compare_validator(case, wrong_pointer)) == [
        'errors must include INVALID_PROFILE at "/unexpected"; got '
        '[INVALID_PROFILE at "/other", INVALID_VALUE at "/x/0", UNIT_MISMATCH at "/y"]'
    ]
    forbidden = copy.deepcopy(good)
    forbidden["errors"].append({"code": "RESOURCE_LIMIT"})
    assert failures(compare_validator(case, forbidden))[0].startswith(
        "errors must not include RESOURCE_LIMIT; got ["
    )
    assert failures(compare_validator(case, {"valid": True}))[0] == (
        "the object must be invalid; got valid: true"
    )


# ---------------------------------------------------------------- issuer


def issuer_case(suite: Suite) -> Case:
    path = suite.case_dir("core-issuer")
    document = json.loads((path / "case.json").read_bytes())
    return Case(document["id"], "core-issuer", "active", path, document)


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def private_key(case: Case) -> ec.EllipticCurvePrivateKey:
    jwk = json.loads((case.path / "keys" / "TEST-ONLY-issuer-a.private.jwk.json").read_bytes())
    scalar = int.from_bytes(base64.urlsafe_b64decode(jwk["d"] + "=" * (-len(jwk["d"]) % 4)))
    return ec.derive_private_key(scalar, ec.SECP256R1())


def signed(
    case: Case, header: bytes, payload: bytes, key: ec.EllipticCurvePrivateKey | None = None
) -> bytes:
    signing_input = f"{b64(header)}.{b64(payload)}".encode()
    der = (key or private_key(case)).sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = decode_dss_signature(der)
    return signing_input + b"." + b64(r.to_bytes(32, "big") + s.to_bytes(32, "big")).encode()


def credential(case: Case) -> Json:
    return json.loads((case.path / "expected-credential.json").read_bytes())


HEADER = b'{"kid":"https://validator.example/issuer#key-1","alg":"ES256","cty":"vc","typ":"vc+jwt"}'


def test_issuer_correct_jws_passes(suite: Suite) -> None:
    """AC-29: header member order is free, payload compared after JCS."""
    case = issuer_case(suite)
    assert failures(compare_issuer(case, sign(case.path, dict(case.document)))) == []
    pretty = json.dumps(credential(case), indent=2).encode()
    assert failures(compare_issuer(case, signed(case, HEADER, pretty))) == []


def test_issuer_header_must_equal_the_expected_object(suite: Suite) -> None:
    case = issuer_case(suite)
    header = (
        b'{"alg":"ES256","typ":"JWT","cty":"vc","kid":"https://validator.example/issuer#key-1"}'
    )
    assert failures(
        compare_issuer(case, signed(case, header, rfc8785.dumps(credential(case))))
    ) == [
        'the protected header must be {"alg":"ES256","typ":"vc+jwt","cty":"vc",'
        '"kid":"https://validator.example/issuer#key-1"}; got {"alg":"ES256","typ":"JWT",'
        '"cty":"vc","kid":"https://validator.example/issuer#key-1"}'
    ]
    duplicate = HEADER[:-1] + b',"alg":"ES256"}'
    assert failures(compare_issuer(case, signed(case, duplicate, rfc8785.dumps(credential(case)))))[
        0
    ].startswith("the protected header must be strict JSON (§8.1); got member")


def test_issuer_payload_must_equal_the_credential(suite: Suite) -> None:
    case = issuer_case(suite)
    changed = credential(case)
    changed["validFrom"] = "2027-01-01T00:00:00Z"
    messages = failures(compare_issuer(case, signed(case, HEADER, rfc8785.dumps(changed))))
    assert messages == [
        f"the payload must equal the credential {REPORT} after JCS; "
        "got a different payload (members differ: validFrom)"
    ]
    wrapped = {"vc": credential(case)}
    messages = failures(compare_issuer(case, signed(case, HEADER, rfc8785.dumps(wrapped))))
    assert messages[0] == "the payload must not be wrapped in a vc claim (§8.1); got a vc member"
    assert len(messages) == 2
    nan = failures(compare_issuer(case, signed(case, HEADER, b'{"a":NaN}')))
    assert nan == ["the payload must be strict JSON (§8.1); got NaN is not a JSON number"]
    array = failures(compare_issuer(case, signed(case, HEADER, b"[1]")))
    assert array == [
        f"the payload must equal the credential {REPORT} after JCS; got a different payload"
    ]
    huge = failures(compare_issuer(case, signed(case, HEADER, b'{"a":1e400}')))
    assert huge[0].startswith("the payload must have a JCS form; got no JCS form")


def _flip_signature(jws: bytes) -> bytes:
    """Change the first signature character (it carries six significant bits)."""
    head, signature = jws.rsplit(b".", 1)
    first = b"B" if signature[:1] == b"A" else b"A"
    return head + b"." + first + signature[1:]


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda jws: jws + b".x", "the JWS must have three segments (§8.1); got 4 segments"),
        (
            lambda jws: jws.rsplit(b".", 1)[0],
            "the JWS must have three segments (§8.1); got 2 segments",
        ),
        (lambda jws: jws + b"\n", "the signature segment must be strict unpadded base64url (§8.1)"),
        (lambda jws: jws + b"=", "the signature segment must be strict unpadded base64url (§8.1)"),
        (lambda jws: b"\xff" + jws, "the JWS must be a compact serialization in ASCII (§8.1)"),
        (
            lambda jws: jws.split(b".")[0] + b"+." + b".".join(jws.split(b".")[1:]),
            "the header segment must be strict unpadded base64url (§8.1)",
        ),
        (
            _flip_signature,
            "the signature must verify with the public key of https://validator.example/keys/issuer-a",
        ),
        (
            lambda jws: jws.rsplit(b".", 1)[0] + b"." + b64(b"\x01" * 70).encode(),
            "the signature must be the 64-byte R||S encoding (§8.1); got 70 bytes",
        ),
    ],
)
def test_issuer_fixed_checks_fail_the_case(suite: Suite, mutate: Any, message: str) -> None:
    """AC-29, AC-33: each fixed §8.1 check fails the case with a message naming it."""
    case = issuer_case(suite)
    jws = mutate(sign(case.path, dict(case.document)))
    found = failures(compare_issuer(case, jws))
    assert any(text.startswith(message) for text in found), found


def test_issuer_der_signature_fails(suite: Suite) -> None:
    case = issuer_case(suite)
    signing_input = f"{b64(HEADER)}.{b64(rfc8785.dumps(credential(case)))}".encode()
    der = private_key(case).sign(signing_input, ec.ECDSA(hashes.SHA256()))
    found = failures(compare_issuer(case, signing_input + b"." + b64(der).encode()))
    assert found[0].startswith("the signature must be the 64-byte R||S encoding")


def test_issuer_signature_of_another_key_fails(suite: Suite) -> None:
    case = issuer_case(suite)
    other = ec.derive_private_key(12345, ec.SECP256R1())
    found = failures(
        compare_issuer(case, signed(case, HEADER, rfc8785.dumps(credential(case)), other))
    )
    assert found == [
        "the signature must verify with the public key of https://validator.example/keys/issuer-a "
        "(§8.1); got a signature that does not verify"
    ]
    zero = f"{b64(HEADER)}.{b64(rfc8785.dumps(credential(case)))}." + b64(bytes(64))
    assert failures(compare_issuer(case, zero.encode()))[0].startswith("the signature must verify")
    assert encode_dss_signature(1, 1)


@pytest.mark.parametrize(
    ("segment", "decoded"),
    [("", b""), ("YQ", b"a"), ("YR", None), ("Y", None), ("YQ==", None), ("Y Q", None)],
)
def test_strict_base64url(segment: str, decoded: bytes | None) -> None:
    assert b64url_decode(segment) == decoded


def test_failure_message_form() -> None:
    """AC-30: every failure text is "<expectation>; got <actual>"."""
    comparison = Comparison()
    code_set(comparison, "reasons", {"mustInclude": ["A"]}, [])
    assert comparison.failures == ["reasons must include A; got []"]
