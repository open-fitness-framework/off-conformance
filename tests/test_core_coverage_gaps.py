"""The cases and mappings of PROJ-15 (cases for the core coverage gaps).

These tests check the suite's own guarantees for the five new cases (AC-1 to AC-6), the mapping
and justification changes (AC-10) and the gate of 100 (AC-11). The expected results come from the
specification and are reviewed, not computed here; the tests prove that each input is exactly
the described change of its source object, so the expected result follows from that change.
"""

import base64
import copy
import hashlib
import json
import re
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from helpers import copy_sources
from off_conformance.coverage import coverage_report
from off_conformance.generator import generate_suite
from off_conformance.jsonio import jcs, parse_json
from off_conformance.protocol import DECISION_SCHEMA, DECISION_SHAPE, check_schema, unknown_members
from runner_support import PROJ15_IDS, full_support_adapter, load_summary, run

REPO = Path(__file__).resolve().parents[1]
E1 = "https://www.open-fitness-framework.org/spec/0.3/extensions/E1"
BASELINE_EVALUATOR = "evaluator-threshold-pass-001"
FIT_CARRIER = "validator-carrier-decision-fit-001"
FULL_DECISION = "validator-full-decision-001"
PROFILE_ID = "https://profiles.example/roads/height-completeness"
ISSUER_KID = "https://issuer-a.example#key-1"

A1 = "validator-decision-without-request-001"
A2 = "validator-profile-import-member-001"
A3 = "evaluator-undeclared-extension-report-001"
A4 = "evaluator-profile-reformatted-001"
A5 = "evaluator-decision-as-report-001"

Json = Any


def _unknown(report: str, code: str) -> Json:
    """The expected NOT_ASSESSABLE decision with one excluded, unauthenticated report."""
    return {
        "evaluationStatus": "completed",
        "result": "NOT_ASSESSABLE",
        "errors": {"mustInclude": []},
        "requirementResults": [
            {
                "id": "completeness",
                "outcome": "UNKNOWN",
                "reasons": {"mustInclude": ["NO_ADMISSIBLE_EVIDENCE"]},
                "acceptedTrace": [],
                "excludedTrace": [{"report": report, "reasons": {"mustInclude": [code]}}],
            }
        ],
    }


EXPECTED: dict[str, tuple[Json, list[str], list[str]]] = {
    A1: (
        {
            "valid": False,
            "errors": {"mustInclude": [{"code": "INVALID_VALUE"}], "mustNotInclude": []},
        },
        ["3-2"],
        ["3", "11"],
    ),
    A2: (
        {
            "valid": False,
            "errors": {
                "mustInclude": [{"code": "INVALID_VALUE", "pointer": "/imports"}],
                "mustNotInclude": [],
            },
        },
        ["4.1-4", "5.1-4"],
        ["5.1", "4.1"],
    ),
    A3: (
        _unknown("https://issuer-a.example/reports/undeclared-extension.jwt", "INVALID_VALUE"),
        ["2.2-1", "4.1-3"],
        ["4.1", "2.2"],
    ),
    A4: (
        {
            "evaluationStatus": "error",
            "result": None,
            "errors": {"mustInclude": ["INVALID_PROFILE"]},
        },
        ["4.3-1"],
        ["4.3", "10.1"],
    ),
    A5: (
        _unknown("https://issuer-a.example/reports/decision-as-report.jwt", "INVALID_VALUE"),
        ["11-8"],
        ["11"],
    ),
}
"""Case → (expected, statements, the deciding sections that open ``specRefs``)."""


