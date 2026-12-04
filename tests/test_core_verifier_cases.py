"""The core verifier cases of OFF §8.1 (PROJ-7) as committed under ``cases/core-verifier``.

These tests check the suite's own guarantees: the 41 ids and their expected results, that every
rejected variant differs from the valid baseline JWS (A1) in exactly its one described respect,
that the signatures are what the cases claim, and that every rejection rule of §8.1 and every
verifier item of the briefing is covered. The expected results come from the specification and
are reviewed, not computed here.
"""

import atexit
import base64
import calendar
import functools
import hashlib
import hmac
import json
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

from helpers import assert_deciding_sections, copy_sources, is_e2e
from off_conformance.generator import generate_suite
from off_conformance.keys import CURVE_ORDER, derive_key
from runner_support import E2E_PASSED, PROJ15_PASSED, full_support_adapter, load_summary, run

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-verifier"
KID_A = "https://issuer-a.example#key-1"
ISSUER_A = "https://issuer-a.example"

Json = Any

ACCEPT: Json = {"accepted": True}


def _reject(code: str) -> Json:
    return {"accepted": False, "reasons": {"mustInclude": [code], "mustNotInclude": []}}


SIG, TRUST, VALUE, TIME = "INVALID_SIGNATURE", "UNTRUSTED_ISSUER", "INVALID_VALUE", "INVALID_TIME"

TABLE: dict[str, tuple[str, Json, tuple[str, ...]]] = {
    "A1": ("verifier-baseline-rfc6979-001", ACCEPT, ("8.2",)),
    "A2": ("verifier-nonce-label-001", ACCEPT, ()),
    "A3": ("verifier-short-r-001", ACCEPT, ()),
    "A4": ("verifier-short-s-001", ACCEPT, ()),
    "A5": ("verifier-high-s-001", ACCEPT, ()),
    "A6": ("verifier-payload-not-jcs-001", ACCEPT, ()),
    "A7": ("verifier-header-member-order-001", ACCEPT, ()),
    "A8": ("verifier-second-policy-key-001", ACCEPT, ("8.2",)),
    "B1": ("verifier-alg-none-001", _reject(SIG), ()),
    "B2": ("verifier-alg-hmac-001", _reject(SIG), ()),
    "B3": ("verifier-alg-es384-001", _reject(SIG), ()),
    "B4": ("verifier-der-signature-001", _reject(SIG), ()),
    "B5": ("verifier-signature-truncated-001", _reject(SIG), ()),
    "B6": ("verifier-signature-extended-001", _reject(SIG), ()),
    "B7": ("verifier-header-unknown-member-001", _reject(SIG), ()),
    "B8": ("verifier-header-crit-001", _reject(SIG), ()),
    "B9": ("verifier-header-b64-false-001", _reject(SIG), ()),
    "B10": ("verifier-typ-missing-001", _reject(SIG), ()),
    "B11": ("verifier-typ-wrong-001", _reject(SIG), ()),
    "B12": ("verifier-cty-missing-001", _reject(SIG), ()),
    "B13": ("verifier-cty-wrong-001", _reject(SIG), ()),
    "B14": ("verifier-header-duplicate-member-001", _reject(SIG), ("4.1",)),
    "B15": ("verifier-b64-padding-001", _reject(SIG), ()),
    "B16": ("verifier-b64-standard-alphabet-001", _reject(SIG), ()),
    "B17": ("verifier-b64-noncanonical-bits-001", _reject(SIG), ()),
    "B18": ("verifier-b64-whitespace-001", _reject(SIG), ()),
    "B19": ("verifier-segments-two-001", _reject(SIG), ()),
    "B20": ("verifier-segments-four-001", _reject(SIG), ()),
    "B21": ("verifier-payload-reformatted-001", _reject(SIG), ()),
    "B22": ("verifier-payload-tampered-001", _reject(SIG), ()),
    "B23": ("verifier-wrong-signing-key-001", _reject(SIG), ("8.2",)),
    "B24": ("verifier-embedded-jwk-001", _reject(SIG), ("8.2",)),
    "C1": ("verifier-kid-not-in-policy-001", _reject(TRUST), ("8.2",)),
    "C2": ("verifier-issuer-not-in-policy-001", _reject(TRUST), ("8.2",)),
    "C3": ("verifier-kid-of-other-issuer-001", _reject(TRUST), ("8.2",)),
    "D1": ("verifier-vc-wrapper-001", _reject(VALUE), ("6.1", "6.3")),
    "D2": ("verifier-jwt-claims-001", _reject(VALUE), ("6.1", "6.3")),
    "D3": ("verifier-payload-duplicate-member-001", _reject(VALUE), ("4.1", "6.1", "6.3")),
    "D4": ("verifier-proof-member-001", _reject(VALUE), ("6.1", "6.3")),
    "D5": ("verifier-missing-member-001", _reject(VALUE), ("6.1", "6.3")),
    "D6": ("verifier-validity-order-001", _reject(TIME), ("6.1", "6.3")),
}
"""Case number of the PROJ-7 tables → case id, expected result and the deciding sections
besides §8.1."""

