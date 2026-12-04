"""The time, matching, admission and inventory cases of PROJ-10 under ``cases/core-evaluator``.

These tests check the suite's own guarantees (ids, the one described change against the PROJ-6
baseline, traces, time boundaries, rule coverage); the expected results themselves come from the
specification and are reviewed, not computed here. The tables below restate the case tables of
``features/PROJ-10-time-matching-admission-inventory/spec.md``.
"""

import atexit
import base64
import functools
import json
import re
import shutil
import tempfile
from collections.abc import Iterator
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import rfc8785
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from fake_adapter import evaluate
from helpers import copy_sources, is_e2e, statement_sections
from off_conformance.compare import compare_evaluator
from off_conformance.generator import generate_suite
from off_conformance.selection import Case
from runner_support import (
    E2E_PASSED,
    PROJ15_IDS,
    PROJ15_PASSED,
    full_support_adapter,
    load_summary,
    run,
)
from test_core_evaluator_cases import ID as PROJ6_IDS

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-evaluator"
FIXTURES = REPO / "fixtures"
RULES = Path(__file__).with_name("proj10_rules.json")
BASELINE = "evaluator-threshold-pass-001"
EVALUATED_AT = "2026-06-15T12:00:00Z"
ISSUE35 = "https://github.com/open-fitness-framework/off-specification/issues/35"

Json = Any

A = "https://issuer-a.example/reports/"
B = "https://issuer-b.example/reports/"
BASE_REPORT = A + "baseline"
NULLS = "https://definitions.example/completeness-nulls/1"
DETAILED = "https://definitions.example/completeness-detailed/1"

CASES = {
    "A1": "evaluator-valid-from-equals-001",
    "A2": "evaluator-not-yet-valid-001",
    "A3": "evaluator-before-valid-until-001",
    "A4": "evaluator-age-over-maximum-001",
    "A5": "evaluator-issued-after-evaluated-001",
    "A6": "evaluator-body-time-order-001",
    "B1": "evaluator-parameters-member-order-001",
    "B2": "evaluator-parameters-omitted-vs-explicit-001",
    "B3": "evaluator-record-unit-mismatch-001",
    "B4": "evaluator-record-value-type-001",
    "B5": "evaluator-record-out-of-range-001",
    "B6": "evaluator-record-kind-mismatch-001",
    "B7": "evaluator-required-details-missing-001",
    "B8": "evaluator-trailing-zeros-001",
    "B9": "evaluator-exact-arithmetic-001",
    "B10": "evaluator-parameters-mismatch-two-requirements-001",
    "B11": "evaluator-unsupported-definition-invalid-parameters-001",
    "C1": "evaluator-unauthorized-definition-001",
    "C2": "evaluator-method-not-allowed-001",
    "C3": "evaluator-method-intersection-empty-001",
    "C4": "evaluator-profile-max-age-smaller-001",
    "C5": "evaluator-coverage-empty-set-001",
    "C6": "evaluator-profile-allowed-issuers-001",
    "C7": "evaluator-no-majority-vote-001",
    "C8": "evaluator-no-newest-wins-001",
    "C9": "evaluator-two-satisfying-values-001",
    "D1": "evaluator-report-order-three-001",
    "D2": "evaluator-forged-same-id-001",
    "D3": "evaluator-same-payload-two-jws-001",
    "D4": "evaluator-report-unavailable-001",
    "D5": "evaluator-report-digest-mismatch-001",
    "D6": "evaluator-no-reports-001",
    "E1": "evaluator-profile-unavailable-001",
    "E2": "evaluator-profile-digest-mismatch-001",
    "E3": "evaluator-invalid-profile-001",
    "E4": "evaluator-policy-unavailable-001",
    "E5": "evaluator-invalid-policy-001",
    "E6": "evaluator-policy-not-authorized-001",
    "E7": "evaluator-invalid-request-001",
    "E8": "evaluator-purpose-mismatch-001",
    "E9": "evaluator-requirement-parameters-schema-001",
    "E10": "evaluator-expected-unit-mismatch-001",
}
"""Row of the PROJ-10 tables → case id."""

DISPUTED = {"C6", "E6", "E8"}
"""The rows whose codes off-specification#35 has to decide."""
WITHDRAWN = {"D5"}
"""Withdrawn in the PROJ-10 revision of 2026-12-04: unreachable under the id + digest lookup."""

PASS = ("PASS", "PREDICATE_SATISFIED")
FAIL = ("FAIL", "PREDICATE_VIOLATED")
CONFLICT = ("CONFLICT", "CONFLICTING_EVIDENCE")
UNKNOWN = ("UNKNOWN", "NO_ADMISSIBLE_EVIDENCE")

Accepted = frozenset[tuple[str, str]]
Excluded = list[tuple[str, str | None, str]]
Requirement = tuple[str, tuple[str, str], Accepted, Excluded]


