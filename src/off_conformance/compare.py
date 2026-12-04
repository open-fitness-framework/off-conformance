"""Comparing adapter results with a case's ``expected`` (docs/case-format.md, section 7).

Every comparison returns the failures as "<expectation>; got <actual>" texts, the codes reported
beyond ``mustInclude`` ("additional codes") and notes for information. Expected values come from
the case; nothing is compared that the specification does not fix.
"""

import base64
import binascii
import json
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from off_conformance._version import SPEC_VERSION
from off_conformance.case_rules import DEFAULT_INDEX
from off_conformance.jsonio import Json, JsonSourceError, jcs, parse_json
from off_conformance.protocol import plain
from off_conformance.selection import Case, describe_ref, ref_key

_B64URL = re.compile(r"[A-Za-z0-9_-]*")

Value = Any


@dataclass
class Comparison:
    """The outcome of comparing one result: failures, additional codes, notes."""

    failures: list[str] = field(default_factory=list)
    additional_codes: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def fail(self, expectation: str, actual: str) -> None:
        """Record a failure "<expectation>; got <actual>" (AC-30)."""
        self.failures.append(f"{expectation}; got {actual}")


def codes(values: Iterable[str]) -> str:
    """A code list in messages: ``[A, B]``, sorted and without duplicates."""
    return "[" + ", ".join(sorted(set(values))) + "]"


def code_set(
    result: Comparison,
    what: str,
    expected: Mapping[str, Sequence[str]] | None,
    actual: Sequence[str],
    context: str = "",
    suffix: str = "",
) -> None:
    """Compare ``actual`` codes with a code set (docs/case-format.md 7.1).

    Every ``mustInclude`` code must appear, no ``mustNotInclude`` code may appear; other codes
    are additional codes, prefixed with ``context``. Without a code set, every code is additional.
    """
    must = list((expected or {}).get("mustInclude", []))
    must_not = list((expected or {}).get("mustNotInclude", []))
    missing = [code for code in must if code not in actual]
    if missing:
        result.fail(f"{what} must include {', '.join(missing)}", codes(actual) + suffix)
    forbidden = sorted({code for code in actual if code in must_not})
    if forbidden:
        result.fail(f"{what} must not include {', '.join(forbidden)}", codes(actual) + suffix)
    for code in sorted(set(actual) - set(must) - set(must_not)):
        result.additional_codes.append(context + code)


def _text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


# ---------------------------------------------------------------- evaluator (§11)


def _trace(entry: Mapping[str, Any]) -> tuple[str, str, str]:
    return (entry["report"], entry["assertion"], entry["predicate"])


def _traces(entries: Iterable[tuple[str, str, str]]) -> str:
    shown = [f"{{{report}, {assertion}, {predicate}}}" for report, assertion, predicate in entries]
    return "[" + ", ".join(sorted(shown)) + "]"


def _exclusion(entry: Mapping[str, Any]) -> str:
    text = f"report {entry['report']}"
    if "assertion" in entry:
        text += f" (assertion {entry['assertion']})"
    return text


def _matches(expected: Mapping[str, Any], actual: Mapping[str, Any]) -> bool:
    if actual.get("report") != expected["report"]:
        return False
    return "assertion" not in expected or actual.get("assertion") == expected["assertion"]


def _excluded(
    result: Comparison, rid: str, expected: Sequence[Mapping[str, Any]], actual: Sequence[Any]
) -> None:
    used: set[int] = set()
    for entry in expected:
        where = f"requirement {rid}: excludedTrace"
        candidates = [index for index, item in enumerate(actual) if _matches(entry, item)]
        if not candidates:
            result.fail(f"{where} must contain {_exclusion(entry)}", "no such exclusion")
            continue
        trials = []
        for index in candidates:
            trial = Comparison()
            code_set(
                trial,
                f"{where} {_exclusion(entry)}: reasons",
                entry.get("reasons"),
                actual[index]["reasons"],
                context=f"{rid}: excluded {_exclusion(actual[index])}: ",
            )
            trials.append((index, trial))
        index, chosen = next(
            ((index, trial) for index, trial in trials if not trial.failures), trials[0]
        )
        used.add(index)
        result.failures.extend(chosen.failures)
        result.additional_codes.extend(chosen.additional_codes)
    for index, item in enumerate(actual):
        if index not in used:
            result.notes.append(
                f"requirement {rid}: additional exclusion of {_exclusion(item)} "
                f"with reasons {codes(item['reasons'])}"
            )


