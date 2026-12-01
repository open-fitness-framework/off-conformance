"""Name-derived test keys and the two ECDSA signing paths (PROJ-4 AC-12, AC-14 to AC-16,
AC-18, AC-19, EC-6; RFC 6979 A.2.5; FIPS 186-5 §6.4)."""

import hashlib

import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from off_conformance import ecdsa
from off_conformance.keys import (
    CURVE_ORDER,
    TestKey,
    derive_key,
    derive_scalar,
    key_name_problem,
    private_key_path,
)

# RFC 6979 A.2.5 (ECDSA, 256 bits, prime field, P-256) with SHA-256: the published test vector.
VECTOR_X = int("C9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721", 16)
VECTOR_UX = int("60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6", 16)
VECTOR_UY = int("7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299", 16)
VECTORS = {
    b"sample": (
        int("A6E3C57DD01ABE90086538398355DD4C3B17AA873382B0F24D6129493D8AAD60", 16),
        int("EFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716", 16),
        int("F7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8", 16),
    ),
    b"test": (
        int("D16B6AE827F17175E040871A1C7EC3500192C4C92677336EC2537ACAEE0008E0", 16),
        int("F1ABB023518351CD71D881567B1EA663ED3EFCF6C5132B354F28D3B0B7D38367", 16),
        int("019F4113742A2B14BD25926B49C649155F267E60D3814B4C0CC84250E46F0083", 16),
    ),
}


def _vector_key() -> TestKey:
    return TestKey("rfc6979-a-2-5", VECTOR_X, VECTOR_UX, VECTOR_UY)


def test_vector_key_matches_its_published_public_key() -> None:
    numbers = ec.derive_private_key(VECTOR_X, ec.SECP256R1()).public_key().public_numbers()
    assert (numbers.x, numbers.y) == (VECTOR_UX, VECTOR_UY)


def test_scalar_is_derived_from_the_name() -> None:
    """AC-12."""
    expected = int.from_bytes(hashlib.sha256(b"off-conformance test key: issuer-a").digest())
    key = derive_key("issuer-a")
    assert key.d == expected % CURVE_ORDER
    numbers = ec.derive_private_key(key.d, ec.SECP256R1()).public_key().public_numbers()
    assert (key.x, key.y) == (numbers.x, numbers.y)
    assert key.public_key().public_numbers() == numbers
    assert key.private_key().private_numbers().private_value == key.d


def test_coordinates_are_base64url_of_32_bytes() -> None:
    """AC-12: the values of @key:issuer-a.x / .y."""
    import base64

    key = derive_key("issuer-a")
    for text, value in ((key.x_b64, key.x), (key.y_b64, key.y)):
        assert "=" not in text
        assert base64.urlsafe_b64decode(text + "=") == value.to_bytes(32, "big")
    assert key.point_bytes() == b"\x04" + key.x.to_bytes(32, "big") + key.y.to_bytes(32, "big")


def test_private_jwk_members() -> None:
    """AC-13."""
    jwk = derive_key("issuer-a").private_jwk()
    assert list(jwk) == ["kty", "crv", "x", "y", "d"]
    assert jwk["kty"] == "EC"
    assert jwk["crv"] == "P-256"
    assert private_key_path("issuer-a") == "keys/TEST-ONLY-issuer-a.private.jwk.json"


def test_zero_scalar_is_retried_with_a_counter_suffix() -> None:
    """EC-6: forced by a digest that yields n for the first string."""
    seen: list[bytes] = []

    def digest(data: bytes) -> bytes:
        seen.append(data)
        if len(seen) == 1:
            return CURVE_ORDER.to_bytes(32, "big")
        return hashlib.sha256(data).digest()

    scalar = derive_scalar("issuer-a", digest)
    assert seen == [b"off-conformance test key: issuer-a", b"off-conformance test key: issuer-a/1"]
    expected = int.from_bytes(hashlib.sha256(seen[1]).digest()) % CURVE_ORDER
    assert scalar == expected


@pytest.mark.parametrize("name", ["Issuer-A", "issuer_a", "issuer a", "", "issuer.a", "ä"])
def test_invalid_key_names(name: str) -> None:
    """AC-14."""
    assert key_name_problem(name) is not None
    with pytest.raises(ValueError, match="lower-case letters, digits and hyphens"):
        derive_key(name)


