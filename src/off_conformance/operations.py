"""The catalogue of adversarial JWS operations (PROJ-4, OFF §8.1).

Every operation produces exactly one defect. Operations on the header or the payload run before
signing (the signature over the changed bytes is valid); operations on the signature or the
segments run after signing. This module parses operations from a manifest and rejects
contradicting combinations; ``jws`` applies them.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum

from off_conformance.jsonio import Json, JsonNumber


class Stage(Enum):
    """When an operation runs."""

    BEFORE = "before"
    AFTER = "after"


@dataclass(frozen=True)
class OperationSpec:
    """An operation of the catalogue: stage, parameters and a one-line effect."""

    name: str
    stage: Stage
    params: tuple[str, ...]
    effect: str


_B64_SEGMENTS = ("header", "payload", "signature")

CATALOGUE: dict[str, OperationSpec] = {
    spec.name: spec
    for spec in (
        OperationSpec(
            "header-set", Stage.BEFORE, ("member", "value"), "set a protected header member"
        ),
        OperationSpec(
            "header-remove", Stage.BEFORE, ("member",), "remove a protected header member"
        ),
        OperationSpec(
            "header-bytes", Stage.BEFORE, ("value",), "use literal protected header bytes"
        ),
        OperationSpec("payload-wrap-vc", Stage.BEFORE, (), 'wrap the credential as {"vc": ...}'),
        OperationSpec("payload-set", Stage.BEFORE, ("member", "value"), "set a payload member"),
        OperationSpec("payload-remove", Stage.BEFORE, ("member",), "remove a payload member"),
        OperationSpec("payload-bytes", Stage.BEFORE, ("value",), "use literal payload bytes"),
        OperationSpec(
            "embed-jwk", Stage.BEFORE, (), "add a jwk header member with the signing public key"
        ),
        OperationSpec("alg-none", Stage.AFTER, (), "header alg none, empty signature"),
        OperationSpec(
            "hmac", Stage.AFTER, (), "header alg HS256, HMAC keyed with the public key bytes"
        ),
        OperationSpec("der-signature", Stage.AFTER, (), "signature in ASN.1 DER"),
        OperationSpec("high-s", Stage.AFTER, (), "s replaced by n - s (still valid)"),
        OperationSpec(
            "reformat-payload",
            Stage.AFTER,
            (),
            "payload segment as indented JSON of the same value",
        ),
        OperationSpec(
            "tamper-payload", Stage.AFTER, ("member", "value"), "one payload value changed"
        ),
        OperationSpec("truncate-signature", Stage.AFTER, (), "63 signature bytes"),
        OperationSpec("extend-signature", Stage.AFTER, (), "65 signature bytes"),
        OperationSpec("b64-padding", Stage.AFTER, ("segment",), "base64 padding in a segment"),
        OperationSpec(
            "b64-standard-alphabet", Stage.AFTER, ("segment",), "+ and / instead of - and _"
        ),
        OperationSpec(
            "b64-noncanonical-bits", Stage.AFTER, ("segment",), "nonzero unused trailing bits"
        ),
        OperationSpec("b64-whitespace", Stage.AFTER, ("segment",), "a space inside a segment"),
        OperationSpec("segments", Stage.AFTER, ("count",), "two or four segments"),
    )
}
"""Every operation by name, in the order of docs/generator.md."""

SIGNATURE_OPERATIONS = frozenset(
    {"alg-none", "hmac", "der-signature", "high-s", "truncate-signature", "extend-signature"}
)
"""Operations that replace the signature; at most one per JWS."""
_HEADER_CHANGES = frozenset({"header-set", "header-remove", "embed-jwk", "alg-none", "hmac"})
_PAYLOAD_CHANGES = frozenset(
    {"payload-set", "payload-remove", "payload-wrap-vc", "reformat-payload", "tamper-payload"}
)
VALUE_OPERATIONS = frozenset({"header-set", "payload-set", "tamper-payload"})
"""Operations whose ``value`` may contain placeholders."""


@dataclass(frozen=True)
class Operation:
    """A parsed operation with its parameters and its JSON Pointer in the manifest."""

    name: str
    params: Mapping[str, Json]
    at: str

    @property
    def stage(self) -> Stage:
        """The stage of the operation."""
        return CATALOGUE[self.name].stage

    def text(self, param: str) -> str:
        """A string parameter (validated by ``parse_operation``)."""
        value = self.params[param]
        assert isinstance(value, str)  # noqa: S101 - guaranteed by parse_operation
        return value


@dataclass(frozen=True)
class Problem:
    """A problem of an operation list: pointer, rule and message."""

    at: str
    rule: str
    message: str


def _param_problem(name: str, param: str, value: Json) -> str | None:
    if param == "member" and (not isinstance(value, str) or not value):
        return "member must be a nonempty string"
    if (
        param == "value"
        and name in ("header-bytes", "payload-bytes")
        and not isinstance(value, str)
    ):
        return "value must be a string (the literal bytes as UTF-8 text)"
    if param == "segment" and value not in _B64_SEGMENTS:
        return 'segment must be "header", "payload" or "signature"'
    if param == "count" and not (isinstance(value, JsonNumber) and value.text in ("2", "4")):
        return "count must be 2 or 4"
    return None


def is_two_segments(operation: Operation) -> bool:
    """Whether ``operation`` is ``segments`` with count 2."""
    count = operation.params.get("count")
    return isinstance(count, JsonNumber) and count.text == "2"


def parse_operation(raw: Json, at: str) -> Operation | Problem:
    """Parse one operation: a name, or an object with ``op`` and the parameters."""
    params: dict[str, Json] = {}
    if isinstance(raw, str):
        name = raw
    elif isinstance(raw, dict):
        op = raw.get("op")
        if not isinstance(op, str):
            return Problem(at, "operation-invalid", 'an operation object needs a string "op"')
        name = op
        params = {key: value for key, value in raw.items() if key != "op"}
    else:
        return Problem(at, "operation-invalid", "an operation is a string or an object")
    spec = CATALOGUE.get(name)
    if spec is None:
        return Problem(at, "operation-invalid", f"unknown operation {name!r}")
    for param in spec.params:
        if param not in params:
            return Problem(at, "operation-invalid", f"{name} needs the parameter {param!r}")
    for param in params:
        if param not in spec.params:
            return Problem(
                f"{at}/{param}", "operation-invalid", f"{name} has no parameter {param!r}"
            )
    for param, value in params.items():
        problem = _param_problem(name, param, value)
        if problem is not None:
            return Problem(f"{at}/{param}", "operation-invalid", f"{name}: {problem}")
    return Operation(name, params, at)


def _conflict(operation: Operation, message: str) -> Problem:
    return Problem(operation.at, "operations-conflict", message)


def combination_problems(
    operations: Sequence[Operation], nonce: str, credential_output: bool
) -> Iterator[Problem]:
    """Contradicting combinations of ``operations`` with each other and the nonce mode."""
    seen_after = False
    seen: dict[str, Operation] = {}
    signature_op: Operation | None = None
    b64_seen: set[tuple[str, str]] = set()
    names = {operation.name for operation in operations}
    for operation in operations:
        name = operation.name
        if operation.stage is Stage.AFTER:
            seen_after = True
        elif seen_after:
            yield _conflict(
                operation,
                f"{name} runs before signing and cannot follow an after-signing operation",
            )
        unique = not CATALOGUE[name].params or name in (
            "header-bytes",
            "payload-bytes",
            "segments",
            "tamper-payload",
        )
        if unique and name in seen:
            yield _conflict(operation, f"{name} is listed twice")
        seen.setdefault(name, operation)
        if name in SIGNATURE_OPERATIONS:
            if signature_op is not None and signature_op.name != name:
                yield _conflict(operation, f"{name} contradicts {signature_op.name}")
            signature_op = signature_op or operation
        if name.startswith("b64-"):
            key = (name, operation.text("segment"))
            if key in b64_seen:
                yield _conflict(operation, f"{name} on the {key[1]} segment is listed twice")
            b64_seen.add(key)
            if key[1] == "signature" and "alg-none" in names:
                yield _conflict(operation, f"{name} needs a signature, alg-none removes it")
        if name == "header-bytes" and names & _HEADER_CHANGES:
            other = sorted(names & _HEADER_CHANGES)[0]
            yield _conflict(operation, f"header-bytes contradicts {other}")
        if name == "payload-bytes":
            if names & _PAYLOAD_CHANGES:
                other = sorted(names & _PAYLOAD_CHANGES)[0]
                yield _conflict(operation, f"payload-bytes contradicts {other}")
            if credential_output:
                yield _conflict(
                    operation, "payload-bytes contradicts credentialOutput (no credential)"
                )
        if name == "reformat-payload" and "tamper-payload" in names:
            yield _conflict(operation, "reformat-payload contradicts tamper-payload")
        if name in ("alg-none", "hmac") and nonce != "rfc6979":
            yield _conflict(
                operation, f"{name} replaces the signature; nonce {nonce} has no effect"
            )
        if name == "high-s" and nonce == "short-s":
            yield _conflict(operation, "high-s contradicts nonce short-s")
    yield from _segment_problems(operations, names)


def _segment_problems(operations: Sequence[Operation], names: set[str]) -> Iterator[Problem]:
    for operation in operations:
        if not (operation.name == "segments" and is_two_segments(operation)):
            continue
        others = sorted(names & SIGNATURE_OPERATIONS)
        others += [
            other.name
            for other in operations
            if other.name.startswith("b64-") and other.params.get("segment") == "signature"
        ]
        if others:
            yield _conflict(operation, f"segments 2 removes the signature that {others[0]} needs")