def _fit(report: str) -> tuple[str, list[Requirement]]:
    return "FIT", [("completeness", PASS, frozenset({(report, "PASS")}), [])]


def _unknown(*excluded: tuple[str, str | None, str]) -> tuple[str, list[Requirement]]:
    return "NOT_ASSESSABLE", [("completeness", UNKNOWN, frozenset(), list(excluded))]


def _record(report: str, code: str) -> tuple[str, str | None, str]:
    return (report, "height-completeness", code)


THREE = frozenset({(BASE_REPORT, "PASS"), (B + "high", "PASS"), (A + "low", "FAIL")})
DEPTH = (A + "depth-completeness", "depth-completeness", "PARAMETERS_MISMATCH")

COMPLETED: dict[str, tuple[str, list[Requirement]]] = {
    "A1": _fit(A + "valid-from-equals"),
    "A2": _unknown((A + "not-yet-valid", None, "NOT_YET_VALID")),
    "A3": _fit(A + "before-valid-until"),
    "A4": _unknown(_record(A + "age-over-maximum", "STALE_ASSESSMENT")),
    "A5": _unknown((A + "issued-after-evaluated", None, "INVALID_TIME")),
    "A6": _unknown((A + "body-time-order.jwt", None, "INVALID_TIME")),
    "B1": _fit(A + "parameters-member-order"),
    "B2": _unknown(_record(A + "parameters-omitted-vs-explicit", "PARAMETERS_MISMATCH")),
    "B3": _unknown(_record(A + "record-unit-mismatch", "UNIT_MISMATCH")),
    "B4": _unknown(_record(A + "record-value-type", "INVALID_VALUE")),
    "B5": _unknown(_record(A + "record-out-of-range", "INVALID_VALUE")),
    "B6": _unknown(_record(A + "record-kind-mismatch", "INVALID_VALUE")),
    "B7": _unknown(_record(A + "required-details-missing", "INVALID_VALUE")),
    "B8": _fit(A + "trailing-zeros"),
    "B9": (
        "NOT_FIT",
        [("completeness", FAIL, frozenset({(A + "exact-arithmetic", "FAIL")}), [])],
    ),
    "B10": (
        "NOT_ASSESSABLE",
        [
            ("completeness", UNKNOWN, frozenset(), [DEPTH]),
            ("width-completeness", UNKNOWN, frozenset(), [DEPTH]),
        ],
    ),
    "B11": (
        "NOT_ASSESSABLE",
        [("completeness", ("UNKNOWN", "UNSUPPORTED_DEFINITION"), frozenset(), [])],
    ),
    "C1": _unknown(_record(BASE_REPORT, "UNAUTHORIZED_DEFINITION")),
    "C2": _unknown(_record(BASE_REPORT, "METHOD_NOT_ALLOWED")),
    "C3": _unknown(_record(BASE_REPORT, "METHOD_NOT_ALLOWED")),
    "C4": _unknown(_record(BASE_REPORT, "STALE_ASSESSMENT")),
    "C5": _unknown(_record(BASE_REPORT, "COVERAGE_NOT_ALLOWED")),
    "C6": _unknown(_record(BASE_REPORT, "UNTRUSTED_ISSUER")),
    "C7": ("NOT_ASSESSABLE", [("completeness", CONFLICT, THREE, [])]),
    "C8": (
        "NOT_ASSESSABLE",
        [
            (
                "completeness",
                CONFLICT,
                frozenset({(BASE_REPORT, "PASS"), (A + "older", "FAIL")}),
                [],
            )
        ],
    ),
    "C9": (
        "FIT",
        [
            (
                "completeness",
                PASS,
                frozenset({(BASE_REPORT, "PASS"), (B + "high", "PASS")}),
                [],
            )
        ],
    ),
    "D1": ("NOT_ASSESSABLE", [("completeness", CONFLICT, THREE, [])]),
    "D2": (
        "FIT",
        [
            (
                "completeness",
                PASS,
                frozenset({(BASE_REPORT, "PASS")}),
                [(A + "baseline-forged.jwt", None, "INVALID_SIGNATURE")],
            )
        ],
    ),
    "D3": _fit(BASE_REPORT),
    "D4": _unknown((BASE_REPORT + ".jwt", None, "REPORT_UNAVAILABLE")),
    "D5": _unknown((BASE_REPORT + ".jwt", None, "DIGEST_MISMATCH")),
    "D6": _unknown(),
}
"""Result and per requirement: id, (outcome, reason), exact accepted trace, required exclusions
(report, assertion or None for a report-level exclusion, code)."""

ERRORS = {
    "E1": "INVALID_PROFILE",
    "E2": "INVALID_PROFILE",
    "E3": "INVALID_PROFILE",
    "E4": "POLICY_UNAVAILABLE",
    "E5": "POLICY_UNAVAILABLE",
    "E6": "POLICY_UNAVAILABLE",
    "E7": "INVALID_REQUEST",
    "E8": "INVALID_REQUEST",
    "E9": "INVALID_PROFILE",
    "E10": "INVALID_PROFILE",
}
"""The evaluation error code of group E."""