ID = {number: ident for number, (ident, _, _) in TABLE.items()}

SIGNER = {"A8": "issuer-a-2", "B23": "forger", "B24": "forger", "C2": "issuer-x"}
"""The key that signs a case's report, where it is not ``issuer-a``."""

RULES: tuple[tuple[str, str], ...] = (
    ("§8.1: alg none", "alg none"),
    ("§8.1: HMAC algorithms", "HMAC algorithms"),
    ("§8.1: other unnegotiated algorithms", "unnegotiated algorithms"),
    ("§8.1: unknown header members", "unknown header member"),
    ("§8.1: malformed encodings", "malformed encoding"),
    ("§8.1: duplicate JSON members", "duplicate JSON members"),
    ("§8.1: payloads outside the fixed OFF credential shape", "outside the credential shape"),
    ("§8.1: ASN.1 DER signatures", "DER signature"),
    ("§8.1: a key delivered by the report", "key delivered by the report"),
    ("§8.1: legacy vc wrapper", "vc wrapper"),
    ("§8.1: registered JWT claims", "registered JWT claims"),
    ("§8.1: embedded proof member", "embedded proof member"),
    ("briefing §4.2: alg none and HMAC algorithms", "HMAC algorithms"),
    ("briefing §4.2: DER-encoded signatures", "DER signature"),
    ("briefing §4.2: unknown header members", "unknown header member"),
    ("briefing §4.2: a missing typ", "missing typ"),
    ("briefing §4.2: a wrong typ", "wrong typ"),
    ("briefing §4.2: a missing cty", "missing cty"),
    ("briefing §4.2: a wrong cty", "wrong cty"),
    ("briefing §4.2: legacy vc wrappers", "vc wrapper"),
    ("briefing §4.2: registered JWT claims", "registered JWT claims"),
    ("briefing §4.2: payloads reformatted after signing", "reformatted after signing"),
    ("briefing §4.2: keys delivered in the report", "key delivered by the report"),
    ("briefing §4.2: malformed base64url", "malformed base64url"),
    ("briefing §4.2: duplicate members in the header", "duplicate member in the protected header"),
    ("briefing §4.2: duplicate members in the payload", "duplicate member in the payload"),
)
"""The committed coverage list (AC-7): each rejection rule of OFF §8.1 and each verifier item
of briefing §4.2, with the tag phrase an active case's description must contain. "Invalid key
types" of §8.1 is a property of the trust policy and belongs to the validator cases (PROJ-8)."""

ALLOWED_HOSTS = {"www.w3.org", "www.open-fitness-framework.org", "qudt.org"}


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


@functools.cache
def _generated() -> Path:
    """The class directory of a generated copy of the suite, with the git-ignored JWS."""
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj7-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root / "cases" / "core-verifier"


def _case(number: str) -> Json:
    return _load(_generated() / ID[number] / "case.json")


def _jws(number: str) -> str:
    return (_generated() / ID[number] / "report.jwt").read_text(encoding="ascii")


def _policy(number: str) -> Json:
    return _load(_generated() / ID[number] / "trust-policy.json")


def _b64(text: str) -> bytes:
    """Lenient base64url decoding (for comparing defects, not for verifying)."""
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _pairs(segment: str) -> list[tuple[str, Json]]:
    """The top-level members of a JSON segment in order, duplicates kept."""
    pairs: list[tuple[str, Json]] = json.loads(_b64(segment), object_pairs_hook=lambda p: p)
    return pairs


