"""The core evaluator cases of Section 15.1 (PROJ-6) as committed under ``cases/core-evaluator``.

These tests check the suite's own guarantees (ids, inputs, reason mapping, row coverage, the
fixture world); the expected results themselves come from the specification and are reviewed,
not computed here.
"""

import atexit
import base64
import functools
import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from helpers import copy_sources, is_e2e
from off_conformance.generator import generate_suite
from runner_support import E2E_PASSED, PROJ15_PASSED, full_support_adapter, load_summary, run

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-evaluator"
EVALUATED_AT = "2026-06-15T12:00:00Z"

Json = Any

CORE_ROWS = (
    "Core: No matching report",
    "Core: Admitted value 0.987 with minimum 0.98",
    "Core: Admitted value 0.987 with minimum 0.995",
    "Core: Value 0.979999 displayed as 98 percent",
    "Core: Validator crash",
    "Core: Old snapshot or different representation",
    "Core: Schema version differs",
    "Core: Same definition, different parameters",
    "Core: Valid trusted pass and valid trusted fail",
    "Core: Valid trusted pass and invalidly signed fail",
    "Core: Only an untrusted issuer reports pass",
    "Core: Old assessment reissued today",
    "Core: Supplementary supporting evidence inaccessible under summary policy",
    "Core: evaluatedAt equals validUntil",
    "Core: Age equals the allowed maximum",
    "Core: Mandatory set contains FAIL and UNKNOWN",
    "Core: Reordered or identical duplicated reports",
    "Core: Same issuer and id with different authenticated payloads",
    "Core: Unsupported assertion definition",
    "Core: Operator invalid for the condition's value type",
    "Core: earl:inapplicable or earl:untested",
    "Core: completed measurement without EARL outcome",
    "Core: unsupported extension in profile or policy",
    "Core: measurement execution failure",
    "Core: Report names an earlier report in `corrects`",
)
"""The "Case and scope" texts of the core rows of OFF §15.1, exactly as in the table (the E3 and
E4 rows are not core)."""

TABLE = {
    "1": ("evaluator-no-matching-report-001", 0),
    "2": ("evaluator-threshold-pass-001", 1),
    "3": ("evaluator-threshold-fail-001", 2),
    "4": ("evaluator-display-rounding-001", 3),
    "5": ("evaluator-validator-crash-001", 4),
    "6a": ("evaluator-subject-old-snapshot-001", 5),
    "6b": ("evaluator-subject-other-representation-001", 5),
    "7": ("evaluator-schema-version-001", 6),
    "8": ("evaluator-parameters-mismatch-001", 7),
    "9": ("evaluator-conflict-001", 8),
    "10": ("evaluator-invalid-signature-fail-001", 9),
    "11": ("evaluator-untrusted-issuer-001", 10),
    "12": ("evaluator-reissued-stale-001", 11),
    "13": ("evaluator-evidence-inaccessible-001", 12),
    "14": ("evaluator-expired-at-valid-until-001", 13),
    "15": ("evaluator-age-equals-maximum-001", 14),
    "16": ("evaluator-fail-and-unknown-001", 15),
    "17a": ("evaluator-report-order-001", 16),
    "17b": ("evaluator-report-duplicate-001", 16),
    "18": ("evaluator-report-id-equivocation-001", 17),
    "19": ("evaluator-unsupported-definition-001", 18),
    "20": ("evaluator-operator-type-mismatch-001", 19),
    "21a": ("evaluator-earl-inapplicable-001", 20),
    "21b": ("evaluator-earl-untested-001", 20),
    "22": ("evaluator-measurement-below-threshold-001", 21),
    "23a": ("evaluator-unsupported-extension-profile-001", 22),
    "23b": ("evaluator-unsupported-extension-policy-001", 22),
    "24": ("evaluator-measurement-execution-error-001", 23),
    "25": ("evaluator-corrects-link-001", 24),
}
"""Case number of the PROJ-6 table → case id and index of its row in ``CORE_ROWS``."""

