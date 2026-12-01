"""Building one compact JWS of a report credential, with adversarial operations (OFF §8.1).

The valid form is ``BASE64URL(header) . BASE64URL(JCS(credential)) . BASE64URL(R || S)`` with the
protected header ``{"alg":"ES256","typ":"vc+jwt","cty":"vc","kid":<kid>}`` (RFC 7515, RFC 7518
§3.4). Operations of stage "before" change header or payload before signing; operations of
stage "after" change the signed result (``operations``). Every ES256 signature is verified with
``cryptography`` before it is used.
"""

import copy
import hashlib
import hmac
from collections.abc import Sequence
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from off_conformance import ecdsa
from off_conformance.ecdsa import Signature, Signer
from off_conformance.jsonio import Json, compact_json, format_json, jcs
from off_conformance.keys import CURVE_ORDER, TestKey, b64url
from off_conformance.operations import Operation, Stage, is_two_segments

_B64_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_SEGMENT_INDEX = {"header": 0, "payload": 1, "signature": 2}


class JwsError(ValueError):
    """An operation cannot produce its defect; ``at`` is the operation's manifest pointer."""

    def __init__(self, at: str, message: str) -> None:
        super().__init__(message)
        self.at = at
        self.message = message


class SignatureCheckError(ValueError):
    """A generated signature did not verify with ``cryptography`` (a generator error)."""


@dataclass(frozen=True)
class Jws:
    """A generated JWS: the compact serialization and the signed payload value.

    ``payload`` is ``None`` when the payload is literal bytes (``payload-bytes``).
    """

    compact: bytes
    payload: Json | None


def default_header(kid: str) -> dict[str, Json]:
    """The protected header of a valid report credential (OFF §8.1)."""
    return {"alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": kid}


def _signature_bytes(signature: Signature) -> bytes:
    r, s = signature
    return r.to_bytes(32, "big") + s.to_bytes(32, "big")


def _object(value: Json, operation: Operation, what: str) -> dict[str, Json]:
    if not isinstance(value, dict):
        raise JwsError(operation.at, f"{operation.name}: the {what} is not a JSON object")
    return value


def _b64_operation(operation: Operation, segment: str) -> str:
    name = operation.name
    if not segment:
        raise JwsError(operation.at, f"{name}: the segment is empty")
    if name == "b64-padding":
        padding = -len(segment) % 4
        if padding == 0:
            raise JwsError(
                operation.at,
                f"{name}: the segment length is a multiple of 4, padding would add nothing",
            )
        return segment + "=" * padding
    if name == "b64-standard-alphabet":
        if "-" not in segment and "_" not in segment:
            raise JwsError(operation.at, f"{name}: the segment contains neither - nor _")
        return segment.translate(str.maketrans("-_", "+/"))
    if name == "b64-noncanonical-bits":
        if len(segment) % 4 == 0:
            raise JwsError(
                operation.at, f"{name}: the segment length is a multiple of 4, no unused bits"
            )
        last = _B64_ALPHABET.index(segment[-1]) | 1
        return segment[:-1] + _B64_ALPHABET[last]
    # b64-whitespace
    middle = len(segment) // 2
    return segment[:middle] + " " + segment[middle:]


def _before(
    operations: Sequence[Operation], header: dict[str, Json], payload: Json, key: TestKey
) -> tuple[bytes, bytes, Json | None]:
    header_bytes: bytes | None = None
    payload_bytes: bytes | None = None
    for operation in operations:
        name = operation.name
        if name == "header-set":
            header[operation.text("member")] = operation.params["value"]
        elif name in ("header-remove", "payload-remove"):
            target = header if name == "header-remove" else _object(payload, operation, "payload")
            member = operation.text("member")
            if member not in target:
                raise JwsError(operation.at, f"{name}: there is no member {member!r} to remove")
            del target[member]
        elif name == "header-bytes":
            header_bytes = operation.text("value").encode("utf-8")
        elif name == "payload-wrap-vc":
            payload = {"vc": payload}
        elif name == "payload-set":
            _object(payload, operation, "payload")[operation.text("member")] = operation.params[
                "value"
            ]
        elif name == "payload-bytes":
            payload_bytes = operation.text("value").encode("utf-8")
        else:  # embed-jwk
            header["jwk"] = key.public_jwk()
    if header_bytes is None:
        header_bytes = compact_json(header)
    if payload_bytes is not None:
        return header_bytes, payload_bytes, None
    return header_bytes, jcs(payload), payload


