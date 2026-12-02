"""Rules of one case: reading, schema, and the rules a schema cannot express.

Covers docs/case-format.md: ``id`` and ``class`` versus the directory names, the artifact index
of accepted proposal #2 (paths confined to the case directory, exact letter case, SHA-256 digests,
duplicate entries), the resolution of every ArtifactRef (OFF §4.3), duplicate requirement ids,
codes in both halves of a code set, UNSPECIFIED under ``mustInclude``, and
``requiresDomainSupport``.
"""

import hashlib
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from off_conformance.findings import Finding, pointer, quote
from off_conformance.paths import PathIssue, PathProblem, locate
from off_conformance.schemas import ARTIFACTS_SCHEMA, CASE_SCHEMA, schema_problems
from off_conformance.strict_json import StrictJson, read_strict

CASE_FILE = "case.json"
DEFAULT_INDEX = "artifacts.json"

_ARTIFACT_REFS: dict[str, tuple[tuple[str, ...], ...]] = {
    "core-evaluator": (
        ("inputs", "request"),
        ("inputs", "authorizedTrustPolicies", "*"),
        ("inputs", "supportedDefinitions", "*"),
        ("requiresDomainSupport", "*"),
    ),
    "core-verifier": (("inputs", "report"), ("inputs", "trustPolicy")),
    "core-validator": (("inputs", "object"),),
    "core-issuer": (
        ("inputs", "reportBody"),
        ("inputs", "privateKey"),
        ("expected", "payload"),
    ),
}
"""Where each class has ArtifactRefs (``*`` stands for every array entry)."""

_INDEX_RULES = {
    PathProblem.SYNTAX: "index-path",
    PathProblem.OUTSIDE: "index-path",
    PathProblem.MISSING: "index-file-missing",
    PathProblem.NOT_A_FILE: "index-file-missing",
    PathProblem.LETTER_CASE: "index-file-case",
    PathProblem.UNREADABLE: "unreadable",
}

_INDEX_LOCATION_RULES = {
    PathProblem.SYNTAX: "index-location",
    PathProblem.OUTSIDE: "index-location",
    PathProblem.MISSING: "index-missing",
    PathProblem.NOT_A_FILE: "index-missing",
    PathProblem.LETTER_CASE: "index-file-case",
    PathProblem.UNREADABLE: "unreadable",
}

_CASE_FILE_RULES = {
    PathProblem.SYNTAX: "layout-missing-case-json",  # pragma: no cover - "case.json" is valid
    PathProblem.OUTSIDE: "layout-outside",
    PathProblem.MISSING: "layout-missing-case-json",
    PathProblem.NOT_A_FILE: "layout-missing-case-json",
    PathProblem.LETTER_CASE: "layout-missing-case-json",
    PathProblem.UNREADABLE: "unreadable",
}

UNSPECIFIED = "UNSPECIFIED"
"""The generic code of OFF §11 that a case may forbid but never require."""

Tokens = tuple[str | int, ...]
RefKey = tuple[str, str]


@dataclass(frozen=True)
class CaseDir:
    """A case directory ``cases/<class_dir>/<name>`` of the suite."""

    class_dir: str
    name: str
    path: Path

    @property
    def rel(self) -> str:
        """The path of the case directory relative to the suite directory."""
        return f"cases/{self.class_dir}/{self.name}"

    def file(self, path: str) -> str:
        """The path of a file of this case relative to the suite directory."""
        return f"{self.rel}/{path}"

    def finding(self, file: str, at: str, rule: str, message: str) -> Finding:
        """A finding about ``file`` (relative to the case directory) at pointer ``at``."""
        return Finding(self.name, self.file(file), at, rule, message)


@dataclass(frozen=True)
class LoadedCase:
    """A case directory with its parsed ``case.json`` (``None`` if it could not be read)."""

    case: CaseDir
    document: dict[str, object] | None
    findings: tuple[Finding, ...]

    def member(self, name: str) -> object:
        """A top-level member of ``case.json``, or ``None``."""
        return None if self.document is None else self.document.get(name)


def _strict_findings(case: CaseDir, file: str, result: StrictJson) -> list[Finding]:
    return [case.finding(file, p.pointer, p.rule, p.message) for p in result.problems]


def load_case(case: CaseDir) -> LoadedCase:
    """Locate ``case.json`` inside the case directory and read it strictly (EC-1, EC-2)."""
    located = locate(case.path, CASE_FILE)
    if isinstance(located, PathIssue):
        message = located.message
        if located.problem in (PathProblem.MISSING, PathProblem.LETTER_CASE):
            message = f"case directory has no {CASE_FILE}" + (
                f" ({message})" if located.problem is PathProblem.LETTER_CASE else ""
            )
        finding = case.finding(CASE_FILE, "", _CASE_FILE_RULES[located.problem], message)
        return LoadedCase(case, None, (finding,))
    try:
        result = read_strict(located)
    except OSError as error:
        finding = case.finding(CASE_FILE, "", "unreadable", f"cannot read: {error.strerror}")
        return LoadedCase(case, None, (finding,))
    return LoadedCase(case, result.value, tuple(_strict_findings(case, CASE_FILE, result)))