def _json(segment: str) -> Json:
    return json.loads(_b64(segment))


def _public(name: str) -> ec.EllipticCurvePublicKey:
    return derive_key(name).public_key()


def _jwk_key(jwk: Json) -> ec.EllipticCurvePublicKey:
    x, y = (int.from_bytes(_b64(jwk[c]), "big") for c in ("x", "y"))
    return ec.EllipticCurvePublicNumbers(x, y, ec.SECP256R1()).public_key()


def _verifies(jws: str, key: ec.EllipticCurvePublicKey) -> bool:
    """Whether a three-segment JWS has a 64-byte R||S ES256 signature that ``key`` verifies."""
    header, payload, signature = jws.split(".")
    raw = _b64(signature)
    if len(raw) != 64:
        return False
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    try:
        key.verify(der, f"{header}.{payload}".encode("ascii"), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def _policy_key(policy: Json, kid: str) -> tuple[str, Json] | None:
    for entry in policy["trustedIssuers"]:
        for key in entry["keys"]:
            if key["id"] == kid:
                return entry["issuer"], key["key"]
    return None


@functools.cache
def _baseline() -> tuple[str, str, str]:
    header, payload, signature = _jws("A1").split(".")
    return header, payload, signature


# AC-1 ------------------------------------------------------------------------------------------


def test_core_verifier_has_exactly_the_41_cases() -> None:
    """AC-1: the 41 ids of the tables, nothing else in the class directory."""
    names = sorted(
        path.name
        for path in CLASS_DIR.iterdir()
        if not path.name.startswith(".") and not is_e2e(path)
    )
    assert len(TABLE) == 41
    assert names == sorted(ID.values())


@pytest.mark.parametrize("number", list(TABLE))
def test_status_inputs_and_expected_result(number: str) -> None:
    """AC-1: status active, the two verifier inputs, the listed expected result."""
    case = _case(number)
    assert case["id"] == ID[number]
    assert case["class"] == "core-verifier"
    assert case["status"] == "active"
    assert case["extensions"] == []
    assert sorted(case["inputs"]) == ["report", "trustPolicy"]
    assert case["inputs"]["report"]["id"] == "https://issuer-a.example/reports/baseline.jwt"
    assert case["expected"] == TABLE[number][1]


# AC-2 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", list(TABLE))
def test_spec_refs_and_description(number: str) -> None:
    """AC-2: §8.1 first, then exactly the deciding sections; one or two sentences naming a
    section and, for a rejection, the expected code."""
    case = _case(number)
    sections = [ref["section"] for ref in case["specRefs"]]
    assert_deciding_sections(case, ["8.1", *TABLE[number][2]])
    description = case["description"]
    sentences = re.findall(r"[.!?](?:\s|$)", description)
    assert 1 <= len(sentences) <= 2, description
    assert set(re.findall(r"§(\d+(?:\.\d+)*)", description)) & set(sections), description
    for code in case["expected"].get("reasons", {}).get("mustInclude", []):
        assert code in description


# AC-3 ------------------------------------------------------------------------------------------


Check = Callable[[list[str]], None]


def _same(segments: list[str], *which: int) -> None:
    baseline = _baseline()
    for index in which:
        assert segments[index] == baseline[index], index


def _header_is(expected: list[tuple[str, Json]]) -> Check:
    def check(segments: list[str]) -> None:
        assert len(segments) == 3
        _same(segments, 1)
        assert _pairs(segments[0]) == expected

    return check


def _header_set(member: str, value: Json) -> Check:
    pairs = [(name, value if name == member else old) for name, old in _baseline_header()]
    if member not in dict(pairs):
        pairs.append((member, value))
    return _header_is(pairs)


def _header_removed(member: str) -> Check:
    return _header_is([(n, v) for n, v in _baseline_header() if n != member])


def _baseline_header() -> list[tuple[str, Json]]:
    return [("alg", "ES256"), ("typ", "vc+jwt"), ("cty", "vc"), ("kid", KID_A)]


def _payload_is(change: Callable[[Json], Json]) -> Check:
    def check(segments: list[str]) -> None:
        assert len(segments) == 3
        _same(segments, 0)
        assert _json(segments[1]) == change(_json(_baseline()[1]))

    return check


def _with(**members: Json) -> Callable[[Json], Json]:
    return lambda payload: {**payload, **members}


def _signature_is(change: Callable[[bytes], bytes]) -> Check:
    def check(segments: list[str]) -> None:
        assert len(segments) == 3
        _same(segments, 0, 1)
        assert segments[2] == _b64url(change(_b64(_baseline()[2])))

    return check


def _der(raw: bytes) -> bytes:
    return encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))


