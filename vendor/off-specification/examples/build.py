# /// script
# requires-python = ">=3.11"
# dependencies = ["cryptography>=43", "rfc8785>=0.1.4"]
# ///
"""Build the exact bytes of the OFF 0.3 worked examples.

For every example directory with a ``src/manifest.json``, this script

1. reads the human-edited sources in ``src/``,
2. replaces ``@digest:<output path>`` with the SHA-256 of that output's bytes and
   ``@key:<name>.x`` / ``@key:<name>.y`` with the coordinates of a test key,
3. writes every JSON artifact as formatted JSON (UTF-8, two-space indentation, LF line ends,
   one final newline) and signs report credentials as ES256 compact JWS with deterministic
   (RFC 6979) signatures over the JCS (RFC 8785) form of the credential; the credential itself
   is also written as formatted JSON (``credentialOutput``), so readers can see the payload,
4. writes ``artifacts.json`` with ``id``, ``digest`` and ``path`` of every artifact.

Digests cover the exact bytes of the files, whatever their formatting; verifiers must use the
bytes as received (Section 8.1).

The output is byte-reproducible. Signed reports (``"commit": false`` in the manifest) are not
committed, because secret scanners treat any JWS as a token; this script regenerates them with
exactly the bytes their pinned digests expect. ``--check`` rebuilds in memory and fails if a
committed file differs. The keys in ``src/keys/`` are TEST ONLY and must never be used for
anything else.

Usage:  uv run spec/0.3/examples/build.py [--check]
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
from pathlib import Path

import rfc8785
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

ROOT = Path(__file__).resolve().parent
PLACEHOLDER = re.compile(r"@(digest|key):([A-Za-z0-9_./-]+)")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_int(value: str) -> int:
    return int.from_bytes(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)), "big")


def load_key(path: Path) -> ec.EllipticCurvePrivateKey:
    jwk = json.loads(path.read_text(encoding="utf-8"))
    if jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise SystemExit(f"{path}: not a P-256 JWK")
    public = ec.EllipticCurvePublicNumbers(b64url_int(jwk["x"]), b64url_int(jwk["y"]), ec.SECP256R1())
    return ec.EllipticCurvePrivateNumbers(b64url_int(jwk["d"]), public).private_key()


def public_coordinates(key: ec.EllipticCurvePrivateKey) -> dict[str, str]:
    numbers = key.public_key().public_numbers()
    return {"x": b64url(numbers.x.to_bytes(32, "big")), "y": b64url(numbers.y.to_bytes(32, "big"))}


def sign_es256(key: ec.EllipticCurvePrivateKey, kid: str, credential: object) -> bytes:
    header = rfc8785.dumps({"alg": "ES256", "cty": "vc", "kid": kid, "typ": "vc+jwt"})
    payload = rfc8785.dumps(credential)
    signing_input = (b64url(header) + "." + b64url(payload)).encode("ascii")
    der = key.sign(signing_input, ec.ECDSA(hashes.SHA256(), deterministic_signing=True))
    r, s = decode_dss_signature(der)
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return signing_input + b"." + b64url(signature).encode("ascii")


def formatted(document: object) -> bytes:
    return (json.dumps(document, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def resolve(value: object, digests: dict[str, str], keys: dict[str, dict[str, str]]) -> object:
    if isinstance(value, dict):
        return {k: resolve(v, digests, keys) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v, digests, keys) for v in value]
    if isinstance(value, str):
        match = PLACEHOLDER.fullmatch(value)
        if match:
            kind, name = match.groups()
            if kind == "digest":
                if name not in digests:
                    raise KeyError(name)
                return digests[name]
            key_name, _, coordinate = name.rpartition(".")
            return keys[key_name][coordinate]
        if "@digest:" in value or "@key:" in value:
            raise SystemExit(f"placeholder must be the whole string: {value!r}")
    return value


def build(example: Path) -> tuple[dict[Path, bytes], dict[Path, bytes]]:
    src = example / "src"
    manifest = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    keys = {name: load_key(src / path) for name, path in manifest.get("keys", {}).items()}
    coordinates = {name: public_coordinates(key) for name, key in keys.items()}

    pending = list(manifest["artifacts"])
    digests: dict[str, str] = {}
    files: dict[Path, bytes] = {}
    generated: dict[Path, bytes] = {}
    index = []
    while pending:
        progressed = False
        for entry in list(pending):
            source = json.loads((src / entry["source"]).read_text(encoding="utf-8"))
            try:
                document = resolve(source, digests, coordinates)
            except KeyError:
                continue  # depends on an artifact not built yet
            if "sign" in entry:
                data = sign_es256(keys[entry["sign"]["key"]], entry["sign"]["kid"], document)
                if "credentialOutput" in entry:
                    files[example / entry["credentialOutput"]] = formatted(document)
            else:
                data = formatted(document)
            if entry.get("commit", True):
                files[example / entry["output"]] = data
            else:
                generated[example / entry["output"]] = data
            digests[entry["output"]] = hashlib.sha256(data).hexdigest()
            if entry.get("index", True):
                index.append({"id": entry["id"], "digest": {"algorithm": "sha-256", "value": digests[entry["output"]]},
                              "path": entry["output"]})
            pending.remove(entry)
            progressed = True
        if not progressed:
            raise SystemExit(f"{example.name}: unresolvable placeholders in {[e['source'] for e in pending]}")
    index.sort(key=lambda e: (e["id"], e["digest"]["value"]))
    files[example / "artifacts.json"] = formatted({"artifacts": index})
    return files, generated


def main() -> int:
    check = "--check" in sys.argv[1:]
    examples = sorted(p.parent.parent for p in ROOT.glob("*/src/manifest.json"))
    differences = []
    for example in examples:
        committed, generated = build(example)
        for path, data in committed.items():
            if check:
                if not path.exists() or path.read_bytes() != data:
                    differences.append(path.relative_to(ROOT))
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
        if not check:
            for path, data in generated.items():  # not committed (see .gitignore)
                path.write_bytes(data)
        print(f"{example.name}: {'checked' if check else 'built'}")
    if differences:
        print("differs from the committed bytes:", *differences, sep="\n  ")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