def _get(value: object, *tokens: str | int) -> object:
    for token in tokens:
        if isinstance(token, str) and isinstance(value, Mapping):
            value = value.get(token)
        elif isinstance(token, int) and isinstance(value, list) and 0 <= token < len(value):
            value = value[token]
        else:
            return None
    return value


def _expand(value: object, path: Sequence[str], prefix: Tokens = ()) -> Iterator[Tokens]:
    """Every concrete token path matching ``path`` (``*`` matches each array index)."""
    if not path:
        yield prefix
        return
    head, rest = path[0], path[1:]
    if head == "*":
        if isinstance(value, list):
            for index, item in enumerate(value):
                yield from _expand(item, rest, (*prefix, index))
    elif isinstance(value, Mapping) and head in value:
        yield from _expand(value[head], rest, (*prefix, head))


def ref_key(value: object) -> RefKey | None:
    """The (``id``, digest value) of a well-formed ArtifactRef or index entry, else ``None``."""
    if not isinstance(value, Mapping):
        return None
    ident = value.get("id")
    digest = value.get("digest")
    if not isinstance(ident, str) or not isinstance(digest, Mapping):
        return None
    algorithm, hex_value = digest.get("algorithm"), digest.get("value")
    if algorithm != "sha-256" or not isinstance(hex_value, str):
        return None
    if len(hex_value) != 64 or any(char not in "0123456789abcdef" for char in hex_value):
        return None
    return (ident, hex_value)


def _metadata_findings(loaded: LoadedCase) -> Iterator[Finding]:
    case = loaded.case
    ident = loaded.member("id")
    if isinstance(ident, str) and ident != case.name:
        yield case.finding(
            CASE_FILE,
            "/id",
            "id-directory",
            f"id {quote(ident)} differs from the case directory name {quote(case.name)}",
        )
    cls = loaded.member("class")
    if isinstance(cls, str) and cls != case.class_dir:
        yield case.finding(
            CASE_FILE,
            "/class",
            "class-directory",
            f"class {quote(cls)} differs from the parent directory {quote(case.class_dir)}",
        )


def _requirement_findings(loaded: LoadedCase) -> Iterator[Finding]:
    results = _get(loaded.document, "expected", "requirementResults")
    if loaded.member("class") != "core-evaluator" or not isinstance(results, list):
        return
    seen: dict[str, int] = {}
    for index, result in enumerate(results):
        ident = _get(result, "id")
        if not isinstance(ident, str):
            continue
        if ident in seen:
            yield loaded.case.finding(
                CASE_FILE,
                pointer(["expected", "requirementResults", index, "id"]),
                "requirement-id-duplicate",
                f"requirement id {quote(ident)} is already used by "
                f"/expected/requirementResults/{seen[ident]}",
            )
        else:
            seen[ident] = index


def _code_set_paths(document: Mapping[str, object], cls: object) -> Iterator[Tokens]:
    if cls == "core-evaluator":
        yield ("expected", "errors")
        for result in _expand(document, ("expected", "requirementResults", "*")):
            yield (*result, "reasons")
            for entry in _expand(_get(document, *result), ("excludedTrace", "*")):
                yield (*result, *entry, "reasons")
    elif cls == "core-verifier":
        yield ("expected", "reasons")
    elif cls == "core-validator":
        yield ("expected", "errors")


def _code_set_findings(loaded: LoadedCase) -> Iterator[Finding]:
    document = loaded.document
    if document is None:  # pragma: no cover - only called for parsed cases
        return
    for path in _code_set_paths(document, document.get("class")):
        must = _get(document, *path, "mustInclude")
        if not isinstance(must, list):
            continue
        for index, item in enumerate(must):
            code = item.get("code") if isinstance(item, dict) else item
            if code == UNSPECIFIED:
                # OFF §11: UNSPECIFIED only when no listed code fits, so no case can require it.
                yield loaded.case.finding(
                    CASE_FILE,
                    pointer([*path, "mustInclude", index]),
                    "code-unspecified",
                    "UNSPECIFIED must not be listed under mustInclude: OFF Section 11 allows it "
                    "only when no listed code describes the situation",
                )
        must_not = _get(document, *path, "mustNotInclude")
        if not isinstance(must_not, list):
            continue
        included = {json.dumps(item, sort_keys=True) for item in must}
        for index, item in enumerate(must_not):
            if json.dumps(item, sort_keys=True) in included:
                what = "code" if isinstance(item, str) else "entry"
                yield loaded.case.finding(
                    CASE_FILE,
                    pointer([*path, "mustNotInclude", index]),
                    "code-set-conflict",
                    f"{what} {quote(item)} is in both mustInclude and mustNotInclude",
                )


