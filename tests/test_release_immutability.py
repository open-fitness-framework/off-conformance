"""PROJ-13: the immutability check against the previous release (AC-13, AC-14, AC-15, EC-5 to
EC-7)."""

import json
from pathlib import Path
from typing import Any

import pytest

from off_conformance.release import immutability
from off_conformance.release.immutability import CaseFiles, compare, compare_case_json
from release_support import GitRepo

KEY = "core-evaluator/evaluator-example-001"


def _case(**members: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "id": "evaluator-example-001",
        "title": "An example.",
        "class": "core-evaluator",
        "specRefs": [{"section": "15.1"}],
        "statements": ["15.1-1"],
        "extensions": [],
        "status": "active",
        "inputs": {"request": "request.json"},
        "expected": {"outcome": "fit"},
    }
    document.update(members)
    return {name: value for name, value in document.items() if value is not None}


def _bytes(document: dict[str, Any]) -> bytes:
    return (json.dumps(document, indent=2) + "\n").encode()


def _files(document: dict[str, Any], **extra: bytes) -> CaseFiles:
    data = _bytes(document)
    return {
        "case.json": data,
        "src/case.json": data,
        "src/manifest.json": b"{}\n",
        "request.json": b'{"a": 1}\n',
        **extra,
    }


def _compare(old: dict[str, Any], new: dict[str, Any]) -> immutability.Comparison:
    return compare({KEY: _files(old)}, {KEY: _files(new)})


def test_unchanged_cases_and_new_cases_pass() -> None:
    """AC-14: identical cases pass; a new case is allowed and listed."""
    result = compare(
        {KEY: _files(_case())},
        {KEY: _files(_case()), "core-issuer/issuer-new-001": _files(_case(id="issuer-new-001"))},
    )
    assert result.findings == ()
    assert result.added == ("issuer-new-001",)
    assert result.transitions == ()


ISSUE = "https://github.com/open-fitness-framework/off-specification/issues/35"


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (_case(), _case(status="withdrawn", withdrawnReason="Wrong expectation.")),
        (
            _case(),
            _case(status="withdrawn", withdrawnReason="Wrong.", replacedBy="evaluator-x-002"),
        ),
        (_case(status="disputed", issue=ISSUE), _case()),
        (_case(status="disputed", issue=ISSUE), _case(status="withdrawn", withdrawnReason="No.")),
        (
            _case(status="disputed", issue=ISSUE),
            _case(status="withdrawn", withdrawnReason="No.", replacedBy="evaluator-x-002"),
        ),
    ],
    ids=[
        "active-withdrawn",
        "active-withdrawn-replaced",
        "disputed-active",
        "disputed-withdrawn",
        "disputed-withdrawn-replaced",
    ],
)
def test_allowed_transitions_pass(old: dict[str, Any], new: dict[str, Any]) -> None:
    """AC-14: active → withdrawn, disputed → active (expectation unchanged), disputed →
    withdrawn, with the members they require or drop."""
    result = _compare(old, new)
    assert result.findings == ()
    assert result.transitions == (("evaluator-example-001", old["status"], new["status"]),)


def test_statements_may_change() -> None:
    """EC-7: a spec sync renumbers statements; a changed or added statements member is allowed."""
    assert _compare(_case(), _case(statements=["15.1-2", "15.1-3"])).findings == ()
    assert _compare(_case(statements=None), _case()).findings == ()


def test_changed_expectation_fails() -> None:
    """AC-13, EC-5: an edited released case fails, naming case, file and member."""
    result = _compare(_case(), _case(expected={"outcome": "unfit"}))
    assert result.findings == (
        "evaluator-example-001: case.json: expected: changed",
        "evaluator-example-001: src/case.json: expected: changed",
    )


def test_disputed_to_active_with_changed_expectation_fails() -> None:
    """EC-6: the specification decided otherwise; the case must be withdrawn and replaced."""
    result = _compare(_case(status="disputed", issue=ISSUE), _case(expected={"outcome": "unfit"}))
    assert "evaluator-example-001: case.json: expected: changed" in result.findings


