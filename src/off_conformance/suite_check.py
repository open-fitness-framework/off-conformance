"""``off-conformance check``: validate the suite itself (docs/case-format.md, "Check").

Walks ``cases/<class>/<id>/``, regenerates every case from its sources in a temporary directory
(PROJ-4, docs/generator.md), compares the working tree with it, applies the layout rules, the
rules of every case and the suite-wide rules (duplicate ids, ``replacedBy`` targets) to the
regenerated cases, and returns every finding sorted.
"""

import base64
import binascii
import json
import os
import re
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from off_conformance.case_rules import CASE_FILE, CaseDir, LoadedCase, check_case, load_case
from off_conformance.examples import EXAMPLES_DIR, VENDOR_DIR, is_published_key
from off_conformance.findings import Finding, pointer, quote, sorted_findings
from off_conformance.generator import CaseBuild, Kind, build_case, stale_files
from off_conformance.inventory import (
    INVENTORY,
    case_statement_findings,
    inventory_findings,
    named_statements,
)
from off_conformance.layout import CLASSES, UnknownCaseError, find_cases, select_cases
from off_conformance.manifest import is_key_path, is_signed_path
from off_conformance.placeholders import is_private_key_placeholder
from off_conformance.spec_text import SPEC_TEXT

__all__ = ["CLASSES", "CheckResult", "UnknownCaseError", "check_format", "check_suite"]

MAX_SCAN_BYTES = 4 * 1024 * 1024
"""Files are scanned for JWS and private JWKs up to this size."""
_JWS = re.compile(
    rb"(?<![A-Za-z0-9_.-])([A-Za-z0-9_-]{2,})\.[A-Za-z0-9_-]*\.[A-Za-z0-9_-]*(?![A-Za-z0-9_-])"
)
_RAW_JWK = re.compile(rb'"kty"\s*:')
_RAW_D = re.compile(rb'"d"\s*:')


@dataclass(frozen=True)
class CheckResult:
    """The outcome of ``check``: sorted findings and the number of checked cases per class."""

    findings: tuple[Finding, ...]
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        """The number of checked cases."""
        return sum(self.counts.values())


def _suite_findings(loaded: LoadedCase, every: Sequence[LoadedCase]) -> Iterator[Finding]:
    """Duplicate ids and ``replacedBy`` targets (AC-16, AC-21)."""
    case = loaded.case
    ident = loaded.member("id")
    if isinstance(ident, str):
        for other in every:
            if other is not loaded and other.member("id") == ident:
                yield case.finding(
                    CASE_FILE,
                    "/id",
                    "id-duplicate",
                    f"id {quote(ident)} is also used by {other.case.file(CASE_FILE)}",
                )
    target = loaded.member("replacedBy")
    if not isinstance(target, str):
        return
    if target == ident:
        yield case.finding(
            CASE_FILE, "/replacedBy", "replaced-by-target", "replacedBy names the case itself"
        )
        return
    targets = [other for other in every if other.member("id") == target]
    if not targets:
        yield case.finding(
            CASE_FILE,
            "/replacedBy",
            "replaced-by-target",
            f"replacedBy names {quote(target)}, which is not a case of the suite",
        )
        return
    cls = loaded.member("class")
    if not isinstance(cls, str):
        cls = case.class_dir
    for other in targets:
        other_cls = other.member("class")
        if not isinstance(other_cls, str):
            other_cls = other.case.class_dir
        if other_cls != cls:
            yield case.finding(
                CASE_FILE,
                "/replacedBy",
                "replaced-by-target",
                f"replacedBy names {quote(target)} of class {quote(other_cls)}, "
                f"not of class {quote(cls)}",
            )


def _statement_findings(
    suite: Path, every: Sequence[LoadedCase], chosen: set[str], selected: bool
) -> list[Finding]:
    """The inventory rules and the ``statements`` rules of the chosen cases (PROJ-12 AC-3 to
    AC-7). They apply when the suite has an inventory, a vendored spec text or a case with
    ``statements``; findings about the inventory itself are reported only for the whole suite."""
    applies = (
        suite.joinpath(*INVENTORY).exists()
        or suite.joinpath(*SPEC_TEXT).exists()
        or any(item.member("statements") is not None for item in every)
    )
    if not applies:
        return []
    named = named_statements([item.document for item in every])
    inventory, findings = inventory_findings(suite, named)
    reported = [] if selected else findings
    if inventory is None:
        return reported
    for item in every:
        if item.case.name not in chosen or item.document is None:
            continue
        case = item.case

        def finding(at: str, rule: str, message: str, case: CaseDir = case) -> Finding:
            return case.finding(CASE_FILE, at, rule, message)

        reported.extend(case_statement_findings(item.document, inventory, finding))
    return reported