def _after(
    operations: Sequence[Operation],
    segments: list[str],
    header: dict[str, Json],
    payload: Json | None,
    signature: Signature,
    key: TestKey,
) -> list[str]:
    raw_signature = _signature_bytes(signature)
    for operation in operations:
        name = operation.name
        if name in ("alg-none", "hmac"):
            changed = {**header, "alg": "none" if name == "alg-none" else "HS256"}
            segments[0] = b64url(compact_json(changed))
            if name == "alg-none":
                raw_signature = b""
            else:
                signing_input = f"{segments[0]}.{segments[1]}".encode("ascii")
                raw_signature = hmac.new(key.point_bytes(), signing_input, hashlib.sha256).digest()
            segments[2] = b64url(raw_signature)
        elif name == "der-signature":
            raw_signature = encode_dss_signature(*signature)
            segments[2] = b64url(raw_signature)
        elif name == "high-s":
            r, s = signature
            raw_signature = _signature_bytes((r, max(s, CURVE_ORDER - s)))
            segments[2] = b64url(raw_signature)
        elif name in ("reformat-payload", "tamper-payload"):
            if payload is None:  # pragma: no cover - excluded by combination_problems
                raise JwsError(operation.at, f"{name}: the payload is literal bytes")
            if name == "reformat-payload":
                segments[1] = b64url(format_json(payload))
            else:
                tampered = copy.deepcopy(_object(payload, operation, "payload"))
                member = operation.text("member")
                if member in tampered and tampered[member] == operation.params["value"]:
                    raise JwsError(operation.at, f"{name}: {member!r} already has this value")
                tampered[member] = operation.params["value"]
                segments[1] = b64url(jcs(tampered))
        elif name in ("truncate-signature", "extend-signature"):
            raw_signature = (
                raw_signature[:-1] if name == "truncate-signature" else raw_signature + b"\x00"
            )
            segments[2] = b64url(raw_signature)
        elif name == "segments":
            segments = segments[:2] if is_two_segments(operation) else [*segments, segments[2]]
        else:  # b64-*
            index = _SEGMENT_INDEX[operation.text("segment")]
            segments[index] = _b64_operation(operation, segments[index])
    return segments


def build_jws(
    credential: Json,
    key: TestKey,
    kid: str,
    nonce: str = "rfc6979",
    operations: Sequence[Operation] = (),
    signer: Signer = ecdsa.sign_with_nonce,
) -> Jws:
    """Build the JWS of ``credential`` signed by ``key``, with ``operations`` applied in order.

    Raises ``JwsError`` if an operation cannot produce its defect, ``ValueError`` if a value has
    no JSON or JCS form, and ``SignatureCheckError`` if a signature does not verify.
    """
    header = default_header(kid)
    payload = copy.deepcopy(credential)
    before = [operation for operation in operations if operation.stage is Stage.BEFORE]
    after = [operation for operation in operations if operation.stage is Stage.AFTER]
    header_bytes, payload_bytes, signed_payload = _before(before, header, payload, key)
    signing_input = f"{b64url(header_bytes)}.{b64url(payload_bytes)}".encode("ascii")
    signature = ecdsa.sign(key, signing_input, nonce, signer)
    if not ecdsa.verify(key, signing_input, signature):
        raise SignatureCheckError(
            f"the ES256 signature (nonce {nonce}) does not verify with cryptography"
        )
    segments = [b64url(header_bytes), b64url(payload_bytes), b64url(_signature_bytes(signature))]
    segments = _after(after, segments, header, signed_payload, signature, key)
    return Jws(".".join(segments).encode("ascii"), signed_payload)