def _hmac(segments: list[str]) -> None:
    _same(segments, 1)
    assert _pairs(segments[0]) == [("alg", "HS256"), *_baseline_header()[1:]]
    key = derive_key("issuer-a").point_bytes()
    mac = hmac.new(key, f"{segments[0]}.{segments[1]}".encode("ascii"), hashlib.sha256)
    assert segments[2] == _b64url(mac.digest())


def _alg_none(segments: list[str]) -> None:
    _same(segments, 1)
    assert _pairs(segments[0]) == [("alg", "none"), *_baseline_header()[1:]]
    assert segments[2] == ""


def _padding(segments: list[str]) -> None:
    _same(segments, 1, 2)
    assert segments[0] == _baseline()[0] + "=" * (-len(_baseline()[0]) % 4)
    assert segments[0].endswith("=")


def _alphabet(segments: list[str]) -> None:
    _same(segments, 0, 1)
    assert segments[2] == _baseline()[2].translate(str.maketrans("-_", "+/"))
    assert "+" in segments[2] and "/" in segments[2]


def _noncanonical(segments: list[str]) -> None:
    _same(segments, 0, 1)
    signature, baseline = segments[2], _baseline()[2]
    assert signature[:-1] == baseline[:-1]
    assert signature[-1] != baseline[-1]
    assert _b64(signature) == _b64(baseline)


def _whitespace(segments: list[str]) -> None:
    _same(segments, 0, 2)
    assert segments[1].count(" ") == 1
    assert segments[1].replace(" ", "") == _baseline()[1]


def _reformatted(segments: list[str]) -> None:
    _same(segments, 0, 2)
    assert segments[1] != _baseline()[1]
    assert _json(segments[1]) == _json(_baseline()[1])
    assert b"\n  " in _b64(segments[1])


def _forged(segments: list[str]) -> None:
    _same(segments, 0, 1)
    assert segments[2] != _baseline()[2]


def _embedded_jwk(segments: list[str]) -> None:
    _same(segments, 1)
    jwk = derive_key("forger").public_jwk()
    assert _pairs(segments[0]) == [*_baseline_header(), ("jwk", list(jwk.items()))]


def _duplicate_id(segments: list[str]) -> None:
    _same(segments, 0)
    baseline = _pairs(_baseline()[1])
    pairs = _pairs(segments[1])
    index = [name for name, _ in baseline].index("id")
    assert pairs == [*baseline[: index + 1], baseline[index], *baseline[index + 1 :]]


def _tampered(segments: list[str]) -> None:
    _same(segments, 0, 2)
    assert _json(segments[1]) == _with(validUntil="2028-06-10T10:00:00Z")(_json(_baseline()[1]))


def _other_issuer(segments: list[str]) -> None:
    assert len(segments) == 3
    kid = "https://issuer-x.example#key-1"
    assert _pairs(segments[0]) == [*_baseline_header()[:3], ("kid", kid)]
    assert _json(segments[1]) == _with(issuer="https://issuer-x.example")(_json(_baseline()[1]))


def _without(member: str) -> Callable[[Json], Json]:
    return lambda payload: {k: v for k, v in payload.items() if k != member}


