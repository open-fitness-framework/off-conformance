"""The manifest of a case, ``src/manifest.json`` (PROJ-4, docs/generator.md "Manifest").

``{"artifacts": [ ... ]}`` lists every artifact of the case. Each entry has an ``output`` path in
the case directory and either a ``source`` (a path under ``src/`` or ``fixtures:<path>``) or a
``key`` (a private test key, ``core-issuer`` cases only), and optionally ``id``, ``raw``,
``index``, ``sign`` and ``select``. A source ``examples:<path>`` names a file of the vendored OFF
examples or one of their signed reports (PROJ-11). This module validates a manifest and returns
its entries.
"""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from off_conformance.examples import EXAMPLE_PREFIX, is_published_key
from off_conformance.jsonio import Json
from off_conformance.keys import key_name_problem, private_key_path
from off_conformance.operations import (
    Operation,
    Problem,
    combination_problems,
    parse_operation,
)
from off_conformance.paths import path_syntax_problem

MANIFEST = "src/manifest.json"
CASE_SOURCE = "src/case.json"
CASE_OUTPUT = "case.json"
INDEX_OUTPUT = "artifacts.json"
GITIGNORE_OUTPUT = ".gitignore"
RESERVED_OUTPUTS = (CASE_OUTPUT, INDEX_OUTPUT, GITIGNORE_OUTPUT)
SIGNED_SUFFIXES = (".jws", ".jwt")
FIXTURE_PREFIX = "fixtures:"
NONCE_MODES = ("rfc6979", "short-r", "short-s")

_ENTRY_MEMBERS = ("id", "source", "key", "output", "raw", "index", "sign", "select")
_SIGN_MEMBERS = ("key", "kid", "nonce", "operations", "credentialOutput")
_SEGMENT = re.compile(r"[A-Za-z0-9_-][A-Za-z0-9._-]*")
_ABSOLUTE_URI = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:\S+")


@dataclass(frozen=True)
class Sign:
    """How a signed output is built."""

    key: str
    kid: str
    nonce: str
    operations: tuple[Operation, ...]
    credential_output: str | None
    at: str


@dataclass(frozen=True)
class Entry:
    """One artifact of the manifest; ``at`` is its JSON Pointer in the manifest."""

    at: str
    id: str | None
    output: str
    source: str | None
    fixture: bool
    key: str | None
    raw: bool
    indexed: bool
    sign: Sign | None
    example: bool = False
    select: str | None = None

    @property
    def is_fixture_copy(self) -> bool:
        """A copy of a shared fixture (not committed)."""
        return self.fixture and self.sign is None

    @property
    def is_example_report(self) -> bool:
        """A signed report of a vendored example, rebuilt by the generator (git-ignored)."""
        return self.example and self.source is not None and is_signed_path(self.source)

    @property
    def is_example_key(self) -> bool:
        """A copy of a published TEST-ONLY key of a vendored example (git-ignored)."""
        return self.example and self.source is not None and is_published_key(self.source)

    @property
    def is_example_copy(self) -> bool:
        """Any other copy of a vendored example file (git-ignored, listed in .gitignore)."""
        return self.example and not self.is_example_report and not self.is_example_key


def is_signed_path(path: str) -> bool:
    """Whether ``path`` names a signed output (git-ignored)."""
    return path.endswith(SIGNED_SUFFIXES)


def is_key_path(path: str) -> bool:
    """Whether ``path`` names a private test key file (git-ignored)."""
    segments = path.split("/")
    return len(segments) >= 2 and segments[-2] == "keys" and segments[-1].startswith("TEST-ONLY-")


def output_problem(path: str) -> str | None:
    """Why ``path`` cannot be an output path, or ``None`` (EC-7)."""
    syntax = path_syntax_problem(path)
    if syntax is not None:
        return f"output path {path!r} {syntax}"
    for segment in path.split("/"):
        if not _SEGMENT.fullmatch(segment):
            return (
                f"output path {path!r}: segments use only A-Z, a-z, 0-9, '.', '_' and '-' "
                "and do not start with a dot"
            )
    if path.split("/")[0] == "src":
        return f"output path {path!r} lies under src/"
    if path in RESERVED_OUTPUTS:
        return f"output path {path!r} is written by the generator itself"
    return None