def _class(ident: str) -> str:
    return "core-validator" if ident.startswith("validator-") else "core-evaluator"


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A generated copy of the suite, with the git-ignored copies and signed reports."""
    root = tmp_path_factory.mktemp("proj15") / "suite"
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root


def _dir(root: Path, ident: str) -> Path:
    return root / "cases" / _class(ident) / ident


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


def _case(ident: str) -> Json:
    return _load(_dir(REPO, ident) / "case.json")


def _index(root: Path, ident: str) -> list[Json]:
    entries: list[Json] = _load(_dir(root, ident) / "artifacts.json")["artifacts"]
    return entries


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _jws(path: Path) -> tuple[bytes, Json, str]:
    """The header bytes, the parsed payload and the compact JWS."""
    jws = path.read_text(encoding="ascii")
    header, payload, _ = jws.split(".")
    return _b64decode(header), json.loads(_b64decode(payload)), jws


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# AC-1 ------------------------------------------------------------------------------------------


def test_the_five_cases_and_nothing_else() -> None:
    assert sorted(EXPECTED) == sorted(PROJ15_IDS["core-validator"] + PROJ15_IDS["core-evaluator"])
    for ident in EXPECTED:
        assert (_dir(REPO, ident) / "src" / "case.json").is_file(), ident


@pytest.mark.parametrize("ident", list(EXPECTED))
def test_id_status_expected_and_statements(ident: str) -> None:
    """AC-1: ids, class, status ``active``, ``extensions`` ``[]``, expected and statements."""
    case = _case(ident)
    expected, statements, _ = EXPECTED[ident]
    assert case["id"] == ident
    assert case["class"] == _class(ident)
    assert case["status"] == "active"
    assert case["extensions"] == []
    assert case["expected"] == expected
    assert case["statements"] == statements


def test_inputs_of_the_validator_cases() -> None:
    """AC-1: each validator case validates exactly one object of the named type."""
    for ident, kind, object_id, output in (
        (A1, "FitnessDecision", "https://evaluator.example/decisions/full", "decision.json"),
        (A2, "FitnessProfile", PROFILE_ID, "profile.json"),
    ):
        case = _case(ident)
        assert case["inputs"]["type"] == kind
        assert case["inputs"]["object"]["id"] == object_id
        assert _index(REPO, ident) == [{**case["inputs"]["object"], "path": output}]


@pytest.mark.parametrize("ident", [A3, A4, A5])
def test_inputs_of_the_evaluator_cases_are_the_baseline_inputs(ident: str) -> None:
    """AC-1: the baseline evaluation with its own request; policy and definitions unchanged."""
    case = _case(ident)
    baseline = _case(BASELINE_EVALUATOR)
    name = ident.removeprefix("evaluator-").removesuffix("-001")
    inputs = copy.deepcopy(baseline["inputs"])
    inputs["request"]["id"] = f"https://evaluator.example/requests/{name}"
    request_digest = next(e for e in _index(REPO, ident) if e["path"] == "request.json")["digest"]
    inputs["request"]["digest"] = request_digest
    assert case["inputs"] == inputs


def _request_without_id_and_reports(root: Path, ident: str) -> Json:
    request = _load(_dir(root, ident) / "request.json")
    request.pop("id")
    reports = request.pop("reportResources")
    return request, reports


@pytest.mark.parametrize("ident", [A3, A4, A5])
def test_requests_change_only_their_id_and_report_resources(generated: Path, ident: str) -> None:
    """The requests bind the baseline subject, profile, policy and time; A3 and A5 replace the
    report, A4 keeps the baseline report."""
    request, reports = _request_without_id_and_reports(generated, ident)
    baseline, baseline_reports = _request_without_id_and_reports(generated, BASELINE_EVALUATOR)
    assert request == baseline
    expected = {
        A3: "https://issuer-a.example/reports/undeclared-extension.jwt",
        A4: "https://issuer-a.example/reports/baseline.jwt",
        A5: "https://issuer-a.example/reports/decision-as-report.jwt",
    }[ident]
    assert [entry["id"] for entry in reports] == [expected]
    if ident == A4:
        assert reports == baseline_reports
    else:
        (entry,) = reports
        name = expected.rsplit("/", 1)[1]
        signed = (_dir(generated, ident) / "reports" / name).read_bytes()
        assert entry["digest"] == {"algorithm": "sha-256", "value": _sha256(signed)}
        assert {**entry, "path": f"reports/{name}"} in _index(generated, ident)


# AC-2 ------------------------------------------------------------------------------------------


def test_a1_is_the_full_decision_without_request(generated: Path) -> None:
    """AC-2: A1 equals the PROJ-14 full decision with exactly the member ``request`` removed."""
    full = parse_json((_dir(generated, FULL_DECISION) / "decision.json").read_bytes())
    changed = parse_json((_dir(generated, A1) / "decision.json").read_bytes())
    assert isinstance(full, dict) and isinstance(changed, dict)
    assert "request" in full and "request" not in changed
    expected = {name: value for name, value in full.items() if name != "request"}
    assert list(changed) == list(expected)
    assert changed == expected


def test_a2_is_the_baseline_profile_with_an_imports_member(generated: Path) -> None:
    """AC-2: A2 equals the baseline profile plus one last member ``imports``: an array with one
    ArtifactRef that pins another profile by its real digest."""
    baseline = parse_json((_dir(generated, BASELINE_EVALUATOR) / "profile.json").read_bytes())
    changed = parse_json((_dir(generated, A2) / "profile.json").read_bytes())
    assert isinstance(baseline, dict) and isinstance(changed, dict)
    assert list(changed) == [*baseline, "imports"]
    assert {name: value for name, value in changed.items() if name != "imports"} == baseline
    (imported,) = changed["imports"]
    other = (_dir(generated, A2) / "imported-profile.json").read_bytes()
    other_value = json.loads(other)
    assert other_value["type"] == "FitnessProfile"
    assert other_value["id"] != baseline["id"]
    assert imported == {
        "id": other_value["id"],
        "digest": {"algorithm": "sha-256", "value": _sha256(other)},
    }
    assert "imports" not in other_value


# AC-3 ------------------------------------------------------------------------------------------


def _baseline_credential(root: Path) -> Json:
    return _jws(_dir(root, BASELINE_EVALUATOR) / "reports" / "baseline.jwt")[1]


def test_a3_body_differs_only_by_the_undeclared_coverage(generated: Path) -> None:
    """AC-3: the signed body is the baseline body with only ``coverage`` changed to E1 sampled
    coverage, and nothing declares E1; the credential changes only its id."""
    _, credential, _ = _jws(_dir(generated, A3) / "reports" / "undeclared-extension.jwt")
    baseline = _baseline_credential(generated)
    body = credential["credentialSubject"]["offReport"]
    base_body = baseline["credentialSubject"]["offReport"]
    assert list(body) == list(base_body)
    assert [name for name in body if body[name] != base_body[name]] == ["coverage"]
    coverage = body["coverage"]
    assert coverage["kind"] == "sampled"
    assert set(coverage) == {"kind", "samplingPlan"}
    plan = coverage["samplingPlan"]
    assert set(plan) == {"id", "digest"} and re.fullmatch(r"[0-9a-f]{64}", plan["digest"]["value"])
    assert "requiredExtensions" not in body and "requiredExtensions" not in credential
    assert E1 not in json.dumps(credential)
    outer = {name: value for name, value in credential.items() if name != "credentialSubject"}
    base_outer = {name: value for name, value in baseline.items() if name != "credentialSubject"}
    assert {**outer, "id": base_outer["id"]} == base_outer
    assert credential["id"] == "https://issuer-a.example/reports/undeclared-extension"
    subject = dict(credential["credentialSubject"], offReport=base_body)
    assert subject == baseline["credentialSubject"]


def test_a3_record_satisfies_the_requirement_without_the_coverage(generated: Path) -> None:
    """AC-3: with the baseline coverage the body is the baseline body, whose record matches the
    requirement and satisfies its condition (the baseline case expects PASS)."""
    _, credential, _ = _jws(_dir(generated, A3) / "reports" / "undeclared-extension.jwt")
    body = copy.deepcopy(credential["credentialSubject"]["offReport"])
    body["coverage"] = {"kind": "complete"}
    assert jcs(body) == jcs(_baseline_credential(generated)["credentialSubject"]["offReport"])
    profile = _load(_dir(generated, A3) / "profile.json")
    (requirement,) = profile["requirements"]
    (record,) = body["assertions"]
    assert record["definition"] == requirement["statement"]["definition"]
    assert record["parameters"] == requirement["statement"]["parameters"]
    assert record["executionStatus"] == "completed"
    condition = requirement["condition"]
    assert condition["operator"] == "gte"
    value, threshold = record["value"], condition["expected"]
    assert (value["type"], value["unit"]) == (threshold["type"], threshold["unit"])
    assert Decimal(value["value"]) >= Decimal(threshold["value"])
    assert _case(BASELINE_EVALUATOR)["expected"]["requirementResults"][0]["outcome"] == "PASS"


def test_a3_report_is_signed_by_the_trusted_issuer(generated: Path) -> None:
    """The exclusion follows from the undeclared extension alone: the report is authentic."""
    path = _dir(generated, A3) / "reports" / "undeclared-extension.jwt"
    header, _, jws = _jws(path)
    assert json.loads(header)["kid"] == ISSUER_KID
    assert _verifies(generated, A3, jws)


# AC-4 ------------------------------------------------------------------------------------------


def test_a4_indexed_profile_is_a_reformatted_copy_with_its_own_digest(generated: Path) -> None:
    """AC-4: the indexed bytes differ from the pinned original, are JCS-equal to it and carry
    their own digest; the original digest is in no index entry."""
    case_dir = _dir(generated, A4)
    original = (case_dir / "profile.json").read_bytes()
    index = _index(generated, A4)
    entries = [entry for entry in index if entry["id"] == PROFILE_ID]
    assert len(entries) == 1
    (entry,) = entries
    reformatted = (case_dir / entry["path"]).read_bytes()
    assert reformatted != original
    assert jcs(parse_json(reformatted)) == jcs(parse_json(original))
    assert list(json.loads(reformatted)) != list(json.loads(original)), "other member order"
    assert entry["digest"] == {"algorithm": "sha-256", "value": _sha256(reformatted)}
    request = _load(case_dir / "request.json")
    assert request["profile"] == {
        "id": PROFILE_ID,
        "digest": {"algorithm": "sha-256", "value": _sha256(original)},
    }
    assert all(e["digest"]["value"] != _sha256(original) for e in index)
    assert original == (_dir(generated, BASELINE_EVALUATOR) / "profile.json").read_bytes()


def test_a4_reformatted_profile_is_committed_raw() -> None:
    """The reformatted bytes are a raw source, so the generator keeps them byte for byte."""
    manifest = _load(_dir(REPO, A4) / "src" / "manifest.json")["artifacts"]
    (entry,) = [e for e in manifest if e.get("id") == PROFILE_ID]
    assert entry == {
        "id": PROFILE_ID,
        "source": "profile-reformatted.json",
        "output": "profile-reformatted.json",
        "raw": True,
    }
    original = next(e for e in manifest if e["output"] == "profile.json")
    assert original["index"] is False


# AC-5 ------------------------------------------------------------------------------------------


def _verifies(root: Path, ident: str, jws: str) -> bool:
    """Whether ``jws`` verifies with the policy key of its ``kid`` (trusted issuer)."""
    policy = _load(_dir(root, ident) / "trust-policy.json")
    header_segment, payload, signature = jws.split(".")
    kid = json.loads(_b64decode(header_segment))["kid"]
    (jwk,) = [k["key"] for e in policy["trustedIssuers"] for k in e["keys"] if k["id"] == kid]
    raw = _b64decode(signature)
    key = ec.EllipticCurvePublicNumbers(
        int.from_bytes(_b64decode(jwk["x"])), int.from_bytes(_b64decode(jwk["y"])), ec.SECP256R1()
    ).public_key()
    der = encode_dss_signature(int.from_bytes(raw[:32]), int.from_bytes(raw[32:]))
    try:
        key.verify(der, f"{header_segment}.{payload}".encode(), ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def test_a5_payload_is_the_valid_fit_decision_of_proj14(generated: Path) -> None:
    """AC-5: the signed payload is JCS-equal to the PROJ-14 FIT carrier (which the validator
    case ``validator-carrier-decision-fit-001`` expects to be valid), passes the decision schema
    without undefined members, and is a completed FIT decision for the baseline request."""
    _, payload, _ = _jws(_dir(generated, A5) / "reports" / "decision-as-report.jwt")
    carrier = parse_json((_dir(generated, FIT_CARRIER) / "decision.json").read_bytes())
    assert jcs(payload) == jcs(carrier)
    assert _case(FIT_CARRIER)["expected"] == {"valid": True}
    check_schema(DECISION_SCHEMA, payload)
    assert unknown_members(payload, DECISION_SHAPE) == ()
    assert (payload["type"], payload["evaluationStatus"], payload["result"]) == (
        "FitnessDecision",
        "completed",
        "FIT",
    )
    assert payload["errors"] == []
    (result,) = payload["requirementResults"]
    assert (result["outcome"], result["reasons"]) == ("PASS", ["PREDICATE_SATISFIED"])
    baseline_request = (_dir(generated, A5) / "baseline-request.json").read_bytes()
    assert payload["request"] == {
        "id": "https://evaluator.example/requests/baseline",
        "digest": {"algorithm": "sha-256", "value": _sha256(baseline_request)},
    }
    pinned = json.loads(baseline_request)
    assert pinned["subject"] == _load(_dir(generated, A5) / "request.json")["subject"]
    assert pinned["profile"] == _load(_dir(generated, A5) / "request.json")["profile"]


def test_a5_header_is_that_of_a_report_of_the_trusted_issuer(generated: Path) -> None:
    """AC-5: the protected header is byte-identical to the baseline report's (ES256, ``vc+jwt``,
    ``vc``, issuer-a's ``kid``) and the signature verifies with the trusted issuer's key."""
    header, _, jws = _jws(_dir(generated, A5) / "reports" / "decision-as-report.jwt")
    baseline_header, _, _ = _jws(_dir(generated, BASELINE_EVALUATOR) / "reports" / "baseline.jwt")
    assert header == baseline_header
    assert json.loads(header) == {
        "alg": "ES256",
        "typ": "vc+jwt",
        "cty": "vc",
        "kid": ISSUER_KID,
    }
    assert _verifies(generated, A5, jws)
    policy = _load(_dir(generated, A5) / "trust-policy.json")
    issuers = {e["issuer"] for e in policy["trustedIssuers"]}
    assert "https://issuer-a.example" in issuers


def test_a5_decision_source_differs_from_the_fixture_only_in_the_request_pin() -> None:
    """The case source is the FIT fixture; only its request pin names the case's copy of the
    baseline request, because the case's own ``request.json`` pins the decision."""
    fixture = _load(REPO / "fixtures" / "decisions" / "baseline-fit.json")
    source = _load(_dir(REPO, A5) / "src" / "decision.json")
    fixture["request"]["digest"]["value"] = "@digest:baseline-request.json"
    assert source == fixture


