"""Name-derived P-256 test keys (docs/stack.md, "Test keys").

A test key is identified by its name (lower-case letters, digits and hyphens). Its private scalar
is ``int(SHA-256("off-conformance test key: " + name)) mod n``; in the practically impossible case
that this is 0, the string gets the suffix ``/1``, ``/2``, ... until it is not. Private keys only
ever exist as generated, git-ignored files named ``keys/TEST-ONLY-<name>.private.jwk.json``.
"""

import base64
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric import ec

CURVE_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
"""The order n of the P-256 base point (SEC 2, secp256r1)."""

KEY_PREFIX = "off-conformance test key: "
KEY_NAME = re.compile(r"[a-z0-9-]+")
"""A key name: one or more lower-case letters, digits and hyphens."""


def b64url(data: bytes) -> str:
    """Base64url without padding (RFC 7515 §2)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _sha256(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def key_name_problem(name: str) -> str | None:
    """Why ``name`` is not a valid key name, or ``None``."""
    if KEY_NAME.fullmatch(name):
        return None
    return f"key name {name!r} must consist of lower-case letters, digits and hyphens"


def derive_scalar(name: str, digest: Callable[[bytes], bytes] = _sha256) -> int:
    """The private scalar of the key ``name`` (``digest`` is replaceable for tests only)."""
    text = KEY_PREFIX + name
    counter = 0
    while True:
        scalar = int.from_bytes(digest(text.encode("utf-8")), "big") % CURVE_ORDER
        if scalar:
            return scalar
        counter += 1
        text = f"{KEY_PREFIX}{name}/{counter}"


@dataclass(frozen=True)
class TestKey:
    """A name-derived P-256 key."""

    __test__ = False  # not a pytest test class

    name: str
    d: int
    x: int
    y: int

    def private_key(self) -> ec.EllipticCurvePrivateKey:
        """The key as a ``cryptography`` private key."""
        return ec.derive_private_key(self.d, ec.SECP256R1())

    def public_key(self) -> ec.EllipticCurvePublicKey:
        """The public key as a ``cryptography`` public key."""
        return ec.EllipticCurvePublicNumbers(self.x, self.y, ec.SECP256R1()).public_key()

    @property
    def x_b64(self) -> str:
        """The base64url x coordinate (32 bytes)."""
        return b64url(self.x.to_bytes(32, "big"))

    @property
    def y_b64(self) -> str:
        """The base64url y coordinate (32 bytes)."""
        return b64url(self.y.to_bytes(32, "big"))

    def point_bytes(self) -> bytes:
        """The uncompressed point encoding ``0x04 || X || Y`` (SEC 1 §2.3.3)."""
        return b"\x04" + self.x.to_bytes(32, "big") + self.y.to_bytes(32, "big")

    def public_jwk(self) -> dict[str, object]:
        """The public key as a JWK (RFC 7518 §6.2.1)."""
        return {"kty": "EC", "crv": "P-256", "x": self.x_b64, "y": self.y_b64}

    def private_jwk(self) -> dict[str, object]:
        """The private key as a JWK (RFC 7518 §6.2.2)."""
        return {**self.public_jwk(), "d": b64url(self.d.to_bytes(32, "big"))}


def derive_key(name: str) -> TestKey:
    """The test key ``name``. Raises ``ValueError`` for an invalid name."""
    problem = key_name_problem(name)
    if problem is not None:
        raise ValueError(problem)
    d = derive_scalar(name)
    numbers = ec.derive_private_key(d, ec.SECP256R1()).public_key().public_numbers()
    return TestKey(name, d, numbers.x, numbers.y)


def private_key_path(name: str) -> str:
    """The output path of the private key file of ``name``."""
    return f"keys/TEST-ONLY-{name}.private.jwk.json"
