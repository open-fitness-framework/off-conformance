"""Which cases a run executes (docs/adapter-protocol.md, "Case selection"; PROJ-5 AC-17 to AC-23).

The adapter's ``info`` decides the classes and definitions it supports; ``--class`` and
``--case`` narrow the selection; the case status decides whether a case runs and counts.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from off_conformance._version import SPEC_VERSION
from off_conformance.case_rules import CASE_FILE
from off_conformance.layout import CLASSES, find_cases
from off_conformance.protocol import (
    INFO_SCHEMA,
    INFO_SHAPE,
    PROTOCOL_VERSION,
    HarnessFailure,
    JsonResult,
    check_schema,
    unknown_members,
)

COMMANDS = {
    "core-evaluator": "evaluate",
    "core-verifier": "verify",
    "core-validator": "validate",
    "core-issuer": "sign",
}
"""Class → adapter command."""

NO_PROTOCOL_VERSION = "adapter does not declare protocolVersion; treated as 0"
CLASS_NOT_SUPPORTED = "class not supported"

RefKey = tuple[str, str, str]
"""An ArtifactRef as (id, digest algorithm, digest value)."""


@dataclass(frozen=True)
class Case:
    """A case of the generated suite, as the runner needs it."""

    id: str
    cls: str
    status: str
    path: Path
    document: Mapping[str, Any]

    @property
    def section(self) -> str:
        """The first ``specRefs`` section, cited in failure messages."""
        return str(self.document["specRefs"][0]["section"])

    @property
    def issue(self) -> str | None:
        """The specification issue of a disputed case."""
        value = self.document.get("issue")
        return value if isinstance(value, str) else None

    @property
    def replaced_by(self) -> str | None:
        """The replacing case of a withdrawn case."""
        value = self.document.get("replacedBy")
        return value if isinstance(value, str) else None

    @property
    def inputs(self) -> Mapping[str, Any]:
        """The adapter inputs."""
        inputs: Mapping[str, Any] = self.document["inputs"]
        return inputs

    @property
    def expected(self) -> Mapping[str, Any]:
        """The expected result."""
        expected: Mapping[str, Any] = self.document["expected"]
        return expected

    @property
    def command(self) -> str:
        """The adapter command of the case's class."""
        return COMMANDS[self.cls]


def load_cases(suite: Path) -> list[Case]:
    """Every case of the (checked, generated) suite ``suite``, sorted by id."""
    case_dirs, _findings = find_cases(suite)
    cases = []
    for case_dir in case_dirs:
        document = json.loads((case_dir.path / CASE_FILE).read_bytes())
        cases.append(
            Case(document["id"], document["class"], document["status"], case_dir.path, document)
        )
    return sorted(cases, key=lambda case: case.id)


def ref_key(value: Mapping[str, Any]) -> RefKey:
    """The key of an ArtifactRef."""
    return (value["id"], value["digest"]["algorithm"], value["digest"]["value"])


def describe_ref(key: RefKey) -> str:
    """An ArtifactRef in messages: ``<id> (<algorithm>:<value>)``."""
    return f"{key[0]} ({key[1]}:{key[2]})"


@dataclass(frozen=True)
class AdapterInfo:
    """The adapter's ``info`` result, checked."""

    result: JsonResult
    protocol_version: int
    classes: frozenset[str]
    supported_definitions: frozenset[RefKey]
    generic_support: str
    warnings: tuple[str, ...]
    unknown_members: tuple[str, ...]

    @property
    def name(self) -> str:
        """The adapter's name."""
        return str(self.document["name"])

    @property
    def version(self) -> str:
        """The adapter's version."""
        return str(self.document["version"])

    @property
    def document(self) -> Mapping[str, Any]:
        """The plain ``info`` object."""
        document: Mapping[str, Any] = self.result.value  # type: ignore[assignment]
        return document


class InfoError(Exception):
    """``info`` is unusable or declares an incompatible protocol version (exit 2, AC-14/AC-15)."""