class _Validator:
    def __init__(self, case_class: str) -> None:
        self.case_class = case_class
        self.problems: list[Problem] = []

    def problem(self, at: str, message: str, rule: str = "manifest-invalid") -> None:
        self.problems.append(Problem(at, rule, message))

    def unknown_members(self, value: Mapping[str, Json], allowed: tuple[str, ...], at: str) -> None:
        for name in value:
            if name not in allowed:
                self.problem(f"{at}/{name}", f"unknown member {name!r}")

    def boolean(self, value: Mapping[str, Json], name: str, at: str, default: bool) -> bool:
        member = value.get(name, default)
        if not isinstance(member, bool):
            self.problem(f"{at}/{name}", f"{name} must be true or false")
            return default
        return member

    def key_name(self, value: Json, at: str) -> str | None:
        if not isinstance(value, str):
            self.problem(at, "a key name must be a string")
            return None
        problem = key_name_problem(value)
        if problem is not None:
            self.problem(at, problem, "key-name")
            return None
        return value

    def nonce(self, value: Json, at: str) -> str | None:
        if isinstance(value, list):
            if "short-r" in value and "short-s" in value:
                self.problem(at, "short-r and short-s contradict each other", "operations-conflict")
            else:
                self.problem(at, "nonce must be one string")
            return None
        if not isinstance(value, str):
            self.problem(at, "nonce must be a string")
            return None
        if value.startswith("label:"):
            if value == "label:":
                self.problem(at, "label: needs a nonempty text")
                return None
            return value
        if value not in NONCE_MODES:
            self.problem(at, "nonce must be rfc6979, label:<text>, short-r or short-s")
            return None
        return value

    def sign(self, value: Json, at: str) -> Sign | None:
        if not isinstance(value, dict):
            self.problem(at, "sign must be an object")
            return None
        before = len(self.problems)
        self.unknown_members(value, _SIGN_MEMBERS, at)
        for required in ("key", "kid"):
            if required not in value:
                self.problem(at, f"sign needs {required!r}")
        key = self.key_name(value["key"], f"{at}/key") if "key" in value else None
        kid = value.get("kid")
        if "kid" in value and (not isinstance(kid, str) or not kid):
            self.problem(f"{at}/kid", "kid must be a nonempty string")
        nonce = self.nonce(value.get("nonce", "rfc6979"), f"{at}/nonce")
        credential_output = value.get("credentialOutput")
        if credential_output is not None and not isinstance(credential_output, str):
            self.problem(f"{at}/credentialOutput", "credentialOutput must be a string")
            credential_output = None
        operations = self.operations(value.get("operations", []), f"{at}/operations")
        if len(self.problems) > before or key is None or nonce is None or operations is None:
            return None
        assert isinstance(kid, str)  # noqa: S101 - checked above
        for problem in combination_problems(operations, nonce, credential_output is not None):
            self.problems.append(problem)
        if len(self.problems) > before:
            return None
        return Sign(key, kid, nonce, tuple(operations), credential_output, at)

    def operations(self, value: Json, at: str) -> list[Operation] | None:
        if not isinstance(value, list):
            self.problem(at, "operations must be an array")
            return None
        result: list[Operation] = []
        for index, raw in enumerate(value):
            parsed = parse_operation(raw, f"{at}/{index}")
            if isinstance(parsed, Problem):
                self.problems.append(parsed)
            else:
                result.append(parsed)
        return result if len(result) == len(value) else None

    def entry(self, value: Json, at: str) -> Entry | None:
        if not isinstance(value, dict):
            self.problem(at, "an artifact entry must be an object")
            return None
        before = len(self.problems)
        self.unknown_members(value, _ENTRY_MEMBERS, at)
        raw = self.boolean(value, "raw", at, False)
        indexed = self.boolean(value, "index", at, True)
        ident = value.get("id")
        if ident is None:
            if indexed:
                self.problem(at, "an indexed artifact needs an id")
        elif not isinstance(ident, str) or not _ABSOLUTE_URI.fullmatch(ident):
            self.problem(f"{at}/id", "id must be an absolute URI")
        output = value.get("output")
        if not isinstance(output, str):
            self.problem(at if output is None else f"{at}/output", "output must be a string")
            output = None
        has_source, has_key = "source" in value, "key" in value
        if has_source == has_key:
            self.problem(at, "an artifact has exactly one of source and key")
        source, fixture, key = self.source(value, at) if has_source else (None, False, None)
        example = has_source and isinstance(value["source"], str)
        example = example and str(value["source"]).startswith(EXAMPLE_PREFIX)
        if has_key and not has_source:
            key = self.key_output(value, at, raw, output)
        sign = self.sign(value["sign"], f"{at}/sign") if "sign" in value else None
        if "sign" in value and (raw or has_key):
            self.problem(f"{at}/sign", "sign cannot be combined with raw or key")
        select = self.select(value, at, example, source)
        if example:
            self.example_source(value, at, source, output)
        if len(self.problems) > before or output is None:
            return None
        return Entry(
            at,
            ident if isinstance(ident, str) else None,
            output,
            source,
            fixture,
            key,
            raw,
            indexed,
            sign,
            example,
            select,
        )

    def select(
        self, value: Mapping[str, Json], at: str, example: bool, source: str | None
    ) -> str | None:
        if "select" not in value:
            return None
        select = value["select"]
        if not isinstance(select, str) or (select and not select.startswith("/")):
            self.problem(f"{at}/select", "select must be a JSON Pointer")
            return None
        if not example:
            self.problem(f"{at}/select", "select is only allowed with an examples: source")
        elif source is not None and (is_signed_path(source) or is_published_key(source)):
            self.problem(f"{at}/select", "select needs a JSON file, not a report or a key")
        return select

    def example_source(
        self, value: Mapping[str, Json], at: str, source: str | None, output: str | None
    ) -> None:
        """Rules of ``examples:`` sources: byte copies, signed reports and published keys."""
        if value.get("raw") is True:
            self.problem(f"{at}/raw", "examples: sources are always copied byte for byte")
        if "sign" in value:
            self.problem(
                f"{at}/sign",
                "an example's signed report is named directly as the source, "
                "e.g. examples:appendix-a/report.jwt",
            )
        if source is None or output is None or not is_published_key(source):
            return
        if self.case_class != "core-issuer":
            self.problem(
                f"{at}/source", "private key outputs are only allowed in core-issuer cases"
            )
        expected = f"keys/{source.rsplit('/', 1)[-1]}"
        if output != expected:
            self.problem(
                f"{at}/output",
                f"the published key {source} must be written to {expected}",
                "output-path",
            )

    def source(self, value: Mapping[str, Json], at: str) -> tuple[str | None, bool, None]:
        source = value["source"]
        if not isinstance(source, str):
            self.problem(f"{at}/source", "source must be a string")
            return None, False, None
        fixture = source.startswith(FIXTURE_PREFIX)
        if fixture:
            path = source[len(FIXTURE_PREFIX) :]
        elif source.startswith(EXAMPLE_PREFIX):
            path = source[len(EXAMPLE_PREFIX) :]
        else:
            path = source
        problem = path_syntax_problem(path)
        if problem is not None:
            self.problem(f"{at}/source", f"source path {path!r} {problem}")
            return None, False, None
        return path, fixture, None

    def key_output(
        self, value: Mapping[str, Json], at: str, raw: bool, output: str | None
    ) -> str | None:
        key = self.key_name(value["key"], f"{at}/key")
        if self.case_class != "core-issuer":
            self.problem(f"{at}/key", "private key outputs are only allowed in core-issuer cases")
        if raw:
            self.problem(f"{at}/raw", "a key output cannot be raw")
        if key is not None and output is not None and output != private_key_path(key):
            self.problem(
                f"{at}/output",
                f"the private key of {key} must be written to {private_key_path(key)}",
                "output-path",
            )
        return key