def _domain_support_findings(loaded: LoadedCase) -> Iterator[Finding]:
    required = loaded.member("requiresDomainSupport")
    if loaded.member("class") != "core-evaluator" or not isinstance(required, list):
        return
    supported_list = _get(loaded.document, "inputs", "supportedDefinitions")
    supported = (
        {key for key in map(ref_key, supported_list) if key is not None}
        if isinstance(supported_list, list)
        else set()
    )
    for index, entry in enumerate(required):
        key = ref_key(entry)
        if key is not None and key not in supported:
            yield loaded.case.finding(
                CASE_FILE,
                pointer(["requiresDomainSupport", index]),
                "domain-support-unsupported",
                f"{quote(key[0])} with this digest is not in inputs.supportedDefinitions",
            )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _index_entry_findings(
    case: CaseDir, index_file: str, entries: list[object]
) -> Iterator[Finding]:
    seen: dict[RefKey, int] = {}
    for position, entry in enumerate(entries):
        key = ref_key(entry)
        if key is not None:
            if key in seen:
                yield case.finding(
                    index_file,
                    pointer(["artifacts", position]),
                    "index-duplicate-entry",
                    f"id {quote(key[0])} with the same digest is already listed at "
                    f"/artifacts/{seen[key]}",
                )
            else:
                seen[key] = position
        path = _get(entry, "path")
        if not isinstance(path, str):
            continue
        at = pointer(["artifacts", position, "path"])
        located = locate(case.path, path)
        if isinstance(located, PathIssue):
            message = located.message
            if located.problem in (PathProblem.SYNTAX, PathProblem.OUTSIDE):
                message = f"path {quote(path)} {message}; the file is not read"
            yield case.finding(index_file, at, _INDEX_RULES[located.problem], message)
            continue
        try:
            actual = _sha256(located)
        except OSError as error:
            yield case.finding(index_file, at, "unreadable", f"cannot read: {error.strerror}")
            continue
        if key is not None and actual != key[1]:
            yield case.finding(
                index_file,
                pointer(["artifacts", position, "digest", "value"]),
                "index-digest-mismatch",
                f"SHA-256 of {path} is {actual}, the index says {key[1]}",
            )


def _index_findings(loaded: LoadedCase) -> tuple[list[Finding], set[RefKey] | None]:
    """Check the artifact index; return the findings and the indexed (id, digest) pairs."""
    case = loaded.case
    inputs = loaded.member("inputs")
    explicit = isinstance(inputs, Mapping) and "artifacts" in inputs
    index_path = inputs.get("artifacts") if isinstance(inputs, Mapping) else DEFAULT_INDEX
    if not explicit:
        index_path = DEFAULT_INDEX
    if not isinstance(index_path, str):
        return [], None  # the schema reports the type
    located = locate(case.path, index_path)
    if isinstance(located, PathIssue):
        message = located.message
        if located.problem in (PathProblem.SYNTAX, PathProblem.OUTSIDE):
            message = f"index path {quote(index_path)} {message}"
        elif located.problem is PathProblem.MISSING:
            message = f"artifact index {index_path} does not exist"
        rule = _INDEX_LOCATION_RULES[located.problem]
        if explicit:
            finding = case.finding(CASE_FILE, "/inputs/artifacts", rule, message)
        else:
            finding = case.finding(index_path, "", rule, message)
        return [finding], None
    try:
        result = read_strict(located)
    except OSError as error:
        return [case.finding(index_path, "", "unreadable", f"cannot read: {error.strerror}")], None
    if result.value is None:
        return _strict_findings(case, index_path, result), None
    findings = [
        case.finding(index_path, p.pointer, p.rule, p.message)
        for p in schema_problems(ARTIFACTS_SCHEMA, result.value)
    ]
    entries = result.value.get("artifacts")
    if not isinstance(entries, list):
        return findings, None
    findings.extend(_index_entry_findings(case, index_path, entries))
    return findings, {key for key in map(ref_key, entries) if key is not None}


def _reference_findings(loaded: LoadedCase, indexed: set[RefKey]) -> Iterator[Finding]:
    document = loaded.document
    cls = loaded.member("class")
    if document is None or not isinstance(cls, str) or cls not in _ARTIFACT_REFS:
        return
    for path in _ARTIFACT_REFS[cls]:
        for tokens in _expand(document, path):
            key = ref_key(_get(document, *tokens))
            if key is not None and key not in indexed:
                yield loaded.case.finding(
                    CASE_FILE,
                    pointer(tokens),
                    "artifact-ref-unresolved",
                    f"no index entry with id {quote(key[0])} and digest sha-256 {key[1]}",
                )


def check_case(loaded: LoadedCase) -> list[Finding]:
    """Every finding of one case, apart from the suite-wide rules."""
    findings = list(loaded.findings)
    if loaded.document is None:
        return findings
    case = loaded.case
    findings.extend(
        case.finding(CASE_FILE, p.pointer, p.rule, p.message)
        for p in schema_problems(CASE_SCHEMA, loaded.document)
    )
    findings.extend(_metadata_findings(loaded))
    findings.extend(_requirement_findings(loaded))
    findings.extend(_code_set_findings(loaded))
    findings.extend(_domain_support_findings(loaded))
    index_findings, indexed = _index_findings(loaded)
    findings.extend(index_findings)
    if indexed is not None:
        findings.extend(_reference_findings(loaded, indexed))
    return findings
