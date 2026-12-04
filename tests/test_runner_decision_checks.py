"""The two checks the runner applies to every evaluator result (PROJ-15 AC-7 to AC-9).

11-1: ``decidedAt`` is a valid §4.2 timestamp and does not precede the request's valid
``evaluatedAt``; without a valid ``evaluatedAt`` the check is skipped. 11-6: an E2 or E4 code
appears only when the pinned request declares that extension. Each rule is shown passing,
failing and (11-1) skipped, directly and through ``off-conformance run`` with the fake adapter.
"""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from fake_adapter import FIXED_DECIDED_AT, evaluate
from helpers import copy_sources
from off_conformance.compare import (
    EXTENSION_BASE,
    EXTENSION_CODES,
    Comparison,
    check_decided_at,
    check_extension_codes,
    compare_evaluator,
    timestamp,
)
from off_conformance.generator import generate_suite
from off_conformance.selection import Case
from runner_support import case_entry, full_support_adapter, run

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / "docs"
EVALUATED_AT = "2026-06-15T12:00:00Z"
E2 = EXTENSION_BASE + "E2"
E4 = EXTENSION_BASE + "E4"
BASELINE = "evaluator-threshold-pass-001"

Json = Any


def _decision(**members: Json) -> dict[str, Json]:
    decision: dict[str, Json] = {
        "decidedAt": EVALUATED_AT,
        "errors": [],
        "requirementResults": [
            {
                "id": "completeness",
                "outcome": "UNKNOWN",
                "reasons": ["NO_ADMISSIBLE_EVIDENCE"],
                "acceptedTrace": [],
                "excludedTrace": [],
            }
        ],
    }
    decision.update(members)
    return decision


def _decided(request: Json, decided_at: Json) -> list[str]:
    result = Comparison()
    check_decided_at(result, request, _decision(decidedAt=decided_at))
    return result.failures


def _codes(request: Json, decision: Json) -> list[str]:
    result = Comparison()
    check_extension_codes(result, request, decision)
    return result.failures


# Timestamps (§4.2) -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "value", ["2026-06-15T12:00:00Z", "2024-02-29T00:00:00Z", "1999-12-31T23:59:59Z"]
)
def test_valid_timestamps(value: str) -> None:
    assert timestamp(value) is not None


@pytest.mark.parametrize(
    "value",
    [
        "2026-02-29T00:00:00Z",  # no such day
        "2026-06-15T12:00:60Z",  # seconds 00 to 59
        "2026-06-15T24:00:00Z",
        "2026-06-15T12:00:00.5Z",  # no fractional seconds
        "2026-06-15T12:00:00+00:00",  # only Z
        "2026-06-15t12:00:00z",
        "2026-06-15 12:00:00Z",
        "0000-01-01T00:00:00Z",
        "",
        20260615,
        None,
    ],
)
def test_invalid_timestamps(value: Json) -> None:
    assert timestamp(value) is None


# 11-1 ------------------------------------------------------------------------------------------


def test_decided_at_equal_to_evaluated_at_passes() -> None:
    """EC-1: MUST NOT precede, so equal passes."""
    assert _decided({"evaluatedAt": EVALUATED_AT}, EVALUATED_AT) == []


def test_decided_at_after_evaluated_at_passes() -> None:
    assert _decided({"evaluatedAt": EVALUATED_AT}, "2026-06-15T12:00:01Z") == []
    assert _decided({"evaluatedAt": EVALUATED_AT}, "2030-01-01T00:00:00Z") == []


def test_decided_at_before_evaluated_at_fails_naming_11_1() -> None:
    """AC-7."""
    (failure,) = _decided({"evaluatedAt": EVALUATED_AT}, "2026-06-15T11:59:59Z")
    assert failure == (
        "decidedAt must be a valid timestamp not before the request's evaluatedAt "
        '2026-06-15T12:00:00Z (§11, 11-1); got "2026-06-15T11:59:59Z"'
    )


@pytest.mark.parametrize("decided_at", ["2026-06-15T12:00:00.000Z", "tomorrow", None, 5])
def test_decided_at_that_is_no_valid_timestamp_fails(decided_at: Json) -> None:
    """AC-7: an invalid ``decidedAt`` fails as well."""
    (failure,) = _decided({"evaluatedAt": EVALUATED_AT}, decided_at)
    assert "(§11, 11-1)" in failure
    assert failure.endswith("; got " + json.dumps(decided_at))


@pytest.mark.parametrize(
    "request_value",
    [
        None,  # no readable request
        {},  # no evaluatedAt
        {"evaluatedAt": "2026-06-15T12:00:00.5Z"},  # EC-2: invalid evaluatedAt
        {"evaluatedAt": "2026-13-01T00:00:00Z"},
        {"evaluatedAt": 1781524800},
    ],
)
def test_decided_at_check_is_skipped_without_a_valid_evaluated_at(request_value: Json) -> None:
    """AC-7, EC-2: without a valid ``evaluatedAt`` there is nothing to check against."""
    assert _decided(request_value, "2000-01-01T00:00:00Z") == []
    assert _decided(request_value, "not a time") == []