def _requirement(
    result: Comparison, expected: Mapping[str, Any], actual: Mapping[str, Any]
) -> None:
    rid = expected["id"]
    if actual["outcome"] != expected["outcome"]:
        result.fail(
            f"requirement {rid}: outcome must be {expected['outcome']}", str(actual["outcome"])
        )
    code_set(
        result,
        f"requirement {rid}: reasons",
        expected.get("reasons"),
        actual["reasons"],
        context=f"{rid}: ",
    )
    want = {_trace(entry) for entry in expected["acceptedTrace"]}
    have = {_trace(entry) for entry in actual["acceptedTrace"]}
    if want != have:
        result.fail(
            f"requirement {rid}: acceptedTrace must be exactly {_traces(want)}", _traces(have)
        )
    _excluded(result, rid, expected.get("excludedTrace", []), actual["excludedTrace"])


def compare_evaluator(case: Case, decision: Mapping[str, Any]) -> Comparison:
    """Compare a ``FitnessDecision`` with an evaluator case (AC-24 to AC-26, OFF §11).

    Fixed checks: ``type`` is ``FitnessDecision``, ``specVersion`` is the tracked version and
    ``request`` equals the case's ``inputs.request``. On every decision the two checks of §11
    run as well: ``decidedAt`` against the request's ``evaluatedAt`` (11-1) and extension codes
    against the request's ``requiredExtensions`` (11-6). Never compared: decision ``id``,
    ``evaluator``, ``limitations`` and error messages.
    """
    result = Comparison()
    expected = case.expected
    if decision["type"] != "FitnessDecision":
        result.fail("type must be FitnessDecision", _text(decision["type"]))
    if decision["specVersion"] != SPEC_VERSION:
        result.fail(f"specVersion must be {SPEC_VERSION}", _text(decision["specVersion"]))
    request = ref_key(case.inputs["request"])
    actual_request = ref_key(decision["request"])
    if actual_request != request:
        result.fail(f"request must be {describe_ref(request)}", describe_ref(actual_request))
    if decision["evaluationStatus"] != expected["evaluationStatus"]:
        result.fail(
            f"evaluationStatus must be {expected['evaluationStatus']}",
            str(decision["evaluationStatus"]),
        )
    if decision["result"] != expected["result"]:
        result.fail(f"result must be {_text(expected['result'])}", _text(decision["result"]))
    error_codes = [error["code"] for error in decision["errors"]]
    code_set(result, "errors", expected.get("errors"), error_codes, context="errors: ")
    actual_results: dict[str, Mapping[str, Any]] = {}
    for item in decision["requirementResults"]:
        if item["id"] in actual_results:
            result.notes.append(f"requirement {item['id']} has more than one result")
        actual_results.setdefault(item["id"], item)
    expected_ids = set()
    for wanted in expected.get("requirementResults", []):
        expected_ids.add(wanted["id"])
        actual = actual_results.get(wanted["id"])
        if actual is None:
            result.fail(f"requirement {wanted['id']} must have a result", "no result")
            continue
        _requirement(result, wanted, actual)
    for rid in sorted(set(actual_results) - expected_ids):
        result.notes.append(f"additional requirement result {rid}")
    request_value = _request(case)
    check_decided_at(result, request_value, decision)
    check_extension_codes(result, request_value, decision)
    return result


# ---------------------------------------------------------------- checks on every decision (§11)