ID = {number: ident for number, (ident, _) in TABLE.items()}

EXPECTED = {
    "1": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "2": ("completed", "FIT", ["PASS"]),
    "3": ("completed", "NOT_FIT", ["FAIL"]),
    "4": ("completed", "NOT_FIT", ["FAIL"]),
    "5": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "6a": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "6b": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "7": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "8": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "9": ("completed", "NOT_ASSESSABLE", ["CONFLICT"]),
    "10": ("completed", "FIT", ["PASS"]),
    "11": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "12": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "13": ("completed", "FIT", ["PASS"]),
    "14": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "15": ("completed", "FIT", ["PASS"]),
    "16": ("completed", "NOT_FIT", ["FAIL", "UNKNOWN"]),
    "17a": ("completed", "FIT", ["PASS"]),
    "17b": ("completed", "FIT", ["PASS"]),
    "18": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "19": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "20": ("error", None, []),
    "21a": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "21b": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "22": ("completed", "NOT_FIT", ["FAIL"]),
    "23a": ("error", None, []),
    "23b": ("error", None, []),
    "24": ("completed", "NOT_ASSESSABLE", ["UNKNOWN"]),
    "25": ("completed", "FIT", ["PASS"]),
}
"""Status, result and requirement outcomes of the PROJ-6 table."""

EXCLUSIONS = {
    "5": [
        ("https://issuer-a.example/reports/validator-crash", "schema-conformity", "EXECUTION_ERROR")
    ],
    "6a": [("https://issuer-a.example/reports/old-snapshot", None, "SUBJECT_MISMATCH")],
    "6b": [("https://issuer-a.example/reports/other-representation", None, "SUBJECT_MISMATCH")],
    "8": [
        (
            "https://issuer-a.example/reports/width-completeness",
            "width-completeness",
            "PARAMETERS_MISMATCH",
        )
    ],
    "10": [("https://issuer-a.example/reports/forged-fail.jwt", None, "INVALID_SIGNATURE")],
    "11": [("https://issuer-x.example/reports/completeness.jwt", None, "UNTRUSTED_ISSUER")],
    "12": [
        ("https://issuer-a.example/reports/reissued", "height-completeness", "STALE_ASSESSMENT")
    ],
    "14": [("https://issuer-a.example/reports/expires-at-evaluation", None, "EXPIRED")],
    "17a": [("https://issuer-a.example/reports/forged-fail.jwt", None, "INVALID_SIGNATURE")],
    "18": [("https://issuer-a.example/reports/equivocal", None, "REPORT_ID_EQUIVOCATION")],
    "21a": [
        (
            "https://issuer-a.example/reports/schema-inapplicable",
            "schema-conformity",
            "INAPPLICABLE",
        )
    ],
    "21b": [
        ("https://issuer-a.example/reports/schema-untested", "schema-conformity", "NOT_EXECUTED")
    ],
    "24": [
        (
            "https://issuer-a.example/reports/execution-error",
            "height-completeness",
            "EXECUTION_ERROR",
        )
    ],
}
"""Required ``excludedTrace`` entries of the PROJ-6 table: report, assertion (record-level) and
code. Every other case requires none."""

REASON = {
    "PASS": {"PREDICATE_SATISFIED"},
    "FAIL": {"PREDICATE_VIOLATED"},
    "CONFLICT": {"CONFLICTING_EVIDENCE"},
    "UNKNOWN": {"NO_ADMISSIBLE_EVIDENCE", "UNSUPPORTED_DEFINITION"},
}
"""OFF §11 (off-specification#26): the outcome reason of each requirement outcome."""

ALLOWED_HOSTS = {"www.w3.org", "www.open-fitness-framework.org", "qudt.org"}
"""Hosts outside ``.example`` that the fixture world may name: the VC context, the OFF context
and extension namespace, and the QUDT unit."""


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