DEFECT: dict[str, Check] = {
    "B1": _alg_none,
    "B2": _hmac,
    "B3": _header_set("alg", "ES384"),
    "B4": _signature_is(_der),
    "B5": _signature_is(lambda raw: raw[:63]),
    "B6": _signature_is(lambda raw: raw + b"\x00"),
    "B7": _header_set("x5u", "https://issuer-a.example/keys/key-1.pem"),
    "B8": _header_set("crit", ["exp"]),
    "B9": _header_set("b64", False),
    "B10": _header_removed("typ"),
    "B11": _header_set("typ", "JWT"),
    "B12": _header_removed("cty"),
    "B13": _header_set("cty", "json"),
    "B14": _header_is([("alg", "ES256"), *_baseline_header()]),
    "B15": _padding,
    "B16": _alphabet,
    "B17": _noncanonical,
    "B18": _whitespace,
    "B19": lambda segments: (
        None if segments == list(_baseline()[:2]) else pytest.fail(f"{segments}")
    ),
    "B20": lambda segments: (
        None if segments == [*_baseline(), _baseline()[2]] else pytest.fail(f"{segments}")
    ),
    "B21": _reformatted,
    "B22": _tampered,
    "B23": _forged,
    "B24": _embedded_jwk,
    "C1": _header_set("kid", "https://issuer-a.example#key-9"),
    "C2": _other_issuer,
    "C3": _payload_is(_with(issuer="https://issuer-b.example")),
    "D1": _payload_is(lambda payload: {"vc": payload}),
    "D2": _payload_is(_with(iss=ISSUER_A, iat=1781085600, exp=1812621600, nbf=1781085600)),
    "D3": _duplicate_id,
    "D4": _payload_is(
        _with(
            proof={
                "type": "DataIntegrityProof",
                "cryptosuite": "ecdsa-jcs-2019",
                "verificationMethod": KID_A,
                "proofPurpose": "assertionMethod",
                "proofValue": "zIllustrativeProofValueNotASignature",
            }
        )
    ),
    "D5": _payload_is(_without("credentialSubject")),
    "D6": _payload_is(_with(validUntil="2026-06-09T10:00:00Z")),
}
"""AC-3: the one respect in which each case of groups B, C and D differs from A1."""


def test_every_rejected_case_has_a_defect_check() -> None:
    """AC-3: groups B, C and D are exactly the cases with a defect check."""
    assert sorted(DEFECT) == sorted(n for n in TABLE if n[0] in "BCD")


@pytest.mark.parametrize("number", sorted(DEFECT))
def test_rejected_case_differs_from_the_baseline_in_one_respect(number: str) -> None:
    """AC-3: decode header, payload and signature of the case and of A1 and compare them."""
    DEFECT[number](_jws(number).split("."))


def test_defect_check_detects_a_second_defect() -> None:
    """AC-3: a check fails on a JWS with one more defect than described."""
    header, payload, signature = _jws("C3").split(".")
    with pytest.raises(AssertionError):
        DEFECT["C3"]([_b64url(b'{"alg":"ES256"}'), payload, signature])
    with pytest.raises(AssertionError):
        DEFECT["B5"]([header, payload, signature])


