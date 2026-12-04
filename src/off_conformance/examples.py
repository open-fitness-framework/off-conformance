"""The vendored worked examples of the OFF specification (PROJ-11, docs/generator.md).

``vendor/off-specification/examples/`` is an unchanged copy of ``spec/0.3/examples/`` of the
specification repository. A case uses its files with the manifest source ``examples:<path>``. The
examples' signed reports are not vendored (the specification does not commit them either); this
module rebuilds one exactly as the example's own build does: the protected header and the payload
in their JCS form (RFC 8785), an ES256 signature with the RFC 6979 nonce and the example's
published TEST-ONLY key. The result must have the digest that the example's ``artifacts.json``
pins; anything else is an error, never a new digest.
"""

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from off_conformance import ecdsa
from off_conformance.jsonio import Json, JsonSourceError, jcs, parse_json
from off_conformance.keys import CURVE_ORDER, TestKey, b64url
from off_conformance.paths import PathIssue, locate

VENDOR_DIR = ("vendor", "off-specification")
"""The vendored folder, relative to the suite directory."""
EXAMPLES_DIR = (*VENDOR_DIR, "examples")
"""The vendored copy of ``spec/0.3/examples/``, relative to the suite directory."""
EXAMPLE_PREFIX = "examples:"
"""The manifest source prefix of a vendored example file."""

_PUBLISHED_KEY = re.compile(r"[^/]+/src/keys/TEST-ONLY-[^/]+\.private\.jwk\.json")


class ExampleError(ValueError):
    """An example's signed report cannot be rebuilt as published."""


@dataclass(frozen=True)
class SignedReport:
    """How an example builds one signed report, from its ``src/manifest.json``."""

    example: str
    output: str
    credential: str
    key_file: str
    kid: str

    @property
    def name(self) -> str:
        """``<example>/<output>``, the path the case manifest names."""
        return f"{self.example}/{self.output}"


def examples_root(suite: Path) -> Path:
    """The vendored examples folder of ``suite``."""
    return suite.joinpath(*EXAMPLES_DIR)


def is_published_key(path: str) -> bool:
    """Whether ``path`` (relative to the examples folder) is a published TEST-ONLY key file."""
    return _PUBLISHED_KEY.fullmatch(path) is not None


def _read(root: Path, path: str) -> bytes:
    located = locate(root, path) if root.is_dir() else None
    if not isinstance(located, Path):
        detail = located.message if isinstance(located, PathIssue) else "no vendored examples"
        raise ExampleError(f"{path}: {detail}")
    try:
        return located.read_bytes()
    except OSError as error:  # pragma: no cover - located files are readable regular files
        raise ExampleError(f"{path}: cannot read: {error.strerror}") from None


def _json(root: Path, path: str) -> Json:
    try:
        return parse_json(_read(root, path))
    except JsonSourceError as error:
        raise ExampleError(f"{path}: {error.message}") from None


def _text(value: Json, what: str) -> str:
    if not isinstance(value, str) or not value:
        raise ExampleError(f"{what} is not a nonempty string")
    return value


def find_signed_report(root: Path, path: str) -> SignedReport | None:
    """The signed report ``path`` (``<example>/<output>``) of an example's manifest, or ``None``.

    Raises ``ExampleError`` if the example's manifest exists but is malformed.
    """
    example, _, output = path.partition("/")
    manifest_path = f"{example}/src/manifest.json"
    if not output or not (root / example / "src" / "manifest.json").is_file():
        return None
    manifest = _json(root, manifest_path)
    if not isinstance(manifest, dict):
        raise ExampleError(f"{manifest_path} is not a JSON object")
    keys = manifest.get("keys", {})
    artifacts = manifest.get("artifacts", [])
    if not isinstance(keys, dict) or not isinstance(artifacts, list):
        raise ExampleError(f"{manifest_path}: keys or artifacts have the wrong type")
    for entry in artifacts:
        if not isinstance(entry, dict) or entry.get("output") != output or "sign" not in entry:
            continue
        sign = entry["sign"]
        if not isinstance(sign, dict):
            raise ExampleError(f"{manifest_path}: sign of {output} is not an object")
        key_name = _text(sign.get("key"), f"{manifest_path}: the key of {output}")
        key_file = _text(keys.get(key_name), f"{manifest_path}: the file of key {key_name}")
        return SignedReport(
            example,
            output,
            f"{example}/{_text(entry.get('credentialOutput'), f'credentialOutput of {output}')}",
            f"{example}/src/{key_file}",
            _text(sign.get("kid"), f"{manifest_path}: the kid of {output}"),
        )
    return None