@functools.cache
def _generated() -> Path:
    """The class directory of a generated copy of the repository's suite.

    It has the git-ignored files (copies of shared fixtures, JWS) that a fresh checkout lacks,
    so the tests do not depend on a previous ``generate`` in the working tree.
    """
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj6-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root / "cases" / "core-evaluator"


def _case(ident: str) -> Json:
    return _load(_generated() / ident / "case.json")


def _index_file(ident: str, artifact: Json) -> Json:
    index = _load(_generated() / ident / "artifacts.json")["artifacts"]
    entry = next(
        e for e in index if e["id"] == artifact["id"] and e["digest"] == artifact["digest"]
    )
    return _load(_generated() / ident / entry["path"])


def _request(ident: str) -> Json:
    return _index_file(ident, _case(ident)["inputs"]["request"])


def _profile(ident: str) -> Json:
    """The profile the request pins; its copy may be git-ignored, so read it from the sources."""
    request = _request(ident)
    manifest = _load(CLASS_DIR / ident / "src" / "manifest.json")["artifacts"]
    entry = next(e for e in manifest if e["output"] == "profile.json")
    assert entry["id"] == request["profile"]["id"]
    source = entry["source"]
    if source.startswith("fixtures:"):
        return _load(REPO / "fixtures" / source.removeprefix("fixtures:"))
    return _load(CLASS_DIR / ident / "src" / source)


def uncovered_rows(cases: list[Json], rows: tuple[str, ...] = CORE_ROWS) -> list[str]:
    """The rows that appear in ``specRefs`` of no active case."""
    covered = {
        ref.get("row")
        for case in cases
        if case.get("status") == "active"
        for ref in case.get("specRefs", [])
        if ref.get("section") == "15.1"
    }
    return [row for row in rows if row not in covered]


def _all_cases() -> list[Json]:
    return [_load(path) for path in sorted(REPO.glob("cases/*/*/case.json"))]


# AC-3 ------------------------------------------------------------------------------------------


def test_core_evaluator_has_the_29_cases() -> None:
    """AC-3: the 29 ids of the table, all active (the class directory also holds the PROJ-10
    cases; tests/test_proj10_cases.py checks that the two sets make up the whole directory)."""
    names = sorted(path.name for path in CLASS_DIR.iterdir() if not path.name.startswith("."))
    assert set(ID.values()) <= set(names)
    for ident in sorted(ID.values()):
        case = _case(ident)
        assert case["id"] == ident
        assert case["class"] == "core-evaluator"
        assert case["status"] == "active"
        assert case["extensions"] == []


@pytest.mark.parametrize("number", list(TABLE))
def test_expected_result_matches_the_table(number: str) -> None:
    """AC-3 and AC-8: status, result, outcomes, reason codes and required exclusions."""
    expected = _case(ID[number])["expected"]
    status, result, outcomes = EXPECTED[number]
    assert expected["evaluationStatus"] == status
    assert expected["result"] == result
    results = expected.get("requirementResults", [])
    assert [r["outcome"] for r in results] == outcomes
    for entry in results:
        must = set(entry["reasons"]["mustInclude"])
        assert len(must) == 1, entry
        assert must <= REASON[entry["outcome"]], entry
        for trace in entry["acceptedTrace"]:
            assert trace["predicate"] in {"PASS", "FAIL"}
    required = [
        (trace["report"], trace.get("assertion"), code)
        for entry in results
        for trace in entry.get("excludedTrace", [])
        for code in trace["reasons"]["mustInclude"]
    ]
    assert required == EXCLUSIONS.get(number, [])


def test_error_cases_name_their_evaluation_error() -> None:
    """AC-3: rows 20 and 23 are evaluation errors with result null (§10.1)."""
    assert _case(ID["20"])["expected"]["errors"]["mustInclude"] == ["INVALID_PROFILE"]
    for number in ("23a", "23b"):
        assert _case(ID[number])["expected"]["errors"]["mustInclude"] == ["UNSUPPORTED_EXTENSION"]