EXTENSION_BASE = "https://www.open-fitness-framework.org/spec/0.3/extensions/"
"""The provisional extension identifiers of §2.2: this base followed by ``E1`` to ``E5``."""

EXTENSION_CODES: dict[str, tuple[str, ...]] = {
    "E2": ("MISSING_EVIDENCE", "EVIDENCE_UNAVAILABLE"),
    "E4": ("REVOKED", "SUSPENDED", "STATUS_UNAVAILABLE", "STALE_STATUS", "STATUS_REQUIRED"),
}
"""The codes of the E-prefixed rows of the §11 code table, by extension."""

_TIMESTAMP = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})Z")


def timestamp(value: object) -> datetime | None:
    """``value`` as a UTC instant if it is a valid §4.2 timestamp, else ``None``.

    §4.2: ``YYYY-MM-DDTHH:MM:SSZ``, a real calendar date, seconds 00 to 59, no fractions.
    """
    if not isinstance(value, str):
        return None
    match = _TIMESTAMP.fullmatch(value)
    if match is None:
        return None
    year, month, day, hour, minute, second = (int(part) for part in match.groups())
    try:
        return datetime(year, month, day, hour, minute, second, tzinfo=UTC)
    except ValueError:
        return None


def _request(case: Case) -> Mapping[str, Any] | None:
    """The case's request as a JSON object, or ``None`` if its indexed bytes are missing or
    not a strict JSON object (read from the generated case, never from the adapter's copy)."""
    try:
        value = parse_json(_index_file(case, case.inputs["request"]))
    except (OSError, LookupError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def check_decided_at(
    result: Comparison, request: Mapping[str, Any] | None, decision: Mapping[str, Any]
) -> None:
    """11-1: ``decidedAt`` is a valid timestamp that does not precede the request's
    ``evaluatedAt``. Skipped when the request has no valid ``evaluatedAt``."""
    evaluated_at = (request or {}).get("evaluatedAt")
    evaluated = timestamp(evaluated_at)
    if evaluated is None:
        return
    decided_at = decision.get("decidedAt")
    decided = timestamp(decided_at)
    if decided is None or decided < evaluated:
        result.fail(
            "decidedAt must be a valid timestamp not before the request's evaluatedAt "
            f"{evaluated_at} (§11, 11-1)",
            _text(decided_at),
        )


def _code_places(decision: Mapping[str, Any]) -> Iterator[tuple[str, object]]:
    for error in decision.get("errors") or []:
        if isinstance(error, Mapping):
            yield "errors", error.get("code")
    for item in decision.get("requirementResults") or []:
        if not isinstance(item, Mapping):
            continue
        where = f"requirement {item.get('id')}"
        for code in item.get("reasons") or []:
            yield f"{where}: reasons", code
        for entry in item.get("excludedTrace") or []:
            if isinstance(entry, Mapping):
                for code in entry.get("reasons") or []:
                    yield f"{where}: excludedTrace", code


def check_extension_codes(
    result: Comparison, request: Mapping[str, Any] | None, decision: Mapping[str, Any]
) -> None:
    """11-6: an E2 or E4 code appears only when the pinned request declares that extension in
    ``requiredExtensions``. ``X_`` codes are not extension codes."""
    declared = (request or {}).get("requiredExtensions")
    declared_set = set(declared) if isinstance(declared, list) else set()
    owner = {code: name for name, names in EXTENSION_CODES.items() for code in names}
    found: dict[str, list[str]] = {}
    for where, code in _code_places(decision):
        name = owner.get(code) if isinstance(code, str) else None
        if name is not None and EXTENSION_BASE + name not in declared_set:
            places = found.setdefault(str(code), [])
            if where not in places:
                places.append(where)
    for code in sorted(found):
        result.fail(
            f"extension code {code} may appear only when the request declares "
            f"{EXTENSION_BASE}{owner[code]} (§11, 11-6)",
            f"it in {'; '.join(found[code])}",
        )


# ---------------------------------------------------------------- verifier (§8)


def compare_verifier(case: Case, value: Mapping[str, Any]) -> Comparison:
    """Compare a ``verify`` result with a verifier case (AC-27)."""
    result = Comparison()
    accepted = value["accepted"]
    reasons = value.get("reasons", [])
    if case.expected["accepted"]:
        if not accepted:
            result.fail("the report must be accepted", f"accepted: false, reasons {codes(reasons)}")
        elif reasons:
            result.fail("an accepted report must have no reasons", codes(reasons))
        return result
    if accepted:
        result.fail("the report must be rejected", "accepted: true")
    code_set(
        result,
        "reasons",
        case.expected["reasons"],
        reasons,
        suffix=f" (accepted: {'true' if accepted else 'false'})",
    )
    return result


# ---------------------------------------------------------------- validator (§4)


def _entry(item: Mapping[str, Any]) -> str:
    if "pointer" in item:
        return f"{item['code']} at {_text(item['pointer'])}"
    return str(item["code"])


def _entry_matches(entry: Mapping[str, Any], error: Mapping[str, Any]) -> bool:
    if error["code"] != entry["code"]:
        return False
    return "pointer" not in entry or error.get("pointer") == entry["pointer"]


def compare_validator(case: Case, value: Mapping[str, Any]) -> Comparison:
    """Compare a ``validate`` result with a validator case (AC-28); ``detail`` is ignored."""
    result = Comparison()
    valid = value["valid"]
    errors = value.get("errors", [])
    shown = "[" + ", ".join(sorted({_entry(error) for error in errors})) + "]"
    if case.expected["valid"]:
        if not valid:
            result.fail("the object must be valid", f"valid: false, errors {shown}")
        elif errors:
            result.fail("a valid object must have no errors", shown)
        return result
    if valid:
        result.fail("the object must be invalid", "valid: true")
    expected = case.expected["errors"]
    must = expected.get("mustInclude", [])
    for entry in must:
        if not any(_entry_matches(entry, error) for error in errors):
            result.fail(f"errors must include {_entry(entry)}", shown)
    for entry in expected.get("mustNotInclude", []):
        if any(_entry_matches(entry, error) for error in errors):
            result.fail(f"errors must not include {_entry(entry)}", shown)
    for error in errors:
        if not any(_entry_matches(entry, error) for entry in must):
            result.additional_codes.append(_entry(error))
    result.additional_codes = sorted(set(result.additional_codes))
    return result


# ---------------------------------------------------------------- issuer (§8.1)


def b64url_decode(segment: str) -> bytes | None:
    """Decode strict unpadded base64url (RFC 7515 §2); ``None`` if ``segment`` is not."""
    if not _B64URL.fullmatch(segment) or len(segment) % 4 == 1:
        return None
    try:
        data = base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))
    except binascii.Error:  # pragma: no cover - excluded by the pattern and length above
        return None
    if base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii") != segment:
        return None
    return data