def test_time_claims_match_the_credential() -> None:
    """D2: iat and nbf are validFrom, exp is validUntil (seconds since the epoch); D6: the new
    validUntil is before validFrom."""
    baseline = _json(_baseline()[1])
    claims = _json(_jws("D2").split(".")[1])

    def seconds(timestamp: str) -> int:
        return calendar.timegm(time.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ"))

    assert claims["iat"] == claims["nbf"] == seconds(baseline["validFrom"])
    assert claims["exp"] == seconds(baseline["validUntil"])
    assert _json(_jws("D6").split(".")[1])["validUntil"] < baseline["validFrom"]


# AC-4, AC-5, AC-6 ------------------------------------------------------------------------------


@pytest.mark.parametrize("number", [*(n for n in TABLE if n[0] in "AD"), "C2", "C3"])
def test_signature_verifies_under_its_signing_key(number: str) -> None:
    """AC-4: groups A and D and C2/C3 verify with cryptography under the key that signed them."""
    assert _verifies(_jws(number), _public(SIGNER.get(number, "issuer-a")))


@pytest.mark.parametrize("number", [n for n in TABLE if n[0] == "A"])
def test_accepted_case_verifies_under_the_policy_key_of_its_kid(number: str) -> None:
    """AC-4: group A verifies under the key the policy lists for the kid, for the issuer."""
    jws = _jws(number)
    header = _json(jws.split(".")[0])
    found = _policy_key(_policy(number), header["kid"])
    assert found is not None
    issuer, jwk = found
    assert issuer == _json(jws.split(".")[1])["issuer"]
    assert _verifies(jws, _jwk_key(jwk))


def test_nonce_variants_are_what_the_cases_claim() -> None:
    """A2 to A5: another nonce, a short r, a short s, s above n/2."""
    signatures = {n: _b64(_jws(n).split(".")[2]) for n in ("A1", "A2", "A3", "A4", "A5")}
    r_s = {n: (raw[:32], raw[32:]) for n, raw in signatures.items()}
    assert r_s["A2"][0] != r_s["A1"][0]
    assert r_s["A3"][0][0] == 0
    assert r_s["A4"][1][0] == 0
    low = int.from_bytes(r_s["A1"][1], "big")
    assert low <= CURVE_ORDER // 2
    assert r_s["A5"] == (r_s["A1"][0], (CURVE_ORDER - low).to_bytes(32, "big"))


def test_header_and_payload_bytes_of_a6_and_a7() -> None:
    """A6: the payload is the A1 credential indented; A7: the four members in another order."""
    header, payload, _ = _jws("A6").split(".")
    assert header == _baseline()[0]
    assert payload != _baseline()[1]
    assert _json(payload) == _json(_baseline()[1])
    header, payload, _ = _jws("A7").split(".")
    assert payload == _baseline()[1]
    pairs = _pairs(header)
    assert sorted(pairs) == sorted(_baseline_header())
    assert pairs != _baseline_header()


def test_wrong_and_embedded_keys_do_not_verify_with_the_policy_key() -> None:
    """B23 and B24: forger's signature under issuer-a's kid does not verify with issuer-a."""
    for number in ("B23", "B24"):
        jws = _jws(number)
        assert not _verifies(jws, _public("issuer-a"))
        assert _verifies(jws, _public("forger"))


def test_embedded_jwk_case() -> None:
    """AC-5: the policy has the kid, the header has a jwk that is not the policy key, and the
    signature verifies only with that embedded key."""
    jws = _jws("B24")
    header = _json(jws.split(".")[0])
    found = _policy_key(_policy("B24"), header["kid"])
    assert found is not None
    _, policy_jwk = found
    assert header["kid"] == KID_A
    assert {k: header["jwk"][k] for k in ("x", "y")} != {k: policy_jwk[k] for k in ("x", "y")}
    assert _verifies(jws, _jwk_key(header["jwk"]))
    assert not _verifies(jws, _jwk_key(policy_jwk))


def test_second_policy_key_case() -> None:
    """AC-6: the policy lists two keys for issuer-a and the report's kid is the second."""
    policy = _policy("A8")
    (entry,) = [e for e in policy["trustedIssuers"] if e["issuer"] == ISSUER_A]
    assert [key["id"] for key in entry["keys"]] == [KID_A, "https://issuer-a.example#key-2"]
    assert _json(_jws("A8").split(".")[0])["kid"] == entry["keys"][1]["id"]
    assert not _verifies(_jws("A8"), _jwk_key(entry["keys"][0]["key"]))
    assert _policy("A1")["trustedIssuers"][0]["keys"] == entry["keys"][:1]


def test_trust_cases() -> None:
    """C1: no policy key with that kid; C2: no policy entry for issuer-x; C3: issuer-b's entry
    has not the kid that signed it, which is issuer-a's."""
    assert _policy_key(_policy("C1"), _json(_jws("C1").split(".")[0])["kid"]) is None
    issuers = {entry["issuer"] for entry in _policy("C2")["trustedIssuers"]}
    assert _json(_jws("C2").split(".")[1])["issuer"] not in issuers
    kid = _json(_jws("C3").split(".")[0])["kid"]
    found = _policy_key(_policy("C3"), kid)
    assert found is not None
    assert found[0] == ISSUER_A != _json(_jws("C3").split(".")[1])["issuer"]


def test_der_signature_is_der() -> None:
    """B4: the signature segment is the DER form of A1's (r, s)."""
    raw = _b64(_baseline()[2])
    der = _b64(_jws("B4").split(".")[2])
    assert decode_dss_signature(der) == (
        int.from_bytes(raw[:32], "big"),
        int.from_bytes(raw[32:], "big"),
    )


# AC-7 ------------------------------------------------------------------------------------------


def _tag_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("`", "")).lower()