def test_unsupported_definition_reason() -> None:
    """AC-8: row 19 is UNKNOWN with UNSUPPORTED_DEFINITION (§5.2, §11)."""
    (result,) = _case(ID["19"])["expected"]["requirementResults"]
    assert result["reasons"]["mustInclude"] == ["UNSUPPORTED_DEFINITION"]


def test_conflict_and_pass_traces() -> None:
    """AC-3: the accepted traces of the multi-report rows are exact."""
    (conflict,) = _case(ID["9"])["expected"]["requirementResults"]
    assert {(t["report"], t["predicate"]) for t in conflict["acceptedTrace"]} == {
        ("https://issuer-a.example/reports/baseline", "PASS"),
        ("https://issuer-b.example/reports/completeness", "FAIL"),
    }
    (corrects,) = _case(ID["25"])["expected"]["requirementResults"]
    assert {(t["report"], t["predicate"]) for t in corrects["acceptedTrace"]} == {
        ("https://issuer-a.example/reports/baseline", "PASS"),
        ("https://issuer-a.example/reports/corrected", "PASS"),
    }


# AC-4 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", list(TABLE))
def test_spec_refs_and_description(number: str) -> None:
    """AC-4: the exact row text, at least one deciding section, a short derivation naming it."""
    ident, row = TABLE[number]
    case = _case(ident)
    refs = case["specRefs"]
    assert refs[0] == {"section": "15.1", "row": CORE_ROWS[row]}
    deciding = [ref["section"] for ref in refs[1:]]
    assert deciding
    assert all("row" not in ref for ref in refs[1:])
    description = case["description"]
    sentences = re.findall(r"[.!?](?:\s|$)", description)
    assert 1 <= len(sentences) <= 3, description
    named = set(re.findall(r"§(\d+(?:\.\d+)*)", description))
    assert named & set(deciding), (named, deciding)


# AC-5, AC-6, AC-2 ------------------------------------------------------------------------------


@pytest.mark.parametrize("ident", sorted(ID.values()))
def test_request_evaluated_at(ident: str) -> None:
    """AC-5."""
    assert _request(ident)["evaluatedAt"] == EVALUATED_AT


@pytest.mark.parametrize("ident", sorted(ID.values()))
def test_report_resources_one_digest_per_id(ident: str) -> None:
    """§9 (off-specification#29): entries of reportResources with the same id have one digest."""
    digests: dict[str, Json] = {}
    for ref in _request(ident)["reportResources"]:
        assert digests.setdefault(ref["id"], ref["digest"]) == ref["digest"], ref["id"]


@pytest.mark.parametrize("number", list(TABLE))
def test_supported_definitions_cover_the_profile(number: str) -> None:
    """AC-6: every definition the profile uses is supported, except completeness in row 19."""
    ident = ID[number]
    supported = {ref["id"]: ref for ref in _case(ident)["inputs"]["supportedDefinitions"]}
    used = {
        requirement["statement"]["definition"]["id"]
        for requirement in _profile(ident)["requirements"]
    }
    missing = used - set(supported)
    if number == "19":
        assert missing == {"https://definitions.example/completeness/1"}
    else:
        assert not missing
        baseline = {
            "https://definitions.example/completeness/1",
            "https://definitions.example/schema-conformity/1",
        }
        assert baseline <= set(supported)


def test_no_case_requires_domain_support() -> None:
    """AC-2."""
    for ident in ID.values():
        assert "requiresDomainSupport" not in _case(ident)