def _output_paths(entries: list[Entry]) -> Iterator[tuple[str, str, Entry]]:
    for entry in entries:
        yield entry.output, f"{entry.at}/output", entry
        if entry.sign is not None and entry.sign.credential_output is not None:
            yield entry.sign.credential_output, f"{entry.sign.at}/credentialOutput", entry


def _path_problems(entries: list[Entry]) -> Iterator[Problem]:
    seen: dict[str, str] = {name: "" for name in (*RESERVED_OUTPUTS, "src")}
    for path, at, entry in _output_paths(entries):
        problem = output_problem(path)
        signed = (entry.sign is not None or entry.is_example_report) and at.endswith("/output")
        if problem is None:
            if signed and not is_signed_path(path):
                problem = f"signed output {path!r} must end in .jws or .jwt"
            elif not signed and is_signed_path(path):
                problem = f"output {path!r} ends in .jws or .jwt but is not signed"
            elif entry.key is None and not entry.is_example_key and is_key_path(path):
                problem = f"output {path!r}: keys/TEST-ONLY-* is reserved for key outputs"
        if problem is not None:
            yield Problem(at, "output-path", problem)
            continue
        folded = path.casefold()
        for other in seen:
            if folded == other or folded.startswith(other + "/") or other.startswith(folded + "/"):
                yield Problem(at, "output-path", f"output path {path!r} collides with {other!r}")
                break
        seen[folded] = at


def parse_manifest(document: Json, case_class: str) -> tuple[list[Entry], list[Problem]]:
    """Validate a parsed manifest; return its entries, or the problems if there are any."""
    validator = _Validator(case_class)
    if not isinstance(document, dict):
        validator.problem("", "the manifest must be a JSON object")
        return [], validator.problems
    validator.unknown_members(document, ("artifacts",), "")
    artifacts = document.get("artifacts")
    if not isinstance(artifacts, list):
        validator.problem("" if artifacts is None else "/artifacts", "artifacts must be an array")
        return [], validator.problems
    entries = [
        entry
        for index, raw in enumerate(artifacts)
        if (entry := validator.entry(raw, f"/artifacts/{index}")) is not None
    ]
    if validator.problems:
        return [], validator.problems
    path_problems = list(_path_problems(entries))
    if path_problems:
        return [], path_problems
    return entries, []