def _index_file(case: Case, ref: Mapping[str, Any]) -> bytes:
    index_path = case.inputs.get("artifacts", DEFAULT_INDEX)
    index = json.loads((case.path / index_path).read_bytes())
    key = ref_key(ref)
    for entry in index["artifacts"]:
        if ref_key(entry) == key:
            data: bytes = (case.path / entry["path"]).read_bytes()
            return data
    raise LookupError(f"{case.id}: no index entry for {describe_ref(key)}")


def _public_key(case: Case) -> ec.EllipticCurvePublicKey:
    jwk = json.loads(_index_file(case, case.inputs["privateKey"]))
    scalar = int.from_bytes(base64.urlsafe_b64decode(jwk["d"] + "=" * (-len(jwk["d"]) % 4)))
    return ec.derive_private_key(scalar, ec.SECP256R1()).public_key()


def _json_segment(result: Comparison, name: str, data: bytes | None) -> Json | None:
    if data is None:
        return None
    try:
        return parse_json(data)
    except JsonSourceError as error:
        result.fail(f"the {name} must be strict JSON (§8.1)", error.message)
        return None


def _segments(result: Comparison, data: bytes) -> list[bytes | None] | None:
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        result.fail("the JWS must be a compact serialization in ASCII (§8.1)", "non-ASCII bytes")
        return None
    parts = text.split(".")
    if len(parts) != 3:
        result.fail("the JWS must have three segments (§8.1)", f"{len(parts)} segments")
        return None
    decoded: list[bytes | None] = []
    for name, part in zip(("header", "payload", "signature"), parts, strict=True):
        value = b64url_decode(part)
        if value is None:
            result.fail(
                f"the {name} segment must be strict unpadded base64url (§8.1)", _text(part[:80])
            )
        decoded.append(value)
    return decoded