def test_signed_inputs_are_never_committed() -> None:
    """New signed inputs are generated (RFC 6979), not committed: Git ignores them."""
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        _dir(REPO, ident).relative_to(REPO).as_posix() + "/reports/" + name
        for ident, name in (
            (A3, "undeclared-extension.jwt"),
            (A4, "baseline.jwt"),
            (A5, "decision-as-report.jwt"),
            (A5, "baseline.jwt"),
        )
    ]
    ignored = subprocess.run(  # noqa: S603 - fixed git command of this test
        [git, "check-ignore", "--no-index", *paths],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.split()
    assert ignored == paths


# AC-6 ------------------------------------------------------------------------------------------


def _sentences(text: str) -> int:
    return len(re.findall(r"[.!?](?=\s+[A-Z§]|$)", text.strip()))


@pytest.mark.parametrize("ident", list(EXPECTED))
def test_spec_refs_and_description(ident: str) -> None:
    """AC-6: specRefs open with the deciding sections; the description states rule and result
    in one or two sentences."""
    case = _case(ident)
    expected, _, deciding = EXPECTED[ident]
    sections = [ref["section"] for ref in case["specRefs"]]
    assert sections[: len(deciding)] == deciding
    assert len(sections) == len(set(sections))
    description = case["description"]
    assert 1 <= _sentences(description) <= 2, description
    for section in deciding:
        assert f"§{section}" in description
    if "valid" in expected:
        codes = [entry["code"] for entry in expected["errors"]["mustInclude"]]
    elif expected["evaluationStatus"] == "error":
        codes = expected["errors"]["mustInclude"]
    else:
        codes = ["NOT_ASSESSABLE", "UNKNOWN", "NO_ADMISSIBLE_EVIDENCE", "INVALID_VALUE"]
    for code in codes:
        assert code in description, code


# AC-10 -----------------------------------------------------------------------------------------


def _statement(ident: str) -> Json:
    statements = _load(REPO / "inventory" / "statements.json")["statements"]
    return next(s for s in statements if s["id"] == ident)


def test_13_7_is_named_by_the_unavailable_input_cases() -> None:
    assert "justification" not in _statement("13-7")
    named = sorted(
        path.parent.name
        for path in (REPO / "cases").glob("*/*/case.json")
        if "13-7" in _load(path).get("statements", [])
    )
    assert named == [
        "evaluator-policy-unavailable-001",
        "evaluator-profile-unavailable-001",
        "evaluator-report-unavailable-001",
    ]
    for ident in named:
        assert "13" in [ref["section"] for ref in _case(ident)["specRefs"]]


def test_2_2_2_is_justified_as_not_observable() -> None:
    assert _statement("2.2-2")["justification"] == {
        "category": "not-observable",
        "reason": "In the core the union of declared extensions is empty; a missing declaration "
        "can only occur together with an extension the core evaluator rejects with "
        "UNSUPPORTED_EXTENSION anyway, so the rule becomes observable in the extension classes.",
    }


@pytest.mark.parametrize("ident", [BASELINE_EVALUATOR, "evaluator-e2e-appendix-a-request-001"])
def test_representative_cases_name_the_runner_checks(ident: str) -> None:
    statements = _case(ident)["statements"]
    assert "11-1" in statements and "11-6" in statements
    assert "11" in [ref["section"] for ref in _case(ident)["specRefs"]]


# AC-11 -----------------------------------------------------------------------------------------


def test_no_core_must_is_a_gap_and_the_gate_is_100() -> None:
    report = coverage_report(REPO)
    gaps = [
        item.statement.id
        for item in report.statements
        if item.status == "gap" and item.statement.cls == "core" and item.statement.level == "MUST"
    ]
    assert gaps == []
    assert report.gate.text == "100.0"
    assert (report.gate.accounted, report.gate.total) == (128, 128)
    setup = _load(REPO / ".factory" / "setup.json")
    assert setup["checks"]["coverage"].endswith("coverage --fail-under 100")


@pytest.mark.parametrize("ident", ["3-2", "4.1-3", "4.3-1", "5.1-4", "11-1", "11-8", "11-6"])
def test_former_gaps_are_covered(ident: str) -> None:
    (item,) = [s for s in coverage_report(REPO).statements if s.statement.id == ident]
    assert item.status == "covered"


# AC-12 -----------------------------------------------------------------------------------------


def test_fake_adapter_passes_the_five_cases(
    generated: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    selection = [arg for ident in EXPECTED for arg in ("--case", ident)]
    outcome = run(capsys, generated, adapter, *selection, report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    summary = load_summary(report_dir)
    assert sorted(case["id"] for case in summary["cases"]) == sorted(EXPECTED)
    assert {case["outcome"] for case in summary["cases"]} == {"passed"}
