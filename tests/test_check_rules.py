"""One invalid example per rule of ``off-conformance check`` (PROJ-3 AC-12 to AC-37, AC-39).

Every example starts from the valid example suite, breaks one thing and expects the finding.
The last test makes sure that every rule of ``RULES`` has at least one example here.
"""

import json
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from helpers import CASES, REQUIRES_SYMLINKS, SYMLINKS, Json, Suite, posix_only, ref
from off_conformance.findings import GENERATOR_RULES, RULES

EV, VE, VA, IS = "core-evaluator", "core-verifier", "core-validator", "core-issuer"


def edit(
    cls: str, change: Callable[[Json], object], file: str = "case.json"
) -> Callable[[Suite], None]:
    """A mutation that loads a JSON file of the example case, changes it and saves it."""

    def mutate(suite: Suite) -> None:
        document = suite.load(cls, file)
        change(document)
        suite.save(cls, document, file)

    return mutate


def raw(cls: str, data: bytes, file: str = "case.json") -> Callable[[Suite], None]:
    """A mutation that replaces a file of the example case with raw bytes."""
    return lambda suite: suite.write(cls, file, data)


def setitem(path: list[str | int], value: object) -> Callable[[Json], None]:
    def change(document: Json) -> None:
        target = document
        for token in path[:-1]:
            target = target[token]
        target[path[-1]] = value

    return change


def delitem(path: list[str | int]) -> Callable[[Json], None]:
    def change(document: Json) -> None:
        target = document
        for token in path[:-1]:
            target = target[token]
        del target[path[-1]]

    return change


def index_path(position: int, value: str, cls: str = VE) -> Callable[[Suite], None]:
    return edit(cls, setitem(["artifacts", position, "path"], value), "artifacts.json")


ZERO = "0" * 64


@dataclass(frozen=True)
class Example:
    name: str
    rule: str
    mutate: Callable[[Suite], None]
    pointer: str | None = None
    file: str | None = None


def _stray_class_dir(suite: Suite) -> None:
    (suite.root / "cases" / "core-unknown").mkdir()


def _file_in_cases(suite: Suite) -> None:
    (suite.root / "cases" / "README.md").write_text("notes\n")


def _stray_file(suite: Suite) -> None:
    (suite.root / "cases" / VE / "notes.txt").write_text("notes\n")


def _empty_case_dir(suite: Suite) -> None:
    (suite.root / "cases" / VE / "verifier-empty-001").mkdir()


def _case_json_letter_case(suite: Suite) -> None:
    path = suite.path(VE)
    path.rename(path.with_name("Case.json"))


def _case_json_directory(suite: Suite) -> None:
    path = suite.path(VE)
    path.unlink()
    path.mkdir()


def _case_json_outside(suite: Suite) -> None:
    outside = suite.root / "outside.json"
    shutil.copy(suite.path(VE), outside)
    suite.path(VE).unlink()
    suite.path(VE).symlink_to(outside)


def _duplicate_id(suite: Suite) -> None:
    shutil.copytree(suite.case_dir(VE), suite.root / "cases" / VA / CASES[VE])


def _withdrawn(document: Json, **members: object) -> None:
    document["status"] = "withdrawn"
    document["withdrawnReason"] = "Replaced by a corrected case."
    document.update(members)


def _replaced_by_other_class(suite: Suite) -> None:
    edit(VE, lambda d: _withdrawn(d, replacedBy=CASES[EV]))(suite)


def _replaced_by_self(suite: Suite) -> None:
    edit(VE, lambda d: _withdrawn(d, replacedBy=CASES[VE]))(suite)


def _replaced_by_missing(suite: Suite) -> None:
    edit(VE, lambda d: _withdrawn(d, replacedBy="verifier-missing-001"))(suite)


def _domain_support_in_verifier(document: Json) -> None:
    document["requiresDomainSupport"] = [document["inputs"]["trustPolicy"]]


def _domain_support_unsupported(document: Json) -> None:
    del document["inputs"]["supportedDefinitions"]


def _domain_support_unindexed(document: Json) -> None:
    for entry in (
        document["requiresDomainSupport"][0],
        document["inputs"]["supportedDefinitions"][0],
    ):
        entry["digest"]["value"] = ZERO


def _index_symlink_outside(suite: Suite) -> None:
    outside = suite.root / "outside-index.json"
    shutil.copy(suite.path(VE, "artifacts.json"), outside)
    suite.path(VE, "artifacts.json").unlink()
    suite.path(VE, "artifacts.json").symlink_to(outside)