def _coordinate(jwk: dict[str, Json], name: str, path: str) -> int:
    value = jwk.get(name)
    if not isinstance(value, str):
        raise ExampleError(f"{path}: member {name} is missing")
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (binascii.Error, ValueError):
        raise ExampleError(f"{path}: member {name} is not base64url") from None
    if len(raw) != 32:
        raise ExampleError(f"{path}: member {name} is not 32 bytes")
    return int.from_bytes(raw, "big")


def load_published_key(root: Path, path: str) -> TestKey:
    """The published P-256 key in the JWK file ``path``; its ``x`` and ``y`` must match ``d``."""
    jwk = _json(root, path)
    if not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ExampleError(f"{path}: not a P-256 JWK")
    d = _coordinate(jwk, "d", path)
    if not 0 < d < CURVE_ORDER:
        raise ExampleError(f"{path}: d is out of range")
    key = TestKey(Path(path).name, d, _coordinate(jwk, "x", path), _coordinate(jwk, "y", path))
    numbers = key.private_key().public_key().public_numbers()
    if (numbers.x, numbers.y) != (key.x, key.y):
        raise ExampleError(f"{path}: x and y are not the public key of d")
    return key


def pinned_digest(root: Path, report: SignedReport) -> str:
    """The SHA-256 the example's ``artifacts.json`` pins for the report."""
    index_path = f"{report.example}/artifacts.json"
    index = _json(root, index_path)
    entries = index.get("artifacts") if isinstance(index, dict) else None
    for entry in entries if isinstance(entries, list) else []:
        if isinstance(entry, dict) and entry.get("path") == report.output:
            digest = entry.get("digest")
            if isinstance(digest, dict) and isinstance(digest.get("value"), str):
                return str(digest["value"])
    raise ExampleError(f"{index_path} pins no digest for {report.output}")


def sign_report(root: Path, report: SignedReport) -> bytes:
    """Rebuild the signed report and check it against its pinned digest (PROJ-11 AC-3, EC-2).

    Raises ``ExampleError`` if the inputs are malformed or the bytes differ from the pin.
    """
    key = load_published_key(root, report.key_file)
    credential = _json(root, report.credential)
    header = {"alg": "ES256", "cty": "vc", "kid": report.kid, "typ": "vc+jwt"}
    try:
        signing_input = f"{b64url(jcs(header))}.{b64url(jcs(credential))}".encode("ascii")
    except ValueError as error:
        raise ExampleError(f"{report.credential}: {error}") from None
    signature = ecdsa.sign_rfc6979(key, signing_input)
    if not ecdsa.verify(key, signing_input, signature):  # pragma: no cover - cryptography signs
        raise ExampleError(f"{report.name}: the signature does not verify")
    r, s = signature
    data = signing_input + b"." + b64url(r.to_bytes(32, "big") + s.to_bytes(32, "big")).encode()
    pinned = pinned_digest(root, report)
    actual = hashlib.sha256(data).hexdigest()
    if actual != pinned:
        raise ExampleError(
            f"example {report.example}: the rebuilt report {report.output} has SHA-256 {actual}, "
            f"but the example pins {pinned}"
        )
    return data