UNAUTHENTICATED = {"A6", "D2", "D4", "D5"}
"""Rows whose exclusions name a report that was not authenticated (by its reportResources id)."""

R0 = "reports/baseline/body/assertions/0"
CHANGES: dict[str, set[str]] = {
    "A1": {"reports/baseline/credential/validFrom"},
    "A2": {"reports/baseline/credential/validFrom"},
    "A3": {"reports/baseline/credential/validUntil"},
    "A4": {
        "reports/baseline/body/assessment/startedAt",
        "reports/baseline/body/assessment/endedAt",
    },
    "A5": {"reports/baseline/body/issuedAt"},
    "A6": {"reports/baseline/body/assessment/startedAt"},
    "B1": {
        f"artifacts/{NULLS}",
        "inputs/supportedDefinitions",
        "policy/trustedIssuers/0/allowedDefinitions",
        "profile/requirements/0/statement/definition",
        "profile/requirements/0/statement/parameters/countNulls",
        f"{R0}/definition",
        f"{R0}/parameters/countNulls",
    },
    "B2": {
        f"artifacts/{NULLS}",
        "inputs/supportedDefinitions",
        "policy/trustedIssuers/0/allowedDefinitions",
        "profile/requirements/0/statement/definition",
        f"{R0}/definition",
        f"{R0}/parameters/countNulls",
    },
    "B3": {f"{R0}/value/unit"},
    "B4": {f"{R0}/value/type", f"{R0}/value/value"},
    "B5": {f"{R0}/value/value"},
    "B6": {f"{R0}/kind", f"{R0}/executionStatus", f"{R0}/value", f"{R0}/result"},
    "B7": {
        f"artifacts/{DETAILED}",
        "inputs/supportedDefinitions",
        "policy/trustedIssuers/0/allowedDefinitions",
        "profile/requirements/0/statement/definition",
        f"{R0}/definition",
    },
    "B8": {"profile/requirements/0/condition/expected/value", f"{R0}/value/value"},
    "B9": {f"{R0}/value/value"},
    "B10": {"profile/requirements", f"{R0}/id", f"{R0}/parameters/attribute"},
    "B11": {"profile/requirements/0/statement/parameters/attribute", "inputs/supportedDefinitions"},
    "C1": {"policy/trustedIssuers/0/allowedDefinitions"},
    "C2": {"policy/allowedMethods"},
    "C3": {"policy/allowedMethods", "profile/requirements/0/evidence"},
    "C4": {"profile/requirements/0/evidence"},
    "C5": {"profile/requirements/0/evidence"},
    "C6": {"profile/requirements/0/evidence"},
    "C7": {"request/reportResources", "reports/high", "reports/low"},
    "C8": {"request/reportResources", "reports/older"},
    "C9": {"request/reportResources", "reports/high"},
    "D1": {"request/reportResources", "reports/high", "reports/low"},
    "D2": {"request/reportResources", "reports/baseline-forged"},
    "D3": {"request/reportResources", "reports/baseline-reordered-header"},
    "D4": {"reports/baseline/indexed"},
    "D5": {"request/reportResources/0"},
    "D6": {"request/reportResources"},
    "E1": {"index/profile"},
    "E2": {"request/profile"},
    "E3": {"profile/requirements"},
    "E4": {"index/policy", "inputs/authorizedTrustPolicies"},
    "E5": {"policy/trustedIssuers"},
    "E6": {"inputs/authorizedTrustPolicies/0", "artifacts/https://policies.example/roads/full"},
    "E7": {"request/evaluatedAt"},
    "E8": {"request/purpose"},
    "E9": {"profile/requirements/0/statement/parameters/attribute"},
    "E10": {"profile/requirements/0/condition/expected/unit"},
}
"""AC-3: the JSON paths in which each case's inputs differ from the baseline case (after the
case's own ids are renamed to the baseline ids); an ArtifactRef counts as one value."""

REASON = {
    "PASS": {"PREDICATE_SATISFIED"},
    "FAIL": {"PREDICATE_VIOLATED"},
    "CONFLICT": {"CONFLICTING_EVIDENCE"},
    "UNKNOWN": {"NO_ADMISSIBLE_EVIDENCE", "UNSUPPORTED_DEFINITION"},
}


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


@functools.cache
def _generated() -> Path:
    """The class directory of a generated copy of the suite (with the git-ignored JWS)."""
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj10-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root / "cases" / "core-evaluator"


def _case(row: str) -> Json:
    return _load(_generated() / CASES[row] / "case.json")


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _jws(row: str, name: str) -> list[str]:
    return (_generated() / CASES[row] / "reports" / f"{name}.jwt").read_text("ascii").split(".")