@pytest.mark.parametrize("name", ["completeness-1", "schema-conformity-1", "schema-conformity-2"])
def test_definitions_need_only_the_generic_checks(name: str) -> None:
    """AC-2: §7.1 generic members only (kind, parameter schema, value type, unit, range); no
    required details or dependencies that a domain plug-in would have to check."""
    definition = _load(REPO / "fixtures" / "definitions" / f"{name}.json")
    assert definition["type"] == "AssertionDefinition"
    assert "requiredDetails" not in definition
    assert "dependencies" not in definition
    if definition["kind"] == "measurement":
        assert definition["valueType"] == "decimal"
        assert definition["unit"] == "http://qudt.org/vocab/unit/UNITLESS"
        assert definition["range"] == {"minimum": "0", "maximum": "1"}
    else:
        assert definition["kind"] == "test"
        assert "valueType" not in definition


# AC-7 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("reordered", "base"), [("17a", "10"), ("17b", "2")])
def test_row_17_cases_expect_exactly_their_base(reordered: str, base: str) -> None:
    """AC-7: "Same semantic outcome" (§10.1) as identical expectations."""
    assert _case(ID[reordered])["expected"] == _case(ID[base])["expected"]


def test_row_17_requests_differ_only_in_report_order_or_duplication() -> None:
    """AC-7: 17a reverses the reports of row 10, 17b lists the report of row 2 twice."""
    order, ten = _request(ID["17a"])["reportResources"], _request(ID["10"])["reportResources"]
    assert order == list(reversed(ten))
    duplicate, two = _request(ID["17b"])["reportResources"], _request(ID["2"])["reportResources"]
    assert duplicate == two * 2
    index = _load(_generated() / ID["17b"] / "artifacts.json")["artifacts"]
    assert sum(entry["id"] == two[0]["id"] for entry in index) == 1


# AC-9 ------------------------------------------------------------------------------------------


def test_no_exclusion_required_and_no_conflict() -> None:
    """AC-9."""
    for number in ("7", "13"):
        for result in _case(ID[number])["expected"]["requirementResults"]:
            assert result["excludedTrace"] == []
    (result,) = _case(ID["8"])["expected"]["requirementResults"]
    assert result["reasons"]["mustNotInclude"] == ["CONFLICTING_EVIDENCE"]


# AC-10 -----------------------------------------------------------------------------------------


def test_every_core_row_has_an_active_case() -> None:
    """AC-10: every core row of §15.1 appears in specRefs of at least one active case."""
    assert len(CORE_ROWS) == len(set(CORE_ROWS)) == 25
    missing = uncovered_rows(_all_cases())
    assert not missing, "rows of Section 15.1 without an active case: " + "; ".join(missing)


def test_row_coverage_names_a_row_without_a_case() -> None:
    """AC-10: a row whose only case is not active counts as missing and is named."""
    cases = [case for case in _all_cases() if case["id"] != ID["5"]]
    disputed = dict(_case(ID["5"]), status="disputed")
    assert uncovered_rows([*cases, disputed]) == ["Core: Validator crash"]


# AC-1 ------------------------------------------------------------------------------------------


def _strings(value: Json) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for name, member in value.items():
            yield name
            yield from _strings(member)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def _sources() -> list[Path]:
    return sorted(
        [
            *(REPO / "fixtures").rglob("*.json"),
            *(path for path in CLASS_DIR.glob("*/src/*.json") if not is_e2e(path)),
        ],
    )


def test_fixture_world_uses_example_names_only() -> None:
    """AC-1: every URI host is a reserved .example name (apart from the fixed vocabularies)."""
    for path in _sources():
        document = _load(path)
        if path.name == "case.json":
            document.pop("issue", None)  # a disputed case links its specification issue
        for text in _strings(document):
            for host in re.findall(r"https?://([^/#?\s]+)", text):
                assert host.endswith(".example") or host in ALLOWED_HOSTS, (path, text)