def uncovered_rules(cases: list[Json], rules: tuple[tuple[str, str], ...] = RULES) -> list[str]:
    """The rules whose tag phrase no active core-verifier case's description contains."""
    texts = [
        _tag_text(case.get("description", ""))
        for case in cases
        if case.get("status") == "active" and case.get("class") == "core-verifier"
    ]
    return [rule for rule, tag in rules if not any(_tag_text(tag) in text for text in texts)]


def _all_cases() -> list[Json]:
    return [_load(path) for path in sorted(REPO.glob("cases/*/*/case.json"))]


def test_every_rule_is_covered_by_an_active_case() -> None:
    """AC-7: every §8.1 rejection rule and every verifier item of briefing §4.2."""
    assert len({rule for rule, _ in RULES}) == len(RULES)
    missing = uncovered_rules(_all_cases())
    assert not missing, "rules without an active verifier case: " + "; ".join(missing)


def test_rule_coverage_names_an_uncovered_rule() -> None:
    """AC-7: a rule whose only case is not active counts as missing and is named."""
    cases = [case for case in _all_cases() if case["id"] != ID["D4"]]
    disputed = dict(_case("D4"), status="disputed")
    assert uncovered_rules([*cases, disputed]) == ["§8.1: embedded proof member"]


# AC-11 -----------------------------------------------------------------------------------------


def test_all_cases_pass_with_the_fake_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-11: the fake adapter answering exactly the expected results passes every case."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(capsys, _generated().parents[1], adapter, "--jobs", "4", report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    classes = load_summary(report_dir)["classes"]
    assert classes["core-verifier"]["passed"] == 41 + E2E_PASSED["core-verifier"]
    # 29 (PROJ-6) + 38 active (PROJ-10) + the PROJ-11 end-to-end cases + PROJ-15
    assert classes["core-evaluator"]["passed"] == (
        67 + E2E_PASSED["core-evaluator"] + PROJ15_PASSED["core-evaluator"]
    )
    assert classes["core-evaluator"]["disputedPassed"] == 3
    for totals in (classes["core-verifier"], classes["core-evaluator"]):
        assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0


# AC-10 and the fixture world -------------------------------------------------------------------


def _strings(value: Json) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, member in value.items():
            yield name
            yield from _strings(member)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def test_sources_use_example_names_only() -> None:
    """Every URI host in the verifier sources is a reserved .example name."""
    for path in sorted(path for path in CLASS_DIR.glob("*/src/*.json") if not is_e2e(path)):
        for text in _strings(_load(path)):
            for host in re.findall(r"https?://([^/#?\s\"]+)", text):
                assert host.endswith(".example") or host in ALLOWED_HOSTS, (path, text)


def _committed_outputs(case_dir: Path) -> Iterator[Path]:
    yield from (case_dir / name for name in ("case.json", "artifacts.json", ".gitignore"))
    for entry in _load(case_dir / "src" / "manifest.json")["artifacts"]:
        sign = entry.get("sign") or {}
        if "credentialOutput" in sign:
            yield case_dir / sign["credentialOutput"]
        if sign or entry.get("source", "").startswith(("fixtures:", "examples:")):
            continue
        yield case_dir / entry["output"]


def _git_ignored(git: str, paths: list[str]) -> list[str]:
    """The paths ``git check-ignore`` reports as ignored.

    The paths go to git as bytes: text mode would turn ``\n`` into ``\r\n`` on Windows, and
    git would read every path with a trailing carriage return.
    """
    ignored = subprocess.run(  # noqa: S603 - fixed git command on repository paths
        [git, "check-ignore", "--no-index", "--stdin"],
        input="\n".join(paths).encode("utf-8") + b"\n",
        capture_output=True,
        cwd=REPO,
        check=False,
    )
    assert ignored.returncode in (0, 1), ignored.stderr
    return ignored.stdout.decode("utf-8").split()


def test_committed_outputs_are_not_git_ignored_and_no_jws_is_committed() -> None:
    """AC-10: the readable outputs are committed; no JWS and no private key is."""
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        (path.relative_to(REPO)).as_posix()
        for case_dir in sorted(CLASS_DIR.iterdir())
        for path in _committed_outputs(case_dir)
    ]
    assert len(paths) > 41 * 3
    assert _git_ignored(git, paths) == [], "committed outputs ignored by git"
    jws = [f"cases/core-verifier/{ident}/report.jwt" for ident in ID.values()]
    assert _git_ignored(git, jws) == jws