# AC-1 ------------------------------------------------------------------------------------------


def test_class_directory_holds_the_proj6_and_proj10_cases() -> None:
    """AC-1: the 42 ids in addition to the 29 PROJ-6 cases (and the 3 of PROJ-15), nothing else."""
    assert len(CASES) == len(set(CASES.values())) == 42
    names = {
        path.name
        for path in CLASS_DIR.iterdir()
        if not path.name.startswith(".") and not is_e2e(path)
    }
    proj15 = set(PROJ15_IDS["core-evaluator"])
    assert names == set(CASES.values()) | set(PROJ6_IDS.values()) | proj15
    assert len(names) == 74


@pytest.mark.parametrize("row", list(CASES))
def test_id_class_and_status(row: str) -> None:
    """AC-1: C6, E6, E8 disputed with off-specification#35, D5 withdrawn, the others active."""
    case = _case(row)
    assert case["id"] == CASES[row]
    assert case["class"] == "core-evaluator"
    assert case["extensions"] == []
    assert "requiresDomainSupport" not in case
    if row in DISPUTED:
        assert case["status"] == "disputed"
        assert case["issue"] == ISSUE35
    elif row in WITHDRAWN:
        assert case["status"] == "withdrawn"
        assert "id and digest" in case["withdrawnReason"]
    else:
        assert case["status"] == "active"
        assert "issue" not in case


@pytest.mark.parametrize("row", list(CASES))
def test_expected_result_matches_the_table(row: str) -> None:
    """AC-1 and AC-4: status, result, outcomes and reasons, exact accepted traces, exclusions."""
    expected = _case(row)["expected"]
    if row in ERRORS:
        assert expected == {
            "evaluationStatus": "error",
            "result": None,
            "errors": {"mustInclude": [ERRORS[row]]},
        }
        return
    result, requirements = COMPLETED[row]
    assert expected["evaluationStatus"] == "completed"
    assert expected["result"] == result
    assert expected["errors"] == {"mustInclude": []}
    actual = expected["requirementResults"]
    assert [entry["id"] for entry in actual] == [ident for ident, *_ in requirements]
    for entry, (_, (outcome, reason), accepted, excluded) in zip(actual, requirements, strict=True):
        assert entry["outcome"] == outcome
        assert entry["reasons"]["mustInclude"] == [reason]
        assert reason in REASON[outcome]
        trace = [(t["report"], t["predicate"]) for t in entry["acceptedTrace"]]
        assert len(trace) == len(set(trace)) and set(trace) == accepted
        required = [
            (t["report"], t.get("assertion"), code)
            for t in entry["excludedTrace"]
            for code in t["reasons"]["mustInclude"]
        ]
        assert required == excluded


def test_two_satisfying_values_must_not_report_a_conflict() -> None:
    """C9: PASS must not include CONFLICTING_EVIDENCE (§10.4)."""
    (entry,) = _case("C9")["expected"]["requirementResults"]
    assert entry["reasons"]["mustNotInclude"] == ["CONFLICTING_EVIDENCE"]


# AC-2 ------------------------------------------------------------------------------------------


def _rules() -> list[Json]:
    rules: list[Json] = _load(RULES)["rules"]
    return rules


@pytest.mark.parametrize("row", list(CASES))
def test_spec_refs_and_description(row: str) -> None:
    """AC-2: the deciding section is referenced, the description states the rule in one or two
    sentences, every section it names is in specRefs; disputed cases name off-specification#35."""
    case = _case(row)
    sections = [ref["section"] for ref in case["specRefs"]]
    # a §15.1 row only for a row statement the case names (PROJ-12)
    assert all(
        set(ref) == {"section"} or ref["section"] in statement_sections(case)
        for ref in case["specRefs"]
    )
    assert len(sections) == len(set(sections))
    if row not in WITHDRAWN:  # a withdrawn case keeps its references but claims no rule
        (rule,) = [rule for rule in _rules() if rule["row"] == row]
        assert rule["section"] in sections
    description = case["description"]
    sentences = re.findall(r"[.!?](?:\s|$)", description)
    assert 1 <= len(sentences) <= 2, description
    named = set(re.findall(r"§(\d+(?:\.\d+)*)", description))
    assert named and named <= set(sections), (named, sections)
    assert ("off-specification#35" in description) is (row in DISPUTED)


# AC-3 ------------------------------------------------------------------------------------------


def _source(case_dir: Path, entry: Json) -> Json:
    source = entry["source"]
    if source.startswith("fixtures:"):
        return _load(FIXTURES / source.removeprefix("fixtures:"))
    return _load(case_dir / "src" / source)


def _is_ref(value: Json) -> bool:
    return isinstance(value, dict) and set(value) == {"id", "digest"}