# 11-6 ------------------------------------------------------------------------------------------


def _excluded(*codes: str) -> dict[str, Json]:
    entry = {"report": "https://issuer-a.example/reports/baseline", "reasons": list(codes)}
    decision = _decision()
    decision["requirementResults"][0]["excludedTrace"] = [entry]
    return decision


def test_extension_code_lists_are_the_e_rows_of_section_11() -> None:
    assert EXTENSION_CODES == {
        "E2": ("MISSING_EVIDENCE", "EVIDENCE_UNAVAILABLE"),
        "E4": ("REVOKED", "SUSPENDED", "STATUS_UNAVAILABLE", "STALE_STATUS", "STATUS_REQUIRED"),
    }
    assert EXTENSION_BASE == "https://www.open-fitness-framework.org/spec/0.3/extensions/"


def test_undeclared_e4_code_in_an_exclusion_fails_naming_11_6() -> None:
    """AC-8."""
    (failure,) = _codes({}, _excluded("REVOKED"))
    assert failure == (
        f"extension code REVOKED may appear only when the request declares {E4} (§11, 11-6); "
        "got it in requirement completeness: excludedTrace"
    )


def test_undeclared_e2_code_in_errors_and_reasons_fails() -> None:
    """AC-8: every place of §11 that carries codes is searched."""
    decision = _decision(errors=[{"code": "EVIDENCE_UNAVAILABLE", "message": "x"}])
    decision["requirementResults"][0]["reasons"] = ["NO_ADMISSIBLE_EVIDENCE", "MISSING_EVIDENCE"]
    failures = _codes({"requiredExtensions": [E4]}, decision)
    assert failures == [
        f"extension code EVIDENCE_UNAVAILABLE may appear only when the request declares {E2} "
        "(§11, 11-6); got it in errors",
        f"extension code MISSING_EVIDENCE may appear only when the request declares {E2} "
        "(§11, 11-6); got it in requirement completeness: reasons",
    ]


@pytest.mark.parametrize("name", ["E2", "E4"])
def test_every_code_of_an_undeclared_extension_fails(name: str) -> None:
    for code in EXTENSION_CODES[name]:
        assert len(_codes({"requiredExtensions": [EXTENSION_BASE + "E1"]}, _excluded(code))) == 1


def test_declared_extension_codes_pass() -> None:
    """AC-8: the code may appear when the request declares its extension."""
    request = {"requiredExtensions": [E2, E4]}
    for codes in EXTENSION_CODES.values():
        assert _codes(request, _excluded(*codes)) == []


def test_core_and_x_codes_are_ignored() -> None:
    """EC-4: an ``X_`` code is no extension code of §11; core codes are never checked here."""
    decision = _excluded("UNTRUSTED_ISSUER", "X_REVOKED", "X_STATUS_REQUIRED")
    assert _codes({}, decision) == []


def test_unreadable_request_declares_nothing() -> None:
    assert len(_codes(None, _excluded("SUSPENDED"))) == 1
    assert len(_codes({"requiredExtensions": "E4"}, _excluded("SUSPENDED"))) == 1


def test_a_code_in_several_places_is_one_failure() -> None:
    decision = _excluded("REVOKED")
    decision["requirementResults"].append(
        {**decision["requirementResults"][0], "id": "second"},
    )
    (failure,) = _codes({}, decision)
    assert failure.endswith(
        "got it in requirement completeness: excludedTrace; requirement second: excludedTrace"
    )


def test_malformed_entries_are_skipped() -> None:
    """The schema check runs first; these shapes never reach the comparison, but the check must
    not crash on them."""
    decision = _decision(errors=["REVOKED"], requirementResults=["REVOKED", {"id": "x"}])
    assert _codes({}, decision) == []


# compare_evaluator reads the request from the case ---------------------------------------------


def _case_dir(tmp_path: Path, request: bytes | None, expected: Json) -> Case:
    request_ref = {
        "id": "https://evaluator.example/requests/x",
        "digest": {"algorithm": "sha-256", "value": hashlib.sha256(request or b"").hexdigest()},
    }
    artifacts = []
    if request is not None:
        (tmp_path / "request.json").write_bytes(request)
        artifacts.append({**request_ref, "path": "request.json"})
    (tmp_path / "artifacts.json").write_text(json.dumps({"artifacts": artifacts}), "utf-8")
    document = {
        "id": "evaluator-x-001",
        "class": "core-evaluator",
        "status": "active",
        "specRefs": [{"section": "11"}],
        "inputs": {"request": request_ref},
        "expected": expected,
    }
    return Case("evaluator-x-001", "core-evaluator", "active", tmp_path, document)