def _entry_symlink_outside(suite: Suite) -> None:
    outside = suite.root / "secret.json"
    outside.write_bytes(suite.path(VE, "trust-policy.json").read_bytes())
    suite.path(VE, "trust-policy.json").unlink()
    suite.path(VE, "trust-policy.json").symlink_to(outside)


def _entry_directory(suite: Suite) -> None:
    path = suite.path(VE, "trust-policy.json")
    path.unlink()
    path.mkdir()


def _entry_below_file(suite: Suite) -> None:
    index_path(1, "trust-policy.json/inner.json")(suite)


def _duplicate_entry(document: Json) -> None:
    document["artifacts"].append(dict(document["artifacts"][1]))


def _changed_file(suite: Suite) -> None:
    suite.write(VE, "trust-policy.json", b'{"changed": true}\n')


def _index_missing(suite: Suite) -> None:
    suite.path(VE, "artifacts.json").unlink()


def _evaluator_completed_without_results(document: Json) -> None:
    del document["expected"]["requirementResults"]


def _duplicate_requirement(document: Json) -> None:
    results = document["expected"]["requirementResults"]
    results.append(json.loads(json.dumps(results[0])))


def _validator_entry_conflict(document: Json) -> None:
    errors = document["expected"]["errors"]
    errors["mustNotInclude"] = [dict(errors["mustInclude"][0])]


def _evaluator_error_with_result(document: Json) -> None:
    document["expected"].update(
        evaluationStatus="error", result="FIT", errors={"mustInclude": ["INVALID_REQUEST"]}
    )


def _evaluator_error_without_errors(document: Json) -> None:
    document["expected"].update(evaluationStatus="error", result=None)
    del document["expected"]["errors"]


def _evaluator_error_empty_errors(document: Json) -> None:
    document["expected"].update(evaluationStatus="error", result=None)


def _second_index(suite: Suite) -> None:
    data = suite.path(VE, "artifacts.json").read_bytes()
    suite.write(VE, "index/other.json", data)
    edit(VE, setitem(["inputs", "artifacts"], "index/other.json"))(suite)


def _unreadable(suite: Suite) -> None:
    suite.path(VE).chmod(0)


def _unreadable_class_dir(suite: Suite) -> None:
    (suite.root / "cases" / VA).chmod(0)


def _unreadable_entry_dir(suite: Suite) -> None:
    suite.write(VE, "sub/file.json", b"{}")
    index_path(1, "sub/file.json")(suite)
    suite.path(VE, "sub").chmod(0)


def _deep(depth: int) -> bytes:
    return b'{"x":' + b"[" * (depth - 1) + b"]" * (depth - 1) + b"}"