def _diff(old: Json, new: Json, path: str) -> Iterator[str]:
    """The paths where two JSON values differ; an ArtifactRef and a list of another length are
    one value. Types are compared too (``False`` is not ``0``)."""
    if isinstance(old, dict) and isinstance(new, dict) and not (_is_ref(old) and _is_ref(new)):
        for name in [*old, *(n for n in new if n not in old)]:
            if name not in old or name not in new:
                yield f"{path}/{name}"
            else:
                yield from _diff(old[name], new[name], f"{path}/{name}")
    elif isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        for index, (a, b) in enumerate(zip(old, new, strict=True)):
            yield from _diff(a, b, f"{path}/{index}")
    elif type(old) is not type(new) or old != new:
        yield path


def _rename(value: Json, names: dict[str, str]) -> Json:
    if isinstance(value, str):
        return names.get(value, value)
    if isinstance(value, dict):
        return {key: _rename(member, names) for key, member in value.items()}
    if isinstance(value, list):
        return [_rename(item, names) for item in value]
    return value


def _world(ident: str) -> Json:
    """Everything a case gives the evaluator, from its sources (reports before signing)."""
    case_dir = CLASS_DIR / ident
    manifest = _load(case_dir / "src" / "manifest.json")["artifacts"]
    by_output = {entry["output"]: entry for entry in manifest}
    request = _source(case_dir, by_output["request.json"])
    reports: dict[str, Json] = {}
    for entry in manifest:
        if "sign" not in entry:
            continue
        credential = _source(case_dir, entry)
        body = credential["credentialSubject"].pop("offReport")
        sign = {k: v for k, v in entry["sign"].items() if k != "credentialOutput"}
        reports[Path(entry["output"]).stem] = {
            "id": entry["id"],
            "credential": credential,
            "body": body,
            "sign": sign,
            "indexed": entry.get("index", True),
        }
    roles = {"request.json", "profile.json", "trust-policy.json"}
    inputs = _load(case_dir / "src" / "case.json")["inputs"]
    return {
        "request": request,
        "profile": _source(case_dir, by_output["profile.json"]),
        "policy": _source(case_dir, by_output["trust-policy.json"]),
        "index": {
            "profile": by_output["profile.json"].get("index", True),
            "policy": by_output["trust-policy.json"].get("index", True),
        },
        "reports": reports,
        "artifacts": {
            entry["id"]: entry.get("index", True)
            for entry in manifest
            if entry["output"] not in roles and "sign" not in entry
        },
        "inputs": {name: value for name, value in inputs.items() if name != "request"},
    }


def _normalized(ident: str, base: Json) -> Json:
    """The world of a case with its own ids renamed to those of the baseline."""
    world = _world(ident)
    names = {
        world["request"]["id"]: base["request"]["id"],
        world["profile"]["id"]: base["profile"]["id"],
        world["policy"]["id"]: base["policy"]["id"],
    }
    reports = world["reports"]
    if len(reports) == 1 and "baseline" not in reports:
        ((stem, report),) = reports.items()
        (baseline,) = base["reports"].values()
        names[report["id"]] = baseline["id"]
        names[f"@digest:reports/{stem}.jwt"] = "@digest:reports/baseline.jwt"
        names[report["credential"]["id"]] = baseline["credential"]["id"]
        names[report["body"]["assessment"]["id"]] = baseline["body"]["assessment"]["id"]
        world["reports"] = {"baseline": report}
    return _rename(world, names)


def changed_paths(ident: str) -> set[str]:
    """AC-3: where a case differs from the baseline case."""
    base = _world(BASELINE)
    new = _normalized(ident, base)
    return {path.removeprefix("/") for path in _diff(base, new, "")}


@pytest.mark.parametrize("row", list(CASES))
def test_case_differs_from_the_baseline_in_the_described_place(row: str) -> None:
    """AC-3: the parsed inputs differ from the PROJ-6 baseline case exactly where described."""
    assert changed_paths(CASES[row]) == CHANGES[row]


def test_the_diff_sees_a_second_change() -> None:
    """AC-3: a change beyond the described one is reported (the comparison is not vacuous)."""
    base = _world(BASELINE)
    world = _normalized(CASES["A1"], base)
    world["reports"]["baseline"]["body"]["issuedAt"] = "2026-06-11T10:00:00Z"
    world["request"]["scope"] = {"kind": "whole", "selector": "x"}
    paths = {path.removeprefix("/") for path in _diff(base, world, "")}
    assert paths == CHANGES["A1"] | {
        "reports/baseline/body/issuedAt",
        "request/scope/selector",
    }
    assert list(_diff({"a": False}, {"a": 0}, "")) == ["/a"]
    assert list(_diff([1], [1, 2], "")) == [""]


@pytest.mark.parametrize("row", list(CASES))
def test_every_request_keeps_the_fixed_evaluated_at(row: str) -> None:
    """Times are relative to the fixed evaluatedAt; only E7 replaces it by an invalid form."""
    request = _world(CASES[row])["request"]
    if row == "E7":
        assert request["evaluatedAt"] == "2026-06-15 12:00"
    else:
        assert request["evaluatedAt"] == EVALUATED_AT