ERROR_EXPECTED = {
    "evaluationStatus": "error",
    "result": None,
    "errors": {"mustInclude": ["INVALID_REQUEST"]},
}


def test_error_decision_with_a_valid_evaluated_at_is_checked(tmp_path: Path) -> None:
    """EC-3: the request is invalid for another reason (no profile), but its ``evaluatedAt`` is
    valid, so the check applies to the error decision too."""
    request = json.dumps({"type": "EvaluationRequest", "evaluatedAt": EVALUATED_AT}).encode()
    case = _case_dir(tmp_path, request, ERROR_EXPECTED)
    decision = evaluate(dict(case.document))
    assert decision["decidedAt"] == FIXED_DECIDED_AT
    failures = compare_evaluator(case, decision).failures
    assert len(failures) == 1 and "(§11, 11-1)" in failures[0]
    decision["decidedAt"] = EVALUATED_AT
    assert compare_evaluator(case, decision).failures == []


@pytest.mark.parametrize(
    "request_bytes",
    [
        None,  # not in the index
        b"{not json",
        b'["evaluatedAt", "2026-06-15T12:00:00Z"]',  # not an object
        b'{"evaluatedAt": "2026-06-15T12:00:00Z", "evaluatedAt": "2026-06-16T12:00:00Z"}',
        b'{"evaluatedAt": "2026-06-15T12:00:00.5Z"}',  # EC-2
    ],
)
def test_check_is_skipped_for_requests_without_a_readable_evaluated_at(
    tmp_path: Path, request_bytes: bytes | None
) -> None:
    case = _case_dir(tmp_path, request_bytes, ERROR_EXPECTED)
    decision = evaluate(dict(case.document))
    decision["decidedAt"] = "1970-01-01T00:00:00Z"
    assert compare_evaluator(case, decision).failures == []


def test_compare_reads_required_extensions_of_the_request(tmp_path: Path) -> None:
    request = json.dumps({"evaluatedAt": EVALUATED_AT, "requiredExtensions": [E4]}).encode()
    case = _case_dir(tmp_path, request, {**ERROR_EXPECTED, "errors": {"mustInclude": []}})
    decision = evaluate(dict(case.document))
    decision.update(decidedAt=EVALUATED_AT, errors=[{"code": "STATUS_REQUIRED", "message": "x"}])
    assert compare_evaluator(case, decision).failures == []
    decision["errors"] = [{"code": "MISSING_EVIDENCE", "message": "x"}]
    (failure,) = compare_evaluator(case, decision).failures
    assert "(§11, 11-6)" in failure


# Through the runner with the fake adapter (AC-9) -----------------------------------------------


@pytest.fixture(scope="module")
def suite(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("decision-checks") / "suite"
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root


def _run_baseline(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], suite: Path, **behaviour: Json
) -> Json:
    adapter = full_support_adapter(tmp_path / "adapter")
    if behaviour:
        adapter.case(BASELINE, **behaviour)
    report_dir = tmp_path / "reports"
    outcome = run(capsys, suite, adapter, "--case", BASELINE, report_dir=report_dir)
    entry = case_entry(report_dir, BASELINE)
    return outcome.code, entry


def test_fake_adapter_passes_both_checks(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], suite: Path
) -> None:
    """AC-9: the unchanged fake adapter answers decidedAt = evaluatedAt and passes (EC-1)."""
    code, entry = _run_baseline(tmp_path, capsys, suite)
    assert (code, entry["outcome"]) == (0, "passed")


def test_early_decided_at_fails_the_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], suite: Path
) -> None:
    """AC-7, AC-9: a failed check is a failed case, not a harness failure."""
    code, entry = _run_baseline(tmp_path, capsys, suite, set={"decidedAt": "2026-06-15T11:59:59Z"})
    assert (code, entry["outcome"]) == (1, "failed")
    (message,) = entry["messages"]
    assert message.startswith(f"FAIL {BASELINE} (§15.1): decidedAt must be")
    assert "(§11, 11-1)" in message


def test_undeclared_extension_code_fails_the_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], suite: Path
) -> None:
    """AC-8, AC-9."""
    behaviour = {"set": {"errors": [{"code": "STATUS_REQUIRED", "message": "fake"}]}}
    code, entry = _run_baseline(tmp_path, capsys, suite, **behaviour)
    assert (code, entry["outcome"]) == (1, "failed")
    assert any("extension code STATUS_REQUIRED" in m and "11-6" in m for m in entry["messages"])


# Documentation (AC-9) --------------------------------------------------------------------------


@pytest.mark.parametrize("doc", ["case-format.md", "adapter-protocol.md"])
def test_documentation_states_both_checks(doc: str) -> None:
    text = (DOCS / doc).read_text(encoding="utf-8")
    assert "every evaluator case" in text
    assert "11-1" in text and "11-6" in text
    assert "`decidedAt`" in text and "`evaluatedAt`" in text and "`requiredExtensions`" in text