EXAMPLES = [
    # Strict JSON and limits (AC-12, AC-13)
    Example("bom", "json-bom", raw(VE, b'\xef\xbb\xbf{"id": "x"}')),
    Example(
        "bom-index",
        "json-bom",
        raw(VE, b'\xef\xbb\xbf{"artifacts": []}', "artifacts.json"),
        file="artifacts.json",
    ),
    Example("invalid-utf8", "json-utf8", raw(VE, b'{"id": "\xff"}')),
    Example("syntax", "json-syntax", raw(VE, b'{"id": }')),
    Example("duplicate-member", "json-duplicate-member", raw(VE, b'{"id": "a", "id": "b"}'), "/id"),
    Example(
        "duplicate-member-index",
        "json-duplicate-member",
        raw(VE, b'{"artifacts": [], "artifacts": []}', "artifacts.json"),
        "/artifacts",
        "artifacts.json",
    ),
    Example("nan", "json-non-finite", raw(VE, b'{"a": [NaN]}'), "/a/0"),
    Example("infinity", "json-non-finite", raw(VE, b'{"a": -Infinity}'), "/a"),
    Example("lone-surrogate", "json-lone-surrogate", raw(VE, b'{"a": "\\ud800"}'), "/a"),
    Example("top-level-array", "json-top-level", raw(VE, b"[]")),
    Example(
        "top-level-index",
        "json-top-level",
        raw(VE, b'"x"', "artifacts.json"),
        file="artifacts.json",
    ),
    Example("size", "limit-size", raw(VE, b"{" + b" " * (256 * 1024) + b"}")),
    Example("depth", "limit-depth", raw(VE, _deep(17))),
    Example(
        "depth-index", "limit-depth", raw(VE, _deep(17), "artifacts.json"), file="artifacts.json"
    ),
    Example("string", "limit-string", raw(VE, b'{"a": "' + b"x" * 8193 + b'"}'), "/a"),
    Example("member-name", "limit-string", raw(VE, b'{"' + b"x" * 8193 + b'": 1}')),
    Example("number", "limit-number", raw(VE, b'{"a": ' + b"1" * 41 + b"}"), "/a"),
    Example("number-float", "limit-number", raw(VE, b'{"a": 1.' + b"0" * 40 + b"}"), "/a"),
    # Layout (AC-15, EC-1, EC-2)
    Example("unknown-class-dir", "layout-class-directory", _stray_class_dir),
    Example("file-in-cases", "layout-class-directory", _file_in_cases),
    Example("stray-file", "layout-stray-file", _stray_file),
    Example("missing-case-json", "layout-missing-case-json", _empty_case_dir),
    Example("case-json-letter-case", "layout-missing-case-json", _case_json_letter_case),
    Example("case-json-directory", "layout-missing-case-json", _case_json_directory),
    Example("case-json-outside", "layout-outside", _case_json_outside),
    # Metadata (AC-14 to AC-21)
    Example("unknown-top", "unknown-member", edit(VE, setitem(["comment"], "x")), "/comment"),
    Example(
        "unknown-nested",
        "unknown-member",
        edit(EV, setitem(["expected", "requirementResults", 0, "note"], "x")),
        "/expected/requirementResults/0/note",
    ),
    Example(
        "unknown-spec-ref",
        "unknown-member",
        edit(VE, setitem(["specRefs", 0, "x"], 1)),
        "/specRefs/0/x",
    ),
    Example(
        "unknown-index",
        "unknown-member",
        edit(VE, setitem(["artifacts", 0, "size"], 3), "artifacts.json"),
        "/artifacts/0/size",
        "artifacts.json",
    ),
    Example("missing-title", "missing-member", edit(VE, delitem(["title"])), ""),
    Example("title-type", "type", edit(VE, setitem(["description"], 5)), "/description"),
    Example("issuer-empty-kid", "value", edit(IS, setitem(["inputs", "kid"], "")), "/inputs/kid"),
    Example(
        "relative-report",
        "absolute-uri",
        edit(
            EV,
            setitem(
                ["expected", "requirementResults", 0, "excludedTrace", 0, "report"], "reports/1"
            ),
        ),
        "/expected/requirementResults/0/excludedTrace/0/report",
    ),
    Example(
        "pointer",
        "json-pointer",
        edit(VA, setitem(["expected", "errors", "mustInclude", 0, "pointer"], "unexpected")),
        "/expected/errors/mustInclude/0/pointer",
    ),
    Example("id-pattern", "id-pattern", edit(VE, setitem(["id"], "Verifier_Expired-1")), "/id"),
    Example("id-no-topic", "id-pattern", edit(VE, setitem(["id"], "verifier-001")), "/id"),
    Example(
        "id-prefix",
        "id-class-prefix",
        edit(VE, setitem(["id"], "issuer-expired-report-001")),
        "/id",
    ),
    Example("id-directory", "id-directory", edit(VE, setitem(["id"], "verifier-other-001")), "/id"),
    Example("id-duplicate", "id-duplicate", _duplicate_id, "/id"),
    Example("title-empty", "title", edit(VE, setitem(["title"], "")), "/title"),
    Example("title-long", "title", edit(VE, setitem(["title"], "x" * 201)), "/title"),
    Example("class-value", "class-value", edit(VE, setitem(["class"], "core-other")), "/class"),
    Example("class-directory", "class-directory", edit(VE, setitem(["class"], VA)), "/class"),
    Example("spec-refs-empty", "spec-refs", edit(VE, setitem(["specRefs"], [])), "/specRefs"),
    Example(
        "spec-ref-section",
        "spec-ref-section",
        edit(VE, setitem(["specRefs", 0, "section"], "§8.1")),
        "/specRefs/0/section",
    ),
    Example(
        "spec-ref-leading-zero",
        "spec-ref-section",
        edit(VE, setitem(["specRefs", 0, "section"], "08.1")),
        "/specRefs/0/section",
    ),
    Example(
        "spec-ref-row",
        "spec-ref-row",
        edit(VE, setitem(["specRefs", 0, "row"], "Expired")),
        "/specRefs/0/section",
    ),
    Example(
        "extensions",
        "extensions-core",
        edit(VE, setitem(["extensions"], ["https://example.org/ext"])),
        "/extensions",
    ),
    Example("status-value", "status-value", edit(VE, setitem(["status"], "draft")), "/status"),
    Example(
        "disputed-without-issue", "status-issue", edit(VE, setitem(["status"], "disputed")), ""
    ),
    Example(
        "disputed-bad-issue",
        "status-issue",
        edit(
            VE,
            lambda d: d.update(status="disputed", issue="https://github.com/other/repo/issues/1"),
        ),
        "/issue",
    ),
    Example(
        "active-with-issue",
        "status-issue",
        edit(
            VE,
            setitem(
                ["issue"], "https://github.com/open-fitness-framework/off-specification/issues/7"
            ),
        ),
        "/issue",
    ),
    Example(
        "withdrawn-without-reason",
        "status-withdrawn-reason",
        edit(VE, setitem(["status"], "withdrawn")),
        "",
    ),
    Example(
        "active-with-reason",
        "status-withdrawn-reason",
        edit(VE, setitem(["withdrawnReason"], "x")),
        "/withdrawnReason",
    ),
    Example(
        "active-with-replaced-by",
        "status-replaced-by",
        edit(VE, setitem(["replacedBy"], "verifier-other-001")),
        "/replacedBy",
    ),
    Example("replaced-by-missing", "replaced-by-target", _replaced_by_missing, "/replacedBy"),
    Example("replaced-by-self", "replaced-by-target", _replaced_by_self, "/replacedBy"),
    Example(
        "replaced-by-other-class", "replaced-by-target", _replaced_by_other_class, "/replacedBy"
    ),
    Example(
        "domain-support-class",
        "domain-support-class",
        edit(VE, _domain_support_in_verifier),
        "/requiresDomainSupport",
    ),
    Example(
        "domain-support-unsupported",
        "domain-support-unsupported",
        edit(EV, _domain_support_unsupported),
        "/requiresDomainSupport/0",
    ),
    Example(
        "domain-support-unindexed",
        "artifact-ref-unresolved",
        edit(EV, _domain_support_unindexed),
        "/requiresDomainSupport/0",
    ),
    # Inputs and index (AC-22 to AC-30)
    Example("inputs-type", "inputs", edit(VE, setitem(["inputs"], [])), "/inputs"),
    Example("missing-input", "inputs", edit(VE, delitem(["inputs", "trustPolicy"])), "/inputs"),
    Example(
        "input-of-other-class",
        "unknown-member",
        edit(VE, setitem(["inputs", "request"], {"id": "x"})),
        "/inputs/request",
    ),
    Example(
        "validator-type",
        "validator-type",
        edit(VA, setitem(["inputs", "type"], "Profile")),
        "/inputs/type",
    ),
    Example(
        "artifact-ref-type",
        "artifact-ref",
        edit(VE, setitem(["inputs", "report"], "https://validator.example/r")),
        "/inputs/report",
    ),
    Example(
        "artifact-ref-relative-id",
        "absolute-uri",
        edit(VE, setitem(["inputs", "report", "id"], "reports/1")),
        "/inputs/report/id",
    ),
    Example(
        "digest-algorithm",
        "digest",
        edit(VE, setitem(["inputs", "report", "digest", "algorithm"], "sha-512")),
        "/inputs/report/digest/algorithm",
    ),
    Example(
        "digest-upper-case",
        "digest",
        edit(VE, setitem(["artifacts", 0, "digest", "value"], "A" * 64), "artifacts.json"),
        "/artifacts/0/digest/value",
        "artifacts.json",
    ),
    Example(
        "digest-short",
        "digest",
        edit(VE, setitem(["artifacts", 0, "digest", "value"], "ab"), "artifacts.json"),
        "/artifacts/0/digest/value",
        "artifacts.json",
    ),
    Example(
        "index-member",
        "unknown-member",
        edit(VE, setitem(["version"], 1), "artifacts.json"),
        "/version",
        "artifacts.json",
    ),
    Example(
        "index-relative-id",
        "index-id",
        edit(VE, setitem(["artifacts", 0, "id"], "report"), "artifacts.json"),
        "/artifacts/0/id",
        "artifacts.json",
    ),
    Example(
        "index-path-absolute",
        "index-path",
        index_path(1, "/etc/hostname"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-dotdot",
        "index-path",
        index_path(1, "../verifier/trust-policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-dot",
        "index-path",
        index_path(1, "./trust-policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-empty-segment",
        "index-path",
        index_path(1, "a//trust-policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-empty", "index-path", index_path(1, ""), "/artifacts/1/path", "artifacts.json"
    ),
    Example(
        "index-path-backslash",
        "index-path",
        index_path(1, "sub\\trust-policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-drive",
        "index-path",
        index_path(1, "C:/trust-policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-control",
        "index-path",
        index_path(1, "trust\x00policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-path-symlink",
        "index-path",
        _entry_symlink_outside,
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "index-location-dotdot",
        "index-location",
        edit(VE, setitem(["inputs", "artifacts"], "../artifacts.json")),
        "/inputs/artifacts",
    ),
    Example(
        "index-location-symlink", "index-location", _index_symlink_outside, "", "artifacts.json"
    ),
    Example("index-missing", "index-missing", _index_missing, "", "artifacts.json"),
    Example(
        "index-missing-explicit",
        "index-missing",
        edit(VE, setitem(["inputs", "artifacts"], "index.json")),
        "/inputs/artifacts",
    ),
    Example(
        "index-letter-case",
        "index-file-case",
        edit(VE, setitem(["inputs", "artifacts"], "Artifacts.json")),
        "/inputs/artifacts",
    ),
    Example(
        "entry-missing",
        "index-file-missing",
        index_path(1, "nope.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "entry-directory",
        "index-file-missing",
        _entry_directory,
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "entry-below-file",
        "index-file-missing",
        _entry_below_file,
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "entry-letter-case",
        "index-file-case",
        index_path(1, "Trust-Policy.json"),
        "/artifacts/1/path",
        "artifacts.json",
    ),
    Example(
        "digest-mismatch",
        "index-digest-mismatch",
        _changed_file,
        "/artifacts/1/digest/value",
        "artifacts.json",
    ),
    Example(
        "duplicate-entry",
        "index-duplicate-entry",
        edit(VE, _duplicate_entry, "artifacts.json"),
        "/artifacts/2",
        "artifacts.json",
    ),
    Example(
        "unresolved-input",
        "artifact-ref-unresolved",
        edit(VE, setitem(["inputs", "trustPolicy", "digest", "value"], ZERO)),
        "/inputs/trustPolicy",
    ),
    Example(
        "unresolved-list-input",
        "artifact-ref-unresolved",
        edit(
            EV,
            setitem(
                ["inputs", "authorizedTrustPolicies", 0, "id"],
                "https://evaluator.example/policies/other",
            ),
        ),
        "/inputs/authorizedTrustPolicies/0",
    ),
    Example(
        "unresolved-payload",
        "artifact-ref-unresolved",
        edit(IS, setitem(["expected", "payload", "digest", "value"], ZERO)),
        "/expected/payload",
    ),
    # Expectations (AC-31 to AC-37)
    Example(
        "evaluation-status",
        "evaluation-status-value",
        edit(EV, setitem(["expected", "evaluationStatus"], "done")),
        "/expected/evaluationStatus",
    ),
    Example(
        "result",
        "result-value",
        edit(EV, setitem(["expected", "result"], "MAYBE")),
        "/expected/result",
    ),
    Example(
        "completed-null-result",
        "evaluation-coherence",
        edit(EV, setitem(["expected", "result"], None)),
        "/expected/result",
    ),
    Example(
        "completed-with-errors",
        "evaluation-coherence",
        edit(EV, setitem(["expected", "errors", "mustInclude"], ["INVALID_REQUEST"])),
        "/expected/errors/mustInclude",
    ),
    Example(
        "error-with-result",
        "evaluation-coherence",
        edit(EV, _evaluator_error_with_result),
        "/expected/result",
    ),
    Example(
        "error-without-errors",
        "evaluation-coherence",
        edit(EV, _evaluator_error_without_errors),
        "/expected",
    ),
    Example(
        "error-empty-errors",
        "evaluation-coherence",
        edit(EV, _evaluator_error_empty_errors),
        "/expected/errors/mustInclude",
    ),
    Example(
        "completed-without-results",
        "requirement-results-required",
        edit(EV, _evaluator_completed_without_results),
        "/expected",
    ),
    Example(
        "duplicate-requirement",
        "requirement-id-duplicate",
        edit(EV, _duplicate_requirement),
        "/expected/requirementResults/1/id",
    ),
    Example(
        "outcome",
        "outcome-value",
        edit(EV, setitem(["expected", "requirementResults", 0, "outcome"], "OK")),
        "/expected/requirementResults/0/outcome",
    ),
    Example(
        "predicate",
        "predicate-value",
        edit(
            EV,
            setitem(
                ["expected", "requirementResults", 0, "acceptedTrace"],
                [
                    {
                        "report": "https://validator.example/reports/1",
                        "assertion": "a1",
                        "predicate": "MAYBE",
                    }
                ],
            ),
        ),
        "/expected/requirementResults/0/acceptedTrace/0/predicate",
    ),
    Example(
        "accepted-with-reasons",
        "verifier-reasons",
        edit(VE, setitem(["expected", "accepted"], True)),
        "/expected/reasons",
    ),
    Example(
        "rejected-without-reasons",
        "verifier-reasons",
        edit(VE, delitem(["expected", "reasons"])),
        "/expected",
    ),
    Example(
        "valid-with-errors",
        "validator-errors",
        edit(VA, setitem(["expected", "valid"], True)),
        "/expected/errors",
    ),
    Example(
        "invalid-without-errors",
        "validator-errors",
        edit(VA, delitem(["expected", "errors"])),
        "/expected",
    ),
    Example(
        "extension-code",
        "code-unknown",
        edit(VE, setitem(["expected", "reasons", "mustInclude"], ["REVOKED"])),
        "/expected/reasons/mustInclude/0",
    ),
    Example(
        "validator-code",
        "code-unknown",
        edit(VA, setitem(["expected", "errors", "mustInclude", 0, "code"], "BAD")),
        "/expected/errors/mustInclude/0/code",
    ),
    Example(
        "code-conflict",
        "code-set-conflict",
        edit(VE, setitem(["expected", "reasons", "mustNotInclude"], ["INVALID_TIME"])),
        "/expected/reasons/mustNotInclude/0",
    ),
    Example(
        "code-conflict-excluded",
        "code-set-conflict",
        edit(
            EV,
            setitem(
                [
                    "expected",
                    "requirementResults",
                    0,
                    "excludedTrace",
                    0,
                    "reasons",
                    "mustNotInclude",
                ],
                ["EXPIRED"],
            ),
        ),
        "/expected/requirementResults/0/excludedTrace/0/reasons/mustNotInclude/0",
    ),
    Example(
        "entry-conflict",
        "code-set-conflict",
        edit(VA, _validator_entry_conflict),
        "/expected/errors/mustNotInclude/0",
    ),
    Example(
        "unspecified-required-reason",
        "code-unspecified",
        edit(
            EV,
            setitem(
                ["expected", "requirementResults", 0, "reasons", "mustInclude"], ["UNSPECIFIED"]
            ),
        ),
        "/expected/requirementResults/0/reasons/mustInclude/0",
    ),
    Example(
        "unspecified-required-verifier",
        "code-unspecified",
        edit(VE, setitem(["expected", "reasons", "mustInclude"], ["INVALID_TIME", "UNSPECIFIED"])),
        "/expected/reasons/mustInclude/1",
    ),
    Example(
        "unspecified-required-validator",
        "code-unspecified",
        edit(VA, setitem(["expected", "errors", "mustInclude", 0, "code"], "UNSPECIFIED")),
        "/expected/errors/mustInclude/0",
    ),
    Example(
        "protected-header-missing",
        "issuer-protected-header",
        edit(IS, delitem(["expected", "protectedHeader"])),
        "/expected",
    ),
    Example(
        "protected-header-type",
        "issuer-protected-header",
        edit(IS, setitem(["expected", "protectedHeader"], "ES256")),
        "/expected/protectedHeader",
    ),
    Example(
        "payload-missing", "issuer-payload", edit(IS, delitem(["expected", "payload"])), "/expected"
    ),
    Example(
        "payload-not-ref",
        "artifact-ref",
        edit(IS, setitem(["expected", "payload"], {"id": "https://validator.example/x"})),
        "/expected/payload",
    ),
]


def _check_example(tmp_path: Path, example: Example) -> None:
    suite = Suite.create(tmp_path / "suite")
    example.mutate(suite)
    findings = suite.findings()
    matching = [
        finding
        for finding in findings
        if finding.rule == example.rule
        and (example.pointer is None or finding.pointer == example.pointer)
        and (example.file is None or finding.file.endswith("/" + example.file))
    ]
    assert matching, "\n".join(finding.line() for finding in findings)


SYMLINK_EXAMPLES = {"case-json-outside", "index-path-symlink", "index-location-symlink"}
"""Examples that create symbolic links."""


@pytest.mark.parametrize("example", EXAMPLES, ids=[example.name for example in EXAMPLES])
def test_invalid_example_is_a_finding(tmp_path: Path, example: Example) -> None:
    if example.name in SYMLINK_EXAMPLES and not SYMLINKS:
        pytest.skip("creating symbolic links needs Developer Mode or administrator rights")
    _check_example(tmp_path, example)


ROOT_ONLY = pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="permissions do not apply to root"
)

PERMISSION_EXAMPLES = [
    Example("unreadable-case-json", "unreadable", _unreadable, "", "case.json"),
    Example("unreadable-class-dir", "unreadable", _unreadable_class_dir, ""),
    Example(
        "unreadable-entry-dir",
        "unreadable",
        _unreadable_entry_dir,
        "/artifacts/1/path",
        "artifacts.json",
    ),
]


@ROOT_ONLY
@posix_only("permission bits that make a file unreadable to its owner")
@pytest.mark.parametrize(
    "example", PERMISSION_EXAMPLES, ids=[example.name for example in PERMISSION_EXAMPLES]
)
def test_unreadable_is_a_finding_of_that_case_only(tmp_path: Path, example: Example) -> None:
    """EC-2: a permission problem is a finding; the other cases are still checked."""
    try:
        _check_example(tmp_path, example)
        suite = Suite(tmp_path / "suite")
        others = {finding.case_id for finding in suite.findings()}
        assert CASES[EV] not in others
    finally:
        for path in (tmp_path / "suite").rglob("*"):
            if not path.is_symlink():
                path.chmod(0o755)
        (tmp_path / "suite" / "cases" / VA).chmod(0o755)


def test_explicit_index_inside_a_subdirectory_is_valid(tmp_path: Path) -> None:
    suite = Suite.create(tmp_path / "suite")
    _second_index(suite)
    assert suite.findings() == ()


def test_every_rule_has_an_invalid_example() -> None:
    """AC-38: at least one invalid example per finding rule (the generator's rules have theirs
    in test_generator_errors.py)."""
    covered = {example.rule for example in EXAMPLES + PERMISSION_EXAMPLES}
    assert sorted(set(RULES) - GENERATOR_RULES - INVENTORY_RULES - covered) == []


INVENTORY_RULES = frozenset(
    list(RULES)[list(RULES).index("statements") : list(RULES).index("manifest-missing")]
)
"""The PROJ-12 rules; their invalid examples are in test_statement_inventory.py."""


def test_two_cases_with_the_same_id_are_both_reported(tmp_path: Path) -> None:
    """AC-16."""
    suite = Suite.create(tmp_path / "suite")
    _duplicate_id(suite)
    files = sorted(f.file for f in suite.findings() if f.rule == "id-duplicate")
    assert files == [
        f"cases/{VA}/{CASES[VE]}/case.json",
        f"cases/{VE}/{CASES[VE]}/case.json",
    ]


def test_strict_json_findings_do_not_stop_other_cases(tmp_path: Path) -> None:
    """AC-12: a broken file is a finding; the remaining cases are still checked."""
    suite = Suite.create(tmp_path / "suite")
    raw(VE, b'{"id": "a", "id": "b"}')(suite)
    edit(EV, setitem(["status"], "draft"))(suite)
    rules = {(finding.case_id, finding.rule) for finding in suite.findings()}
    assert (CASES[VE], "json-duplicate-member") in rules
    assert (CASES[EV], "status-value") in rules


def test_limit_findings_name_the_limit(tmp_path: Path) -> None:
    """AC-13."""
    suite = Suite.create(tmp_path / "suite")
    raw(VE, b"{" + b" " * (256 * 1024) + b"}")(suite)
    raw(EV, _deep(17))(suite)
    raw(VA, b'{"a": "' + b"x" * 8193 + b'"}')(suite)
    raw(IS, b'{"a": ' + b"1" * 41 + b"}")(suite)
    messages = {finding.rule: finding.message for finding in suite.findings()}
    assert "256 KiB" in messages["limit-size"]
    assert "16" in messages["limit-depth"]
    assert "8 KiB" in messages["limit-string"]
    assert "40 characters" in messages["limit-number"]


def test_depth_sixteen_is_allowed(tmp_path: Path) -> None:
    suite = Suite.create(tmp_path / "suite")
    raw(VE, _deep(16))(suite)
    assert "limit-depth" not in {finding.rule for finding in suite.findings()}


def test_digest_mismatch_names_both_digests(tmp_path: Path) -> None:
    """AC-28."""
    suite = Suite.create(tmp_path / "suite")
    expected = suite.load(VE, "artifacts.json")["artifacts"][1]["digest"]["value"]
    _changed_file(suite)
    (finding,) = [f for f in suite.findings() if f.rule == "index-digest-mismatch"]
    assert expected in finding.message
    assert ref("x", b'{"changed": true}\n')["digest"]["value"] in finding.message


@REQUIRES_SYMLINKS
def test_index_path_outside_is_not_read(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-25: a file whose path breaks the rules is never opened."""
    suite = Suite.create(tmp_path / "suite")
    _entry_symlink_outside(suite)
    opened: list[str] = []
    original = Path.open

    def spy(self: Path, *args: object, **kwargs: object) -> object:
        opened.append(self.name)
        return original(self, *args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(Path, "open", spy)
    suite.findings(CASES[VE])
    assert "trust-policy.json" not in opened
    assert "secret.json" not in opened


def test_same_id_with_two_digests_is_valid(tmp_path: Path) -> None:
    """AC-29 and EC-4: same id with another digest, same file under another id."""
    suite = Suite.create(tmp_path / "suite")
    index = suite.load(VE, "artifacts.json")
    data = b'{"other": true}\n'
    suite.write(VE, "other.json", data)
    other = ref(index["artifacts"][1]["id"], data)
    index["artifacts"].append({**other, "path": "other.json"})
    index["artifacts"].append({**index["artifacts"][1], "id": "https://verifier.example/alias"})
    suite.save(VE, index, "artifacts.json")
    assert suite.findings() == ()


def test_empty_index_makes_every_reference_a_finding(tmp_path: Path) -> None:
    """EC-3."""
    suite = Suite.create(tmp_path / "suite")
    suite.save(VE, {"artifacts": []}, "artifacts.json")
    findings = suite.findings()
    assert {(f.rule, f.pointer) for f in findings} == {
        ("artifact-ref-unresolved", "/inputs/report"),
        ("artifact-ref-unresolved", "/inputs/trustPolicy"),
    }


def test_unlisted_files_and_unreferenced_entries_are_valid(tmp_path: Path) -> None:
    """EC-5 and EC-6."""
    suite = Suite.create(tmp_path / "suite")
    suite.write(VE, "sources/notes.txt", b"generator sources\n")
    data = b'{"profile": true}\n'
    suite.write(VE, "profile.json", data)
    index = suite.load(VE, "artifacts.json")
    index["artifacts"].append(
        {**ref("https://verifier.example/profile", data), "path": "profile.json"}
    )
    suite.save(VE, index, "artifacts.json")
    assert suite.findings() == ()


def test_hidden_entries_are_ignored(tmp_path: Path) -> None:
    """EC-8."""
    suite = Suite.create(tmp_path / "suite")
    (suite.root / "cases" / ".DS_Store").write_bytes(b"\0")
    (suite.root / "cases" / VE / ".DS_Store").write_bytes(b"\0")
    (suite.root / "cases" / ".hidden").mkdir()
    assert suite.findings() == ()


def test_disputed_cases_are_checked_like_any_other(tmp_path: Path) -> None:
    """EC-9."""
    suite = Suite.create(tmp_path / "suite")
    issue = "https://github.com/open-fitness-framework/off-specification/issues/12"
    edit(VE, lambda d: d.update(status="disputed", issue=issue, comment="x"))(suite)
    assert [(f.rule, f.pointer) for f in suite.findings()] == [("unknown-member", "/comment")]


def test_withdrawn_case_with_a_valid_replacement(tmp_path: Path) -> None:
    suite = Suite.create(tmp_path / "suite")
    shutil.copytree(suite.case_dir(VE), suite.root / "cases" / VE / "verifier-invalid-time-002")
    target = suite.root / "cases" / VE / "verifier-invalid-time-002" / "case.json"
    document = json.loads(target.read_text())
    document["id"] = "verifier-invalid-time-002"
    target.write_text(json.dumps(document))
    edit(VE, lambda d: _withdrawn(d, replacedBy="verifier-invalid-time-002"))(suite)
    assert suite.findings() == ()


def test_unspecified_is_allowed_under_must_not_include(tmp_path: Path) -> None:
    """OFF §11: a case may forbid UNSPECIFIED; only requiring it is a code-unspecified finding."""
    suite = Suite.create(tmp_path / "suite")
    document = suite.load(EV)
    document["expected"]["requirementResults"][0]["reasons"]["mustNotInclude"] = ["UNSPECIFIED"]
    suite.save(EV, document)
    assert [f.line() for f in suite.findings() if f.rule.startswith("code-")] == []


@pytest.mark.parametrize("code", ["REPORT_UNAVAILABLE", "COVERAGE_NOT_ALLOWED"])
def test_codes_added_by_the_specification_are_core_codes(tmp_path: Path, code: str) -> None:
    """OFF §11 (off-specification#26, #18, #19): the core code list contains these codes."""
    suite = Suite.create(tmp_path / "suite")
    document = suite.load(EV)
    document["expected"]["requirementResults"][0]["excludedTrace"][0]["reasons"] = {
        "mustInclude": [code]
    }
    suite.save(EV, document)
    assert [f.line() for f in suite.findings() if f.rule.startswith("code-")] == []