@pytest.mark.parametrize("name", ["issuer-a", "a", "0", "key-2-b", "-"])
def test_valid_key_names(name: str) -> None:
    assert key_name_problem(name) is None


@pytest.mark.parametrize("message", sorted(VECTORS))
def test_rfc6979_signatures_equal_the_vectors(message: bytes) -> None:
    """AC-15: RFC 6979 A.2.5, P-256 with SHA-256."""
    _k, r, s = VECTORS[message]
    assert ecdsa.sign_rfc6979(_vector_key(), message) == (r, s)
    assert ecdsa.sign(_vector_key(), message, "rfc6979") == (r, s)


@pytest.mark.parametrize("message", sorted(VECTORS))
def test_explicit_nonce_routine_reproduces_the_vectors(message: bytes) -> None:
    """AC-16: cross-check of both signing paths."""
    k, r, s = VECTORS[message]
    assert ecdsa.sign_with_nonce(_vector_key(), k, message) == (r, s)
    assert ecdsa.verify(_vector_key(), message, (r, s))


def test_explicit_nonce_out_of_range() -> None:
    with pytest.raises(ValueError, match="out of range"):
        ecdsa.sign_with_nonce(_vector_key(), 0, b"x")
    with pytest.raises(ValueError, match="out of range"):
        ecdsa.sign_with_nonce(_vector_key(), CURVE_ORDER, b"x")


def test_verify_rejects_wrong_and_out_of_range_signatures() -> None:
    key = derive_key("issuer-a")
    r, s = ecdsa.sign_rfc6979(key, b"x")
    assert ecdsa.verify(key, b"x", (r, s))
    assert not ecdsa.verify(key, b"y", (r, s))
    assert not ecdsa.verify(key, b"x", (0, s))
    assert not ecdsa.verify(key, b"x", (r, CURVE_ORDER))


def test_label_nonce_is_reproducible_and_not_rfc6979() -> None:
    """AC-18."""
    key = derive_key("issuer-a")
    first = ecdsa.sign(key, b"payload", "label:x")
    assert ecdsa.sign(key, b"payload", "label:x") == first
    assert first != ecdsa.sign(key, b"payload", "rfc6979")
    assert first != ecdsa.sign(key, b"payload", "label:y")
    assert ecdsa.verify(key, b"payload", first)


@pytest.mark.parametrize(("nonce", "index"), [("short-r", 0), ("short-s", 1)])
def test_short_nonces_give_a_zero_first_byte(nonce: str, index: int) -> None:
    """AC-19."""
    key = derive_key("issuer-a")
    signature = ecdsa.sign(key, b"payload", nonce)
    assert signature[index].to_bytes(32, "big")[0] == 0
    assert ecdsa.verify(key, b"payload", signature)
    assert ecdsa.sign(key, b"payload", nonce) == signature


def test_candidates_that_fail_are_skipped() -> None:
    key = derive_key("issuer-a")
    calls: list[int] = []

    def flaky(key: TestKey, k: int, message: bytes) -> ecdsa.Signature:
        calls.append(k)
        if len(calls) == 1:
            raise ValueError("r or s is 0")
        return ecdsa.sign_with_nonce(key, k, message)

    signature = ecdsa.sign(key, b"m", "label:x", flaky)
    assert len(calls) == 2
    assert ecdsa.verify(key, b"m", signature)


def test_no_usable_nonce_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ecdsa, "MAX_CANDIDATES", 3)

    def failing(key: TestKey, k: int, message: bytes) -> ecdsa.Signature:
        raise ValueError("r or s is 0")

    with pytest.raises(ecdsa.NonceError):
        ecdsa.sign(derive_key("issuer-a"), b"m", "short-r", failing)
    with pytest.raises(ecdsa.NonceError):
        ecdsa.sign(derive_key("issuer-a"), b"m", "label:x", failing)


def test_zero_candidate_is_skipped(monkeypatch: pytest.MonkeyPatch) -> None:
    values = iter([0, 5])
    monkeypatch.setattr(ecdsa, "label_candidates", lambda name, label: values)
    key = derive_key("issuer-a")
    assert ecdsa.sign(key, b"m", "label:x") == ecdsa.sign_with_nonce(key, 5, b"m")
