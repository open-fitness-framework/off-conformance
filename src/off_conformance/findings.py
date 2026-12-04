"""Findings of ``off-conformance check`` and the rules that produce them.

A finding names the case, the file, the JSON Pointer (RFC 6901) of the offending value, the rule
and a one-line message. Findings are sorted deterministically (docs/case-format.md, "Check").
"""

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

RULES: dict[str, str] = {
    # Reading and strict JSON (OFF §4.1, AC-12, EC-1, EC-2)
    "unreadable": "A file or directory cannot be read.",
    "json-bom": "The file starts with a byte order mark.",
    "json-utf8": "The file is not valid UTF-8.",
    "json-syntax": "The file is not valid JSON.",
    "json-duplicate-member": "An object has the same member name twice.",
    "json-non-finite": "A non-finite number (NaN, Infinity, -Infinity).",
    "json-lone-surrogate": "A string contains an unpaired UTF-16 surrogate escape.",
    "json-top-level": "The top-level value is not an object.",
    # Limits (AC-13, EC-7)
    "limit-size": "The file is larger than 256 KiB.",
    "limit-depth": "Objects and arrays are nested deeper than 16 levels.",
    "limit-string": "A string or member name is longer than 8 KiB in UTF-8.",
    "limit-number": "A number literal is longer than 40 characters.",
    # Layout (AC-15)
    "layout-class-directory": "An entry under cases/ is not one of the four class directories.",
    "layout-stray-file": "A class directory contains a plain file.",
    "layout-missing-case-json": "A case directory has no case.json.",
    "layout-outside": "case.json resolves outside its case directory.",
    # Generic schema rules (AC-17 and others)
    "unknown-member": "A member that the format does not define.",
    "missing-member": "A required member is missing.",
    "type": "A value has the wrong JSON type.",
    "value": "A value is outside the allowed values.",
    "absolute-uri": "A value that must be an absolute URI is not one.",
    "json-pointer": "A validator pointer is not a JSON Pointer.",
    # Metadata (AC-14 to AC-21)
    "id-pattern": "A case id does not match <evaluator|verifier|validator|issuer>-<topic>-<nnn>.",
    "id-class-prefix": "The id prefix does not match class.",
    "id-directory": "The id differs from the name of the case directory.",
    "id-duplicate": "Two cases have the same id.",
    "title": "title is not a string of 1 to 200 characters.",
    "class-value": "class is not one of the four core classes.",
    "class-directory": "class differs from the name of the parent directory.",
    "spec-refs": "specRefs is not a nonempty array.",
    "spec-ref-section": "A specRefs section is not of the form <n>[.<n>...].",
    "spec-ref-row": "A specRefs row is empty or used with a section other than 15.1.",
    "extensions-core": "A core case has a nonempty extensions array.",
    "status-value": "status is not active, disputed or withdrawn.",
    "status-issue": "issue is missing for a disputed case, malformed, or used with another status.",
    "status-withdrawn-reason": "withdrawnReason is missing when withdrawn, or used otherwise.",
    "status-replaced-by": "replacedBy is used with a status other than withdrawn.",
    "replaced-by-target": "replacedBy does not name another existing case of the same class.",
    "domain-support-class": "requiresDomainSupport in a class other than core-evaluator.",
    "domain-support-unsupported": "A requiresDomainSupport entry is not in supportedDefinitions.",
    # Inputs and index (AC-22 to AC-30)
    "inputs": "inputs is not an object or lacks a required input of the class.",
    "validator-type": "A validator case names a type outside the seven allowed types.",
    "artifact-ref": "A value is not an ArtifactRef (id and digest).",
    "digest": "A digest is not sha-256 with 64 lower-case hexadecimal characters.",
    "index-location": "inputs.artifacts is not a path inside the case directory.",
    "index-missing": "The artifact index does not exist.",
    "index-id": "An index entry id is not an absolute URI.",
    "index-path": "An index path is not confined to the case directory.",
    "index-file-missing": "The file of an index entry does not exist or is not a regular file.",
    "index-file-case": "A path differs from the name on disk only in letter case.",
    "index-digest-mismatch": "The SHA-256 of a file differs from its index entry.",
    "index-duplicate-entry": "The index lists the same id and digest twice.",
    "artifact-ref-unresolved": "An ArtifactRef has no index entry with the same id and digest.",
    # Expectations (AC-31 to AC-37)
    "evaluation-status-value": "evaluationStatus is not completed or error.",
    "result-value": "result is not FIT, NOT_FIT, NOT_ASSESSABLE or null.",
    "evaluation-coherence": "result and errors do not fit evaluationStatus.",
    "requirement-results-required": "A completed evaluator case has no requirementResults.",
    "requirement-id-duplicate": "Two requirementResults have the same id.",
    "outcome-value": "outcome is not PASS, FAIL, UNKNOWN or CONFLICT.",
    "predicate-value": "predicate is not PASS or FAIL.",
    "verifier-reasons": "reasons does not fit accepted.",
    "validator-errors": "errors does not fit valid.",
    "code-unknown": "A code is not in the core code list of OFF §11.",
    "code-set-conflict": "The same code or entry is in both mustInclude and mustNotInclude.",
    "code-unspecified": "UNSPECIFIED is listed under mustInclude.",
    "issuer-protected-header": "protectedHeader is missing or not an object.",
    "issuer-payload": "payload is missing.",
    # Statements and the inventory (PROJ-12, docs/coverage.md)
    "statements": "statements is not a nonempty array of statement ids without duplicates.",
    "statement-unknown": "A case names a statement id that is not in the inventory.",
    "statement-spec-ref": "A named statement's section (or a parent section) is not in specRefs.",
    "inventory-missing": "The inventory or the vendored spec text is missing.",
    "inventory-commit": "specCommit differs from the commit of the vendored spec text.",
    "statement-id": "A statement id is not <section>-<n> of its own section, or is used twice.",
    "statement-section": "A statement's section is not a section 1 to 15 of the spec text.",
    "statement-text": "A statement's text is not found verbatim in its section of the spec text.",
    "statement-keyword": "A BCP 14 keyword of sections 1 to 15 lies in no statement or in several.",
    "statement-level": "A statement's level is not the strongest keyword of its text.",
    "statement-class": "An extension-section statement or a 15.1 row has the wrong class.",
    "statement-row": "A row of the section 15.1 table has no statement or more than one.",
    "statement-justification": (
        "A justification has an unknown category, is not one sentence, or belongs to a "
        "statement that a case names."
    ),
    # Generator (PROJ-4, docs/generator.md)
    "manifest-missing": "A case directory has no src/manifest.json.",
    "manifest-invalid": "src/manifest.json is not a valid manifest.",
    "source-missing": "A source file under src/ does not exist.",
    "source-invalid": "A source is not strict JSON or has no output or JCS form.",
    "fixture-unknown": "A fixtures: source names no file under fixtures/.",
    "example-unknown": "An examples: source names no vendored example file or signed report.",
    "example-report": "An example's signed report cannot be rebuilt with its pinned digest.",
    "output-path": "An output path is not allowed or collides with another output.",
    "placeholder-invalid": "A string looks like a placeholder but is malformed.",
    "placeholder-target": "A @digest: placeholder names no output of the case.",
    "placeholder-cycle": "@digest: placeholders form a cycle.",
    "key-name": "A key name has characters other than lower-case letters, digits and hyphens.",
    "operation-invalid": "An adversarial operation is malformed or cannot produce its defect.",
    "operations-conflict": "Operations or the nonce mode of a signature contradict each other.",
    "signature-invalid": "A generated signature does not verify (generator error).",
    "generated-missing": "A committed generated file is missing.",
    "generated-differs": "A generated file differs from the regenerated bytes.",
    "stale-file": "A file in a case directory is neither under src/ nor a generated output.",
    "committed-jws": "A file outside the git-ignored outputs contains a JWS.",
    "committed-private-jwk": (
        "A file outside the git-ignored outputs contains a JWK with d "
        "(except the published TEST-ONLY keys of the vendored examples)."
    ),
}
"""Every rule of ``check`` with a one-line description (also listed in docs/case-format.md)."""