def test_baseline_fixtures() -> None:
    """AC-1: baseline profile, trust policy and report as described under "Shared Fixtures"."""
    fixtures = REPO / "fixtures"
    profile = _load(fixtures / "profiles" / "height-completeness.json")
    (requirement,) = profile["requirements"]
    assert requirement["statement"]["parameters"] == {"attribute": "height"}
    assert requirement["condition"]["operator"] == "gte"
    assert requirement["condition"]["expected"]["value"] == "0.98"
    policy = _load(fixtures / "policies" / "baseline.json")
    assert [entry["issuer"] for entry in policy["trustedIssuers"]] == [
        "https://issuer-a.example",
        "https://issuer-b.example",
    ]
    assert policy["maxAssessmentAgeSeconds"] == 2592000
    assert policy["evidenceAccess"] == "summary"
    report = _load(fixtures / "credentials" / "baseline.credential.json")
    assert report["issuer"] == "https://issuer-a.example"
    body = report["credentialSubject"]["offReport"]
    (record,) = body["assertions"]
    assert record["value"]["value"] == "0.987"
    assert record["parameters"] == {"attribute": "height"}
    assert body["assessment"]["endedAt"] < EVALUATED_AT
    assert report["validFrom"] <= EVALUATED_AT < report["validUntil"]
    assert body["subject"] == _load(fixtures / "requests" / "baseline.json")["subject"]