def check_format(suite: Path, selected: Sequence[str] = ()) -> CheckResult:
    """Apply the PROJ-3 rules to the case directories of ``suite`` as they are on disk.

    With ``selected``, only those case directories are reported; suite-wide rules still consider
    every case. Raises ``UnknownCaseError`` if a selected case directory does not exist.
    """
    case_dirs, layout_findings = find_cases(suite)
    chosen = {case.name for case in select_cases(case_dirs, selected)}
    loaded = [load_case(case) for case in case_dirs]
    checked = [item for item in loaded if item.case.name in chosen]
    findings: list[Finding] = [] if selected else list(layout_findings)
    for item in checked:
        findings.extend(check_case(item))
        findings.extend(_suite_findings(item, loaded))
    findings.extend(_statement_findings(suite, loaded, chosen, bool(selected)))
    counts = dict.fromkeys(CLASSES, 0)
    for item in checked:
        counts[item.case.class_dir] += 1
    return CheckResult(sorted_findings(findings), counts)


def _compare(build: CaseBuild) -> Iterator[Finding]:
    """Committed outputs must equal the regenerated bytes; git-ignored ones if present (AC-28)."""
    case = build.case
    advice = "run off-conformance generate"
    for file in build.files:
        target = case.path / file.path
        exists = target.is_file()
        if not exists:
            if file.kind is Kind.COMMITTED:
                yield case.finding(
                    file.path, "", "generated-missing", f"{file.path} does not exist; {advice}"
                )
            continue
        try:
            same = target.read_bytes() == file.data
        except OSError as error:
            yield case.finding(file.path, "", "unreadable", f"cannot read: {error.strerror}")
            continue
        if not same:
            yield case.finding(
                file.path,
                "",
                "generated-differs",
                f"{file.path} differs from the bytes regenerated from the sources; {advice}",
            )
    for path in stale_files(case.path, (file.path for file in build.files)):
        yield case.finding(
            path,
            "",
            "stale-file",
            f"{path} is neither under src/ nor an output of src/manifest.json; "
            "off-conformance generate removes it",
        )


def _decodes_to_object(segment: bytes) -> bool:
    try:
        decoded = base64.urlsafe_b64decode(segment + b"=" * (-len(segment) % 4))
        value = json.loads(decoded)
    except (binascii.Error, ValueError):
        return False
    return isinstance(value, dict)


def _private_jwk_pointer(value: object, tokens: list[str | int]) -> str | None:
    if isinstance(value, dict):
        if "kty" in value and "d" in value and not is_private_key_placeholder(value["d"]):
            return pointer(tokens)
        items: list[tuple[str | int, object]] = list(value.items())
    elif isinstance(value, list):
        items = list(enumerate(value))
    else:
        return None
    for token, item in items:
        found = _private_jwk_pointer(item, [*tokens, token])
        if found is not None:
            return found
    return None


def _scan(case_id: str, file: str, data: bytes) -> Iterator[Finding]:
    """A JWS compact serialization or a JWK with ``d`` in ``data`` (AC-30)."""
    if any(_decodes_to_object(match.group(1)) for match in _JWS.finditer(data)):
        yield Finding(
            case_id,
            file,
            "",
            "committed-jws",
            "contains a JWS compact serialization; JWS are generated and git-ignored, "
            "never committed",
        )
    try:
        at = _private_jwk_pointer(json.loads(data), [])
    except ValueError:
        at = "" if _RAW_JWK.search(data) and _RAW_D.search(data) else None
    if at is not None:
        yield Finding(
            case_id,
            file,
            at,
            "committed-private-jwk",
            "contains a JWK with a private member d; private keys are generated as "
            "keys/TEST-ONLY-<name>.private.jwk.json and git-ignored, never committed",
        )