def test_shared_variants_are_identical() -> None:
    """The case-specific copies of one variant are the same: the C2/C3 policy, the B1/B2
    policy, the C7 reports in D1 and C9, the E9 profile as B11's."""
    world = {row: _world(CASES[row]) for row in ("B1", "B2", "B11", "C2", "C3", "C7", "C9", "D1")}
    assert world["C2"]["policy"] == world["C3"]["policy"]
    assert world["B1"]["policy"] == world["B2"]["policy"]
    assert world["C7"]["reports"] == world["D1"]["reports"]
    assert world["C9"]["reports"]["high"] == world["C7"]["reports"]["high"]
    assert world["B11"]["profile"] == _world(CASES["E9"])["profile"]


# AC-4 ------------------------------------------------------------------------------------------


def _request(row: str) -> Json:
    case = _case(row)
    index = _load(_generated() / CASES[row] / "artifacts.json")["artifacts"]
    ref = case["inputs"]["request"]
    entry = next(e for e in index if e["id"] == ref["id"] and e["digest"] == ref["digest"])
    return _load(_generated() / CASES[row] / entry["path"])


def _credential_ids(row: str) -> set[str]:
    return {
        _load(path)["id"]
        for path in (_generated() / CASES[row] / "reports").glob("*.credential.json")
    }


@pytest.mark.parametrize("row", sorted(set(CASES) - set(ERRORS)))
def test_requirement_results_cover_the_profile_and_name_reports(row: str) -> None:
    """AC-4: one result per requirement of the profile; traces name authenticated reports by
    credential id and unauthenticated ones by their reportResources id."""
    profile = _world(CASES[row])["profile"]
    results = _case(row)["expected"]["requirementResults"]
    assert [r["id"] for r in results] == [r["id"] for r in profile["requirements"]]
    resources = {ref["id"] for ref in _request(row)["reportResources"]}
    credentials = _credential_ids(row)
    for result in results:
        assert {t["report"] for t in result["acceptedTrace"]} <= credentials
        for trace in result["excludedTrace"]:
            if row in UNAUTHENTICATED:
                assert trace["report"] in resources
                assert "assertion" not in trace
            else:
                assert trace["report"] in credentials


# AC-5 and AC-6 ---------------------------------------------------------------------------------


def test_report_order_case_expects_exactly_the_majority_case() -> None:
    """AC-5: D1's expected equals C7's and its reportResources are a permutation of C7's."""
    assert _case("D1")["expected"] == _case("C7")["expected"]
    d1, c7 = _request("D1")["reportResources"], _request("C7")["reportResources"]
    assert d1 != c7
    assert sorted(d1, key=json.dumps) == sorted(c7, key=json.dumps)