@pytest.mark.parametrize(
    ("old", "new", "status"),
    [
        (_case(), _case(status="disputed", issue=ISSUE), "active → disputed"),
        (_case(status="withdrawn", withdrawnReason="x"), _case(), "withdrawn → active"),
    ],
)
def test_other_transitions_fail(old: dict[str, Any], new: dict[str, Any], status: str) -> None:
    """AC-13: any other status change fails and names the member status."""
    findings = _compare(old, new).findings
    assert f"evaluator-example-001: case.json: status: {status} is not an allowed transition" in (
        finding.split(" (only")[0] for finding in findings
    )
    assert not any(finding.endswith("status: changed") for finding in findings)


def test_transition_members_are_not_allowed_without_the_transition() -> None:
    """withdrawnReason, replacedBy and issue change only with their transition."""
    findings = _compare(
        _case(status="withdrawn", withdrawnReason="a"),
        _case(status="withdrawn", withdrawnReason="b", replacedBy="evaluator-x-002"),
    ).findings
    assert "evaluator-example-001: case.json: replacedBy: added" in findings
    assert "evaluator-example-001: case.json: withdrawnReason: changed" in findings
    findings = _compare(_case(title="Old.", description="d"), _case(title="Old.")).findings
    assert "evaluator-example-001: case.json: description: removed" in findings


def test_removed_case_fails() -> None:
    """AC-13: a case of the previous release that is missing fails, naming it."""
    result = compare({KEY: _files(_case())}, {})
    assert result.findings == (
        "evaluator-example-001: the released case is missing (core-evaluator/"
        "evaluator-example-001)",
    )


def test_changed_source_fails() -> None:
    """AC-13: a committed source that changed, disappeared or was added fails, naming it."""
    old = _files(_case(), **{"src/report.credential.json": b"{}\n"})
    new = _files(_case(), **{"src/other.json": b"{}\n"})
    new["request.json"] = b'{"a": 2}\n'
    findings = compare({KEY: old}, {KEY: new}).findings
    assert findings == (
        "evaluator-example-001: request.json: changed",
        "evaluator-example-001: src/other.json: added to a released case",
        "evaluator-example-001: src/report.credential.json: removed",
    )


def test_reformatted_case_json_fails() -> None:
    """Byte-identical means byte-identical: reformatting without a member change fails."""
    problems, transition = compare_case_json(_bytes(_case()), json.dumps(_case()).encode())
    assert problems == ["(file): bytes changed (formatting or member order)"]
    assert transition is None


def test_unreadable_case_json_fails() -> None:
    """A case.json that is no JSON object any more cannot be compared member by member."""
    problems, _transition = compare_case_json(_bytes(_case()), b"[]")
    assert problems == ["(file): changed and not a JSON object"]
    problems, _transition = compare_case_json(_bytes(_case()), b"\xff")
    assert problems == ["(file): changed and not a JSON object"]


def test_split_cases_groups_by_case_directory() -> None:
    """Only files below cases/<class>/<id>/ belong to a case."""
    files = {
        "cases/core-issuer/issuer-a-001/case.json": b"1",
        "cases/core-issuer/issuer-a-001/src/x.json": b"2",
        "cases/README.md": b"3",
        "fixtures/a.json": b"4",
    }
    assert immutability.split_cases(files) == {
        "core-issuer/issuer-a-001": {"case.json": b"1", "src/x.json": b"2"}
    }


def test_check_reads_the_git_history(tmp_path: Path) -> None:
    """AC-13: the check compares the previous tag with a commit, reading only git."""
    repo = GitRepo(tmp_path / "repo")
    for name, data in _files(_case()).items():
        repo.write(f"cases/{KEY}/{name}", data)
    repo.commit("first")
    repo.tag("0.3.0.dev1")
    for name in ("case.json", "src/case.json"):
        repo.write(f"cases/{KEY}/{name}", _bytes(_case(expected={"outcome": "unfit"})))
    repo.write("cases/core-issuer/issuer-new-001/case.json", b"{}")
    repo.commit("second")
    repo.write(f"cases/{KEY}/case.json", b"working tree only")
    result = immutability.check(repo.path, "0.3.0.dev1", "HEAD")
    assert result.findings == (
        "evaluator-example-001: case.json: expected: changed",
        "evaluator-example-001: src/case.json: expected: changed",
    )
    assert result.added == ("issuer-new-001",)