def compare_issuer(case: Case, data: bytes) -> Comparison:
    """Check the JWS of a ``sign`` result against an issuer case (AC-29, AC-33, OFF §8.1).

    Every problem fails the case with a message naming the check; a malformed JWS is a failed
    case, never a harness failure. ``case`` is the case of the generated suite, so the expected
    credential and the private key are read from there, never from the adapter's copy.
    """
    result = Comparison()
    decoded = _segments(result, data)
    if decoded is None:
        return result
    header_bytes, payload_bytes, signature = decoded
    header = _json_segment(result, "protected header", header_bytes)
    if header is not None:
        expected_header = case.expected["protectedHeader"]
        if plain(header) != expected_header:
            result.fail(
                f"the protected header must be {compact(expected_header)}",
                compact(plain(header)),
            )
    payload = _json_segment(result, "payload", payload_bytes)
    if payload is not None:
        _payload(result, case, payload)
    if signature is not None:
        _signature(result, case, data, signature)
    return result


def compact(value: object) -> str:
    """``value`` as compact JSON in messages."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _payload(result: Comparison, case: Case, payload: Json) -> None:
    ref = case.expected["payload"]
    expected = parse_json(_index_file(case, ref))
    if isinstance(payload, Mapping) and "vc" in payload:
        result.fail("the payload must not be wrapped in a vc claim (§8.1)", "a vc member")
    try:
        same = jcs(payload) == jcs(expected)
    except ValueError as error:
        result.fail("the payload must have a JCS form", str(error))
        return
    if not same:
        result.fail(
            f"the payload must equal the credential {ref['id']} after JCS",
            "a different payload" + _difference(expected, payload),
        )


def _difference(expected: Json, actual: Json) -> str:
    if not isinstance(expected, Mapping) or not isinstance(actual, Mapping):
        return ""
    names = sorted(
        name
        for name in set(expected) | set(actual)
        if name not in expected or name not in actual or jcs(expected[name]) != jcs(actual[name])
    )
    return f" (members differ: {', '.join(names)})"


def _signature(result: Comparison, case: Case, data: bytes, signature: bytes) -> None:
    if len(signature) != 64:
        result.fail(
            "the signature must be the 64-byte R||S encoding (§8.1)", f"{len(signature)} bytes"
        )
        return
    signing_input = data.rsplit(b".", 1)[0]
    r = int.from_bytes(signature[:32])
    s = int.from_bytes(signature[32:])
    try:
        _public_key(case).verify(
            encode_dss_signature(r, s), signing_input, ec.ECDSA(hashes.SHA256())
        )
    except (InvalidSignature, ValueError):
        result.fail(
            "the signature must verify with the public key of "
            f"{case.inputs['privateKey']['id']} (§8.1)",
            "a signature that does not verify",
        )


Comparer = Callable[[Case, Mapping[str, Any]], Comparison]

JSON_COMPARERS: dict[str, Comparer] = {
    "core-evaluator": compare_evaluator,
    "core-verifier": compare_verifier,
    "core-validator": compare_validator,
}
"""Class → comparison of a JSON result."""