def _verifies(jws: list[str], key_name: str) -> bool:
    policy = _load(_generated() / CASES["D2"] / "trust-policy.json")
    (jwk,) = [
        key["key"]
        for entry in policy["trustedIssuers"]
        for key in entry["keys"]
        if key["id"] == f"https://{key_name}.example#key-1"
    ]
    public = ec.EllipticCurvePublicNumbers(
        int.from_bytes(_b64decode(jwk["x"])), int.from_bytes(_b64decode(jwk["y"])), ec.SECP256R1()
    ).public_key()
    raw = _b64decode(jws[2])
    der = encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    try:
        public.verify(der, f"{jws[0]}.{jws[1]}".encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def test_forged_variant_shares_the_id_and_does_not_verify() -> None:
    """AC-6: both JWS of D2 carry the same credential id; only the baseline verifies."""
    baseline, forged = _jws("D2", "baseline"), _jws("D2", "baseline-forged")
    payloads = [json.loads(_b64decode(jws[1])) for jws in (baseline, forged)]
    assert {payload["id"] for payload in payloads} == {BASE_REPORT}
    assert payloads[0] != payloads[1]
    assert json.loads(_b64decode(forged[0]))["kid"] == "https://issuer-a.example#key-1"
    assert _verifies(baseline, "issuer-a")
    assert not _verifies(forged, "issuer-a")


def test_two_jws_of_one_payload_differ_only_in_the_header_order() -> None:
    """AC-6: D3's JWS decode to the same payload, differ in their bytes, and both verify."""
    first, second = _jws("D3", "baseline"), _jws("D3", "baseline-reordered-header")
    assert first != second
    assert _b64decode(first[1]) == _b64decode(second[1])
    headers = [json.loads(_b64decode(jws[0])) for jws in (first, second)]
    assert headers[0] == headers[1]
    assert list(headers[0]) != list(headers[1])
    assert _verifies(first, "issuer-a")
    assert _verifies(second, "issuer-a")


# AC-7 ------------------------------------------------------------------------------------------


def _time(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def _seconds_after_evaluation(text: str) -> int:
    return int((_time(text) - _time(EVALUATED_AT)).total_seconds())


def _report(row: str) -> Json:
    (report,) = _world(CASES[row])["reports"].values()
    return report


def test_time_boundaries() -> None:
    """AC-7: equal, one second after, maximum + 1, and the smaller profile maximum."""
    policy_max = _world(BASELINE)["policy"]["maxAssessmentAgeSeconds"]
    assert policy_max == 2592000
    assert _seconds_after_evaluation(_report("A1")["credential"]["validFrom"]) == 0
    assert _seconds_after_evaluation(_report("A2")["credential"]["validFrom"]) == 1
    assert _seconds_after_evaluation(_report("A3")["credential"]["validUntil"]) == 1
    a4 = _report("A4")["body"]["assessment"]
    assert -_seconds_after_evaluation(a4["endedAt"]) == policy_max + 1
    a5 = _report("A5")
    assert _seconds_after_evaluation(a5["body"]["issuedAt"]) == 1
    assert _seconds_after_evaluation(a5["credential"]["validFrom"]) < 0
    a6 = _report("A6")["body"]
    assert _time(a6["assessment"]["startedAt"]) > _time(a6["assessment"]["endedAt"])
    assert _time(a6["assessment"]["endedAt"]) <= _time(a6["issuedAt"]) <= _time(EVALUATED_AT)
    c4 = _world(CASES["C4"])
    age = -_seconds_after_evaluation(c4["reports"]["baseline"]["body"]["assessment"]["endedAt"])
    profile_max = c4["profile"]["requirements"][0]["evidence"]["maxAssessmentAgeSeconds"]
    assert profile_max == 259200 < age <= policy_max
    assert age == 5 * 86400 + 3 * 3600


@pytest.mark.parametrize("row", ["A1", "A2", "A3", "A4", "A5"])
def test_time_cases_keep_the_rest_of_the_report_valid(row: str) -> None:
    """Only the boundary under test is off: the body stays ordered and the validity interval
    stays well formed (§6.1, §6.2)."""
    report = _report(row)
    times = report["body"]["assessment"]
    assert _time(times["startedAt"]) <= _time(times["endedAt"]) <= _time(report["body"]["issuedAt"])
    assert _time(report["credential"]["validFrom"]) < _time(report["credential"]["validUntil"])


# Matching details --------------------------------------------------------------------------------


def _record_parameters(row: str, name: str) -> Json:
    payload = json.loads(_b64decode(_jws(row, name)[1]))
    return payload["credentialSubject"]["offReport"]["assertions"][0]["parameters"]


def test_member_order_and_omitted_parameter() -> None:
    """B1: same members in another order (JCS-equal, different member order in the bytes the
    evaluator reads); B2: omitted versus explicit countNulls (not JCS-equal)."""
    b1_requirement = _world(CASES["B1"])["profile"]["requirements"][0]["statement"]["parameters"]
    b1_record = _record_parameters("B1", "parameters-member-order")
    assert list(b1_requirement) != list(b1_record)
    assert rfc8785.dumps(b1_requirement) == rfc8785.dumps(b1_record)
    b2_requirement = _world(CASES["B2"])["profile"]["requirements"][0]["statement"]["parameters"]
    b2_record = _record_parameters("B2", "parameters-omitted-vs-explicit")
    assert b2_requirement == {"attribute": "height"}
    assert b2_record == {"attribute": "height", "countNulls": False}


def test_exact_arithmetic_case_defeats_binary_floating_point() -> None:
    """B9: a double cannot tell the record value from the threshold; exact decimals can."""
    (record,) = _report("B9")["body"]["assertions"]
    value = record["value"]["value"]
    assert float(value) == float("0.98")
    assert Decimal(value) < Decimal("0.98")
    assert Decimal("0.98") == Decimal("0.980")


def test_new_definition_has_an_optional_parameter() -> None:
    """AC-8: the definition with the optional countNulls, documented, .example names only."""
    definition = _load(FIXTURES / "definitions" / "completeness-nulls-1.json")
    assert definition["id"] == NULLS
    schema = definition["parameterSchema"]
    assert schema["required"] == ["attribute"]
    assert schema["properties"]["countNulls"] == {"type": "boolean"}
    assert schema["additionalProperties"] is False
    base = _load(FIXTURES / "definitions" / "completeness-1.json")
    for name in ("kind", "valueType", "unit", "range"):
        assert definition[name] == base[name]
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    assert "definitions/completeness-nulls-1.json" in readme
    assert "countNulls" in readme
    host = re.match(r"https://([^/]+)/", definition["id"])
    assert host is not None and host.group(1).endswith(".example")


# AC-9 ------------------------------------------------------------------------------------------


def uncovered_rules(rules: list[Json], cases: dict[str, Json]) -> list[str]:
    """The rules no case covers: the case is missing, withdrawn, or does not name the section."""
    missing = []
    for rule in rules:
        case = cases.get(rule["case"])
        covered = (
            case is not None
            and case.get("status") != "withdrawn"
            and rule["section"] in {ref.get("section") for ref in case.get("specRefs", [])}
        )
        if not covered:
            missing.append(f"{rule['row']} (§{rule['section']}): {rule['rule']}")
    return missing


def _all_cases() -> dict[str, Json]:
    return {
        case["id"]: case for case in (_load(path) for path in sorted(CLASS_DIR.glob("*/case.json")))
    }


def test_rule_list_has_one_entry_per_row() -> None:
    """AC-9: the committed list names every table row, its section and its case."""
    rules = _rules()
    assert [rule["row"] for rule in rules] == [row for row in CASES if row not in WITHDRAWN]
    for rule in rules:
        assert rule["case"] == CASES[rule["row"]]
        assert re.fullmatch(r"\d+(\.\d+)*", rule["section"])
        assert rule["rule"]


def test_every_rule_is_covered() -> None:
    """AC-9: each rule appears in at least one case."""
    missing = uncovered_rules(_rules(), _all_cases())
    assert not missing, "rules of PROJ-10 without a case: " + "; ".join(missing)


def test_rule_coverage_names_an_uncovered_rule() -> None:
    """AC-9: a withdrawn or missing case leaves its rule uncovered, and the rule is named."""
    cases = _all_cases()
    cases[CASES["B9"]] = dict(cases[CASES["B9"]], status="withdrawn")
    del cases[CASES["D6"]]
    assert uncovered_rules(_rules(), cases) == [
        "B9 (§4.2): Comparisons use exact decimal arithmetic, no floating-point tolerance",
        "D6 (§9): An empty report inventory gives UNKNOWN with NO_ADMISSIBLE_EVIDENCE",
    ]


# AC-11 -----------------------------------------------------------------------------------------


def test_fake_adapter_passes_all_evaluator_cases(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-11: 67 active evaluator cases pass, three are reported disputed, D5 withdrawn."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(
        capsys,
        _generated().parents[1],
        adapter,
        "--class",
        "core-evaluator",
        "--jobs",
        "4",
        report_dir=report_dir,
    )
    assert outcome.code == 0, outcome.out + outcome.err
    summary = load_summary(report_dir)
    totals = summary["classes"]["core-evaluator"]
    # with PROJ-11 and PROJ-15
    assert totals["passed"] == 67 + E2E_PASSED["core-evaluator"] + PROJ15_PASSED["core-evaluator"]
    assert totals["disputedPassed"] == 3
    assert totals["withdrawn"] == 1
    assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0
    disputed = {case["id"]: case for case in summary["cases"] if case["id"] in _disputed_ids()}
    assert {case["issue"] for case in disputed.values()} == {ISSUE35}


def _disputed_ids() -> set[str]:
    return {CASES[row] for row in DISPUTED}


# Edge cases ------------------------------------------------------------------------------------


def _compare(row: str, decision: Json) -> list[str]:
    case = Case(CASES[row], "core-evaluator", "active", _generated() / CASES[row], _case(row))
    return compare_evaluator(case, decision).failures


def _decision(row: str) -> Json:
    return evaluate(_case(row), _generated() / CASES[row])


def test_further_exclusions_and_x_codes_are_allowed() -> None:
    """EC-1 and EC-4: an additional exclusion and an X_ code beside a listed code pass."""
    decision = _decision("D2")
    (result,) = decision["requirementResults"]
    result["excludedTrace"].append(
        {"report": A + "baseline-forged.jwt", "reasons": ["INVALID_SIGNATURE", "X_FORGED"]}
    )
    result["reasons"].append("X_ONE_SOURCE")
    assert _compare("D2", decision) == []


def test_identical_reports_pass_with_or_without_deduplication() -> None:
    """EC-2: D3's accepted trace is a set; listing the baseline record twice also passes."""
    decision = _decision("D3")
    (result,) = decision["requirementResults"]
    assert len(result["acceptedTrace"]) == 1
    assert _compare("D3", decision) == []
    result["acceptedTrace"] = result["acceptedTrace"] * 2
    assert _compare("D3", decision) == []


def test_unauthenticated_report_named_by_credential_id_fails() -> None:
    """EC-3: A6 fails when the excluded report is named by its credential id."""
    decision = _decision("A6")
    (result,) = decision["requirementResults"]
    result["excludedTrace"] = [{"report": A + "body-time-order", "reasons": ["INVALID_TIME"]}]
    assert _compare("A6", decision)


def test_wrong_code_of_a_disputed_case_fails_the_comparison() -> None:
    """EC-5: the disputed cases still compare their proposed code (the runner lists them apart)."""
    decision = _decision("E8")
    decision["errors"] = [{"code": "INVALID_PROFILE", "message": "purpose"}]
    assert _compare("E8", decision)