GENERATOR_RULES = frozenset(list(RULES)[list(RULES).index("manifest-missing") :])
"""The rules that come from the generator (PROJ-4); ``generate`` reports them as errors."""


def escape_token(token: str | int) -> str:
    """Escape one reference token for a JSON Pointer (RFC 6901 §3)."""
    return str(token).replace("~", "~0").replace("/", "~1")


def pointer(tokens: Iterable[str | int]) -> str:
    """Build a JSON Pointer from reference tokens; the empty pointer means the whole document."""
    return "".join("/" + escape_token(token) for token in tokens)


def _pointer_sort_key(value: str) -> tuple[tuple[int, int, str], ...]:
    if not value:
        return ()
    key: list[tuple[int, int, str]] = []
    for raw in value[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if token.isascii() and token.isdigit():
            key.append((0, int(token), token))
        else:
            key.append((1, 0, token))
    return tuple(key)


def printable(text: str) -> str:
    """Return ``text`` with every character outside printable ASCII written as an escape."""
    if text.isascii() and text.isprintable():
        return text
    return "".join(
        char if " " <= char <= "~" else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


def quote(value: object, limit: int = 80) -> str:
    """Render a JSON value compactly for a message, shortened to about ``limit`` characters."""
    try:
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    except (TypeError, ValueError):  # pragma: no cover - defensive, values come from json
        text = repr(value)
    if len(text) > limit:
        text = text[: limit - 3] + "..."
    return text


@dataclass(frozen=True)
class Finding:
    """One finding of ``check``: ``<case id>: <file>#<pointer>: <rule>: <message>``."""

    case_id: str
    file: str
    pointer: str
    rule: str
    message: str

    def __post_init__(self) -> None:
        if self.rule not in RULES:
            raise ValueError(f"unknown rule {self.rule!r}")

    def sort_key(self) -> tuple[str, str, tuple[tuple[int, int, str], ...], str, str]:
        """Sort by case id, file, JSON Pointer (array indices numerically), rule and message."""
        return (
            self.case_id,
            self.file,
            _pointer_sort_key(self.pointer),
            self.rule,
            self.message,
        )

    def line(self) -> str:
        """The output line of this finding, printable ASCII only."""
        return printable(f"{self.case_id}: {self.file}#{self.pointer}: {self.rule}: {self.message}")


def sorted_findings(findings: Sequence[Finding]) -> tuple[Finding, ...]:
    """Remove exact duplicates and sort findings deterministically."""
    return tuple(sorted(set(findings), key=Finding.sort_key))
