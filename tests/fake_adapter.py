"""A configurable fake adapter for the runner tests (docs/adapter-protocol.md).

Usage: ``python fake_adapter.py [--config <file>] <command> [--case <dir>] --out <file>``.

Without configuration it answers every case correctly, derived from the case's ``expected``
(this is test tooling; real expectations come from the specification). The configuration (JSON)
changes the behaviour:

- ``info``: members merged into the default ``info``; ``infoRemove``: members removed;
  ``infoBehaviour``: a behaviour (below) for the ``info`` call.
- ``default``: the behaviour of every case; ``cases``: ``{<id>: behaviour}``.
- ``log``: a file that gets one line ``<command> <case id>`` per call.

A behaviour is an object:

- ``exit``: exit with this code after writing the result;
- ``sleep``: sleep this many seconds before answering; with ``child`` a grandchild process that
  sleeps as long is started first and its pid written to the file ``child``;
- ``output``: ``"none"`` (write nothing), ``"symlink"`` (``--out`` becomes a symbolic link to a
  file with the correct result), ``"large"`` (16 MiB + 1 bytes), ``"pretty"`` (the correct
  result, indented: valid JSON but not JCS);
- ``raw``: write this text instead of the result;
- ``result``: write this JSON value (as JCS) instead of the correct result;
- ``set``: members set on the correct result; ``remove``: members removed from it;
- ``stdout`` / ``stderr``: text written to the stream (``stderrBytes``: that many ``x``);
- ``touch``: a file name written into the case directory (``seen``: file that records whether
  it was already there);
- ``record``: a file that receives the arguments as a JSON array.
"""

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import rfc8785
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from off_conformance.compare import timestamp

FIXED_DECIDED_AT = "2026-01-01T00:00:00Z"
"""``decidedAt`` when the request has no valid ``evaluatedAt`` (the 11-1 check is skipped)."""

INFO: dict[str, Any] = {
    "protocolVersion": 1,
    "name": "fake-adapter",
    "version": "1.0.0",
    "specVersion": "0.3-draft",
    "classes": ["core-evaluator", "core-verifier", "core-validator", "core-issuer"],
    "supportedDefinitions": [],
    "genericSupport": "case-declared",
    "extensions": [],
}


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _index_file(case_dir: Path, case: dict[str, Any], ref: dict[str, Any]) -> bytes:
    index = json.loads((case_dir / case["inputs"].get("artifacts", "artifacts.json")).read_bytes())
    for entry in index["artifacts"]:
        if entry["id"] == ref["id"] and entry["digest"] == ref["digest"]:
            data: bytes = (case_dir / entry["path"]).read_bytes()
            return data
    raise SystemExit(f"fake adapter: no index entry for {ref['id']}")


def _must(code_set: dict[str, Any] | None) -> list[str]:
    return list((code_set or {}).get("mustInclude", []))


def _decided_at(case_dir: Path, case: dict[str, Any]) -> str:
    """The request's ``evaluatedAt`` when it is a valid timestamp (the earliest ``decidedAt``
    §11 allows, EC-1 of PROJ-15), else a fixed time."""
    try:
        request = json.loads(_index_file(case_dir, case, case["inputs"]["request"]))
    except (SystemExit, OSError, ValueError):
        return FIXED_DECIDED_AT
    value = request.get("evaluatedAt") if isinstance(request, dict) else None
    if isinstance(value, str) and timestamp(value) is not None:
        return value
    return FIXED_DECIDED_AT


def evaluate(case: dict[str, Any], case_dir: Path | None = None) -> dict[str, Any]:
    expected = case["expected"]
    results = []
    for wanted in expected.get("requirementResults", []):
        results.append(
            {
                "id": wanted["id"],
                "outcome": wanted["outcome"],
                "reasons": _must(wanted.get("reasons")),
                "acceptedTrace": wanted["acceptedTrace"],
                "excludedTrace": [
                    {
                        **{name: entry[name] for name in ("report", "assertion") if name in entry},
                        "reasons": _must(entry.get("reasons")),
                    }
                    for entry in wanted.get("excludedTrace", [])
                ],
            }
        )
    return {
        "specVersion": "0.3-draft",
        "type": "FitnessDecision",
        "id": f"https://fake.example/decisions/{case['id']}",
        "request": case["inputs"]["request"],
        "evaluator": {"id": "https://fake.example/evaluator", "version": "1.0.0"},
        "decidedAt": FIXED_DECIDED_AT if case_dir is None else _decided_at(case_dir, case),
        "evaluationStatus": expected["evaluationStatus"],
        "result": expected["result"],
        "requirementResults": results,
        "errors": [{"code": code, "message": "fake"} for code in _must(expected.get("errors"))],
        "limitations": [],
    }


def verify(case: dict[str, Any]) -> dict[str, Any]:
    expected = case["expected"]
    if expected["accepted"]:
        return {"accepted": True}
    return {"accepted": False, "reasons": _must(expected["reasons"])}


