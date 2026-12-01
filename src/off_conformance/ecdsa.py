"""ECDSA P-256 / SHA-256 signing for the generator (FIPS 186-5, RFC 6979, docs/stack.md).

Two signing paths: ``sign_rfc6979`` uses ``cryptography``'s deterministic ECDSA (RFC 6979);
``sign_with_nonce`` is the generator's explicit-nonce routine, used only for the non-RFC 6979
nonce modes ``label:<text>``, ``short-r`` and ``short-s``. Every signature, from either path, is
verified with ``cryptography`` (``verify``) before it is used.
"""

import hashlib
import hmac
from collections.abc import Callable, Iterator

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import (
    decode_dss_signature,
    encode_dss_signature,
)

from off_conformance.keys import CURVE_ORDER, TestKey

NONCE_PREFIX = "off-conformance nonce: "
SHORT_LIMIT = 1 << 248
"""``r`` or ``s`` below this value has a zero first byte in its 32-byte encoding."""
MAX_CANDIDATES = 1 << 16
"""Upper bound of nonce candidates tried for ``short-r`` / ``short-s``."""

Signature = tuple[int, int]
Signer = Callable[[TestKey, int, bytes], Signature]


class NonceError(ValueError):
    """No usable nonce was found (practically impossible)."""


def sign_rfc6979(key: TestKey, message: bytes) -> Signature:
    """ECDSA over SHA-256 of ``message`` with the RFC 6979 nonce (``cryptography``)."""
    der = key.private_key().sign(message, ec.ECDSA(hashes.SHA256(), deterministic_signing=True))
    return decode_dss_signature(der)


def sign_with_nonce(key: TestKey, k: int, message: bytes) -> Signature:
    """ECDSA over SHA-256 of ``message`` with the explicit nonce ``k`` (FIPS 186-5 §6.4.1).

    ``r`` is the x coordinate of ``k·G`` (computed by ``cryptography``) mod n, and
    ``s = k⁻¹ (z + r·d) mod n``. Raises ``ValueError`` if ``k`` is out of range or ``r`` or ``s``
    is 0.
    """
    if not 0 < k < CURVE_ORDER:
        raise ValueError("nonce out of range")
    point = ec.derive_private_key(k, ec.SECP256R1()).public_key().public_numbers()
    r = point.x % CURVE_ORDER
    z = int.from_bytes(hashlib.sha256(message).digest(), "big")
    s = pow(k, -1, CURVE_ORDER) * (z + r * key.d) % CURVE_ORDER
    if r == 0 or s == 0:
        raise ValueError("r or s is 0")
    return r, s


def verify(key: TestKey, message: bytes, signature: Signature) -> bool:
    """Whether ``signature`` is a valid ES256 signature of ``message`` (``cryptography``)."""
    r, s = signature
    if not (0 < r < CURVE_ORDER and 0 < s < CURVE_ORDER):
        return False
    try:
        key.public_key().verify(encode_dss_signature(r, s), message, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def _derive(name: str, text: str) -> int:
    mac = hmac.new((NONCE_PREFIX + name).encode("utf-8"), text.encode("utf-8"), hashlib.sha256)
    return int.from_bytes(mac.digest(), "big") % CURVE_ORDER


def label_candidates(name: str, label: str) -> Iterator[int]:
    """Nonces for ``label:<label>``: HMAC-SHA-256 keyed with the key name, over the label.

    The first candidate is the nonce; the following ones (label + ``/1``, ``/2``, ...) are only
    used if a candidate is 0 or gives ``r`` or ``s`` of 0.
    """
    yield _derive(name, label)
    for counter in range(1, MAX_CANDIDATES):
        yield _derive(name, f"{label}/{counter}")


def short_candidates(name: str, which: str) -> Iterator[int]:
    """Nonce candidates for ``short-r`` / ``short-s`` (``which`` is ``"r"`` or ``"s"``)."""
    for counter in range(MAX_CANDIDATES):
        yield _derive(name, f"short-{which}:{counter}")


def sign(key: TestKey, message: bytes, nonce: str, signer: Signer = sign_with_nonce) -> Signature:
    """Sign ``message`` with the nonce mode ``nonce`` (``rfc6979``, ``label:<text>``,
    ``short-r``, ``short-s``). The result is not verified here.

    Raises ``NonceError`` if no candidate works.
    """
    if nonce == "rfc6979":
        return sign_rfc6979(key, message)
    if nonce.startswith("label:"):
        candidates = label_candidates(key.name, nonce[len("label:") :])
        index = None
    else:
        index = 0 if nonce == "short-r" else 1
        candidates = short_candidates(key.name, nonce[-1])
    for k in candidates:
        if k == 0:
            continue
        try:
            signature = signer(key, k, message)
        except ValueError:
            continue
        if index is None or signature[index] < SHORT_LIMIT:
            return signature
    raise NonceError(f"no usable nonce for {nonce}")