def _walk_files(directory: Path) -> Iterator[str]:
    for root, dirs, files in os.walk(directory):
        dirs.sort()
        prefix = Path(root).relative_to(directory).as_posix()
        for name in sorted(files):
            yield name if prefix == "." else f"{prefix}/{name}"


def _read_for_scan(path: Path) -> bytes | None:
    try:
        with path.open("rb") as stream:
            return stream.read(MAX_SCAN_BYTES)
    except OSError:
        return None


def _guard(suite: Path, builds: Sequence[CaseBuild], fixtures: bool) -> Iterator[Finding]:
    """Committed (not git-ignored) files must not contain JWS or private JWKs (AC-30)."""
    for build in builds:
        copies = {
            file.path for file in build.files if file.kind in (Kind.FIXTURE_COPY, Kind.EXAMPLE_COPY)
        }
        for path in _walk_files(build.case.path):
            if is_signed_path(path) or is_key_path(path) or path in copies:
                continue
            data = _read_for_scan(build.case.path / path)
            if data is not None:
                yield from _scan(build.case.name, build.case.file(path), data)
    if fixtures and (suite / "fixtures").is_dir():
        for path in _walk_files(suite / "fixtures"):
            data = _read_for_scan(suite / "fixtures" / path)
            if data is not None:
                yield from _scan("fixtures", f"fixtures/{path}", data)
    if fixtures:
        yield from _guard_vendor(suite)


def _guard_vendor(suite: Path) -> Iterator[Finding]:
    """The vendored folder may hold the published TEST-ONLY keys of the examples, nothing else
    with a private member, and no JWS (PROJ-11 AC-4)."""
    vendor = suite.joinpath(*VENDOR_DIR)
    if not vendor.is_dir():
        return
    examples_prefix = "/".join(EXAMPLES_DIR[len(VENDOR_DIR) :]) + "/"
    base = "/".join(VENDOR_DIR)
    for path in _walk_files(vendor):
        data = _read_for_scan(vendor / path)
        if data is None:  # pragma: no cover - a file that cannot be opened is skipped
            continue
        published = path.startswith(examples_prefix) and is_published_key(
            path[len(examples_prefix) :]
        )
        for finding in _scan(VENDOR_DIR[0], f"{base}/{path}", data):
            if not (published and finding.rule == "committed-private-jwk"):
                yield finding


def _materialize(root: Path, build: CaseBuild) -> CaseDir:
    case = build.case
    target = root / case.rel
    for file in build.files:
        path = target / file.path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(file.data)
    return CaseDir(case.class_dir, case.name, target)


def check_suite(suite: Path, selected: Sequence[str] = ()) -> CheckResult:
    """Check the suite in ``suite``; with ``selected``, only those case directories.

    Regenerates every case in a temporary directory (nothing is written to ``suite``), reports
    generator errors, differences between the working tree and the regenerated files, stale
    files and committed JWS or private JWKs, and applies the PROJ-3 rules to the regenerated
    cases (PROJ-4 AC-27 to AC-31). Raises ``UnknownCaseError`` if a selected case directory
    does not exist.
    """
    case_dirs, layout_findings = find_cases(suite)
    chosen = {case.name for case in select_cases(case_dirs, selected)}
    findings: list[Finding] = [] if selected else list(layout_findings)
    builds = [build_case(suite, case) for case in case_dirs]
    reported = [build for build in builds if build.case.name in chosen]
    with tempfile.TemporaryDirectory(prefix="off-conformance-check-") as temporary:
        root = Path(temporary)
        loaded: list[tuple[LoadedCase, CaseBuild]] = [
            (load_case(_materialize(root, build)) if build.ok else load_case(build.case), build)
            for build in builds
        ]
        every = [item for item, _build in loaded]
        for item, build in loaded:
            if build.case.name not in chosen:
                continue
            if not build.ok:
                findings.extend(build.errors)
                continue
            findings.extend(_compare(build))
            findings.extend(check_case(item))
            findings.extend(_suite_findings(item, every))
        findings.extend(_statement_findings(suite, every, chosen, bool(selected)))
    findings.extend(_guard(suite, reported, fixtures=not selected))
    counts = dict.fromkeys(CLASSES, 0)
    for build in reported:
        counts[build.case.class_dir] += 1
    return CheckResult(sorted_findings(findings), counts)