def validate(case: dict[str, Any]) -> dict[str, Any]:
    expected = case["expected"]
    if expected["valid"]:
        return {"valid": True}
    return {"valid": False, "errors": list(expected["errors"]["mustInclude"])}


def sign(case_dir: Path, case: dict[str, Any]) -> bytes:
    expected = case["expected"]
    credential = json.loads(_index_file(case_dir, case, expected["payload"]))
    jwk = json.loads(_index_file(case_dir, case, case["inputs"]["privateKey"]))
    scalar = int.from_bytes(base64.urlsafe_b64decode(jwk["d"] + "=" * (-len(jwk["d"]) % 4)))
    key = ec.derive_private_key(scalar, ec.SECP256R1())
    header = json.dumps(expected["protectedHeader"], separators=(",", ":")).encode()
    signing_input = f"{_b64(header)}.{_b64(rfc8785.dumps(credential))}".encode()
    r, s = decode_dss_signature(key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    return signing_input + b"." + _b64(r.to_bytes(32, "big") + s.to_bytes(32, "big")).encode()


def _options(argv: list[str]) -> tuple[dict[str, Any], str, dict[str, str]]:
    config: dict[str, Any] = {}
    if argv[:1] == ["--config"]:
        config = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        argv = argv[2:]
    command, rest = argv[0], argv[1:]
    options = dict(zip(rest[::2], rest[1::2], strict=True))
    return config, command, options


def _correct(command: str, case_dir: Path | None) -> tuple[object, bytes | None]:
    if case_dir is None:
        return dict(INFO), None
    case = json.loads((case_dir / "case.json").read_bytes())
    if command == "sign":
        return None, sign(case_dir, case)
    if command == "evaluate":
        return evaluate(case, case_dir), None
    answer = {"verify": verify, "validate": validate}[command]
    return answer(case), None


def _write(out: Path, behaviour: dict[str, Any], value: object, data: bytes | None) -> None:
    if isinstance(value, dict):
        for name, member in behaviour.get("set", {}).items():
            value[name] = member
        for name in behaviour.get("remove", []):
            value.pop(name, None)
    if "result" in behaviour:
        value, data = behaviour["result"], None
    if "raw" in behaviour:
        data = behaviour["raw"].encode("utf-8")
    elif data is None:
        if behaviour.get("output") == "pretty":
            data = json.dumps(value, indent=2).encode("utf-8")
        else:
            data = rfc8785.dumps(value)  # type: ignore[arg-type]
    mode = behaviour.get("output")
    if mode == "none":
        return
    if mode == "large":
        data = b" " * (16 * 1024 * 1024) + b"{}"
    if mode == "symlink":
        target = out.parent.parent / "elsewhere.json"
        target.write_bytes(data)
        out.symlink_to(target)
        return
    out.write_bytes(data)


def main(argv: list[str]) -> int:
    config, command, options = _options(argv)
    case_dir = Path(options["--case"]) if "--case" in options else None
    case_id = case_dir.name if case_dir else "-"
    if "log" in config:
        with open(config["log"], "a", encoding="utf-8") as log:
            log.write(f"{command} {case_id}\n")
    if command == "info":
        behaviour = dict(config.get("infoBehaviour", {}))
    else:
        behaviour = {**config.get("default", {}), **config.get("cases", {}).get(case_id, {})}
    if "record" in behaviour:
        Path(behaviour["record"]).write_text(json.dumps(argv), encoding="utf-8")
    if "touch" in behaviour and case_dir is not None:
        target = case_dir / behaviour["touch"]
        if "seen" in behaviour:
            Path(behaviour["seen"]).write_text(str(target.exists()), encoding="utf-8")
        target.write_text("written by the adapter", encoding="utf-8")
    # Bytes, not text: on Windows, text streams would turn "\n" into "\r\n".
    if "stdout" in behaviour:
        sys.stdout.buffer.write(behaviour["stdout"].encode())
        sys.stdout.buffer.flush()
    if "stderr" in behaviour:
        sys.stderr.buffer.write(behaviour["stderr"].encode())
    if "stderrBytes" in behaviour:
        sys.stderr.buffer.write(b"x" * behaviour["stderrBytes"])
    sys.stderr.buffer.flush()
    if "sleep" in behaviour:
        if "child" in behaviour:
            child = subprocess.Popen(  # noqa: S603 - test tooling
                [sys.executable, "-c", f"import time; time.sleep({behaviour['sleep']})"]
            )
            Path(behaviour["child"]).write_text(str(child.pid), encoding="utf-8")
        time.sleep(behaviour["sleep"])
    value, data = _correct(command, case_dir)
    if command == "info":
        assert isinstance(value, dict)
        value.update(config.get("info", {}))
        for name in config.get("infoRemove", []):
            value.pop(name, None)
    _write(Path(options["--out"]), behaviour, value, data)
    return int(behaviour.get("exit", 0))


if __name__ == "__main__":
    os.umask(0o022)
    sys.exit(main(sys.argv[1:]))