# The fixture world is what the cases claim ---------------------------------------------------


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _verifies(jws: str, jwk: Json) -> bool:
    header, payload, signature = jws.split(".")
    raw = _b64decode(signature)
    key = ec.EllipticCurvePublicNumbers(
        int.from_bytes(_b64decode(jwk["x"])), int.from_bytes(_b64decode(jwk["y"])), ec.SECP256R1()
    ).public_key()
    der = encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    try:
        key.verify(der, f"{header}.{payload}".encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


@pytest.fixture(scope="module")
def generated() -> Path:
    """The root of the generated copy of the suite, including the git-ignored JWS."""
    return _generated().parent.parent


def test_signed_reports_are_what_the_cases_claim(generated: Path) -> None:
    """Every report verifies with the policy key of its kid, except the variants the forger key
    signs (rows 10, 17a; PROJ-10 D2), and issuer-x has no entry in the policy (row 11)."""
    for case_dir in sorted((generated / "cases" / "core-evaluator").iterdir()):
        manifest = _load(case_dir / "src" / "manifest.json")["artifacts"]
        forged = {e["output"] for e in manifest if e.get("sign", {}).get("key") == "forger"}
        policy = _load(case_dir / "trust-policy.json")
        if not policy["trustedIssuers"]:
            continue  # PROJ-10 E5: the invalid policy without issuers; the report is the baseline
        keys = {
            key["id"]: (entry["issuer"], key["key"])
            for entry in policy["trustedIssuers"]
            for key in entry["keys"]
        }
        for jwt in sorted((case_dir / "reports").glob("*.jwt")):
            jws = jwt.read_text(encoding="ascii")
            header = json.loads(_b64decode(jws.split(".")[0]))
            credential = json.loads(_b64decode(jws.split(".")[1]))
            if credential.get("issuer") == "https://issuer-x.example":
                assert header["kid"] not in keys
                assert credential["issuer"] not in {issuer for issuer, _ in keys.values()}
                continue
            issuer, jwk = keys[header["kid"]]
            if credential.get("type") != "FitnessDecision":  # PROJ-15 A5: no issuer member
                assert issuer == credential["issuer"]
            output = jwt.relative_to(case_dir).as_posix()
            assert _verifies(jws, jwk) is (output not in forged), jwt


def test_equivocating_reports_share_issuer_and_id(generated: Path) -> None:
    """Row 18: two validly signed payloads of issuer-a with the same id and different values."""
    reports = sorted((generated / "cases" / "core-evaluator" / ID["18"] / "reports").glob("*.jwt"))
    payloads = [json.loads(_b64decode(p.read_text("ascii").split(".")[1])) for p in reports]
    assert len(payloads) == 2
    assert {p["id"] for p in payloads} == {"https://issuer-a.example/reports/equivocal"}
    assert {p["issuer"] for p in payloads} == {"https://issuer-a.example"}
    assert payloads[0] != payloads[1]


def test_report_times_of_the_time_rows() -> None:
    """Rows 12, 14 and 15: the times the derivations rely on (§10.2)."""

    def credential(number: str, name: str) -> Json:
        return _load(_generated() / ID[number] / "reports" / f"{name}.credential.json")

    stale = credential("12", "reissued")["credentialSubject"]["offReport"]
    assert stale["assessment"]["endedAt"] == "2026-05-06T12:00:00Z"  # 40 days before
    assert stale["issuedAt"] == "2026-06-14T12:00:00Z"
    assert credential("14", "expires-at-evaluation")["validUntil"] == EVALUATED_AT
    fresh = credential("15", "age-at-maximum")["credentialSubject"]["offReport"]
    assert fresh["assessment"]["endedAt"] == "2026-05-16T12:00:00Z"  # exactly 2592000 s before


def test_extension_rows_declare_e1_in_the_request() -> None:
    """EC-6: rows 23a and 23b declare the extension their profile or policy requires."""
    e1 = ["https://www.open-fitness-framework.org/spec/0.3/extensions/E1"]
    for number in ("23a", "23b"):
        assert _request(ID[number])["requiredExtensions"] == e1
    assert _profile(ID["23a"])["requiredExtensions"] == e1
    assert _load(_generated() / ID["23b"] / "trust-policy.json")["requiredExtensions"] == e1


# AC-14 -----------------------------------------------------------------------------------------


def test_all_cases_pass_with_the_fake_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-14: the fake adapter answering exactly the expected results passes every case."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(capsys, _generated().parents[1], adapter, "--jobs", "4", report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    totals = load_summary(report_dir)["classes"]["core-evaluator"]
    # PROJ-6, the active PROJ-10 cases (D5 withdrawn), the PROJ-11 end-to-end cases and PROJ-15
    assert totals["passed"] == (
        29 + 38 + E2E_PASSED["core-evaluator"] + PROJ15_PASSED["core-evaluator"]
    )
    assert totals["disputedPassed"] == 3  # PROJ-10 C6, E6, E8
    assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0


# AC-13 -----------------------------------------------------------------------------------------


def _committed_outputs(case_dir: Path) -> Iterator[Path]:
    """The generated files of a case that are committed (docs/generator.md, section 8)."""
    yield from (case_dir / name for name in ("case.json", "artifacts.json", ".gitignore"))
    for entry in _load(case_dir / "src" / "manifest.json")["artifacts"]:
        sign = entry.get("sign") or {}
        if "credentialOutput" in sign:
            yield case_dir / sign["credentialOutput"]
        if sign or "key" in entry or entry.get("source", "").startswith(("fixtures:", "examples:")):
            continue
        yield case_dir / entry["output"]


def test_committed_outputs_are_not_git_ignored() -> None:
    """AC-13: a fresh checkout has every committed output, so check passes without generate.

    A broad ignore pattern (such as an unanchored ``reports/``) would silently drop readable
    credentials from the commit while check still passes in the author's working tree.
    """
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        str(path.relative_to(REPO))
        for case_dir in sorted(CLASS_DIR.iterdir())
        for path in _committed_outputs(case_dir)
    ]
    assert len(paths) > 29 * 3
    ignored = subprocess.run(  # noqa: S603 - fixed git command on repository paths
        [git, "check-ignore", "--no-index", "--stdin"],
        input="\n".join(paths),
        capture_output=True,
        text=True,
        cwd=REPO,
        check=False,
    )
    assert ignored.returncode in (0, 1), ignored.stderr
    assert ignored.stdout == "", "committed outputs ignored by git:\n" + ignored.stdout