def read_info(result: JsonResult, extra_warnings: Sequence[str] = ()) -> AdapterInfo:
    """Check the ``info`` result (AC-12 to AC-16); raise ``InfoError`` if it is unusable."""
    value = result.value
    try:
        check_schema(INFO_SCHEMA, value, "info")
    except HarnessFailure as failure:
        raise InfoError(f"info is invalid: {failure.reason}") from None
    assert isinstance(value, dict)  # noqa: S101 - guaranteed by the schema
    warnings: list[str] = []
    declared = value.get("protocolVersion")
    if declared is None:
        version = 0
        warnings.append(NO_PROTOCOL_VERSION)
    elif type(declared) is not int:
        raise InfoError(f"info is invalid: protocolVersion must be an integer; got {declared}")
    elif declared > PROTOCOL_VERSION:
        raise InfoError(
            f"adapter declares protocolVersion {declared}; this runner supports protocol "
            f"versions 0 to {PROTOCOL_VERSION}"
        )
    else:
        version = declared
    if value["specVersion"] != SPEC_VERSION:
        warnings.append(
            f"info.specVersion is {json.dumps(value['specVersion'])}; the suite tracks "
            f"{SPEC_VERSION}"
        )
    classes = set()
    for name in value["classes"]:
        if name in CLASSES:
            classes.add(name)
        else:
            warnings.append(f"info.classes: unknown class {json.dumps(name)} is ignored")
    warnings.extend(f"info: {warning}" for warning in result.warnings)
    warnings.extend(extra_warnings)
    return AdapterInfo(
        result=result,
        protocol_version=version,
        classes=frozenset(classes),
        supported_definitions=frozenset(ref_key(ref) for ref in value["supportedDefinitions"]),
        generic_support=value["genericSupport"],
        warnings=tuple(warnings),
        unknown_members=unknown_members(value, INFO_SHAPE),
    )


def definition_skip(case: Case, info: AdapterInfo) -> str | None:
    """The skip reason "definition support: …" of an evaluator case, or ``None`` (AC-21, AC-22).

    A definition in ``requiresDomainSupport`` must be in ``info.supportedDefinitions`` (same id
    and digest, EC-8); any other definition in ``inputs.supportedDefinitions`` must be listed
    there too, or the adapter must report ``genericSupport: "case-declared"``.
    """
    if case.cls != "core-evaluator":
        return None
    domain = [ref_key(ref) for ref in case.document.get("requiresDomainSupport", [])]
    declared = [ref_key(ref) for ref in case.inputs.get("supportedDefinitions", [])]
    missing = [key for key in domain if key not in info.supported_definitions]
    if info.generic_support != "case-declared":
        missing.extend(
            key for key in declared if key not in domain and key not in info.supported_definitions
        )
    if not missing:
        return None
    unique = sorted(set(missing))
    return "definition support: missing " + ", ".join(describe_ref(key) for key in unique)


@dataclass(frozen=True)
class Plan:
    """What happens with one selected case: run it, or why not."""

    case: Case
    skip_reason: str | None
    """``None`` for a case that runs; a reason for a skipped one."""

    @property
    def runs(self) -> bool:
        """Whether the adapter is called for the case."""
        return self.case.status != "withdrawn" and self.skip_reason is None


class SelectionError(Exception):
    """``--class`` or ``--case`` names something unknown (exit 2, AC-18)."""


def select(cases: Sequence[Case], classes: Sequence[str], ids: Sequence[str]) -> list[Case]:
    """The cases chosen by ``--class`` and ``--case`` (all if both are empty)."""
    unknown_classes = sorted(set(classes) - set(CLASSES))
    if unknown_classes:
        raise SelectionError(f"unknown class: {', '.join(unknown_classes)}")
    unknown_ids = sorted(set(ids) - {case.id for case in cases})
    if unknown_ids:
        raise SelectionError(f"no such case: {', '.join(unknown_ids)}")
    return [
        case
        for case in cases
        if (not classes or case.cls in classes) and (not ids or case.id in ids)
    ]


def plan(cases: Sequence[Case], info: AdapterInfo) -> list[Plan]:
    """Decide for every selected case whether it runs (AC-17, AC-20 to AC-22)."""
    plans = []
    for case in cases:
        reason = None
        if case.status != "withdrawn":
            if case.cls not in info.classes:
                reason = CLASS_NOT_SUPPORTED
            else:
                reason = definition_skip(case, info)
        plans.append(Plan(case, reason))
    return plans
