"""The end-to-end cases from Appendix A and the three guides (PROJ-11 AC-5 to AC-13, EC-3, EC-4).

The 59 cases use the vendored worked examples of the specification. These tests check the ids
against the spec tables, derive every evaluator expectation again from the examples' documented
decisions, check that verifier, issuer and validator cases use the examples' exact bytes, and run
the fake adapter over the whole suite.
"""

import atexit
import base64
import functools
import hashlib
import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pytest
import rfc8785

from helpers import E2E_MARK, copy_sources, statement_sections
from off_conformance.generator import generate_suite
from off_conformance.suite_check import check_suite
from runner_support import (
    APPENDIX_A_COMPLETENESS,
    E2E_PASSED,
    Adapter,
    case_entry,
    full_support_adapter,
    load_summary,
    run,
)

REPO = Path(__file__).resolve().parents[1]
EXAMPLES = REPO / "vendor" / "off-specification" / "examples"
FOLDER = {
    "appendix-a": "appendix-a",
    "inspire": "inspire-road-network",
    "tree-vitality": "tree-vitality-orthoimagery",
    "clinical": "clinical-trial-submission",
}
NAME = {
    "appendix-a": "Appendix A",
    "inspire": "Checking INSPIRE conformity of a road network",
    "tree-vitality": "Selecting orthoimagery for tree-vitality training data",
    "clinical": "Checking clinical trial data before an FDA submission",
}

Json = Any

EVALUATOR: dict[str, tuple[str, str, str, str]] = {
    "A1": ("appendix-a", "request.json", "expected-decision.json", "FIT"),
    "A2": (
        "inspire",
        "requests/2026-03-23-geobasis-tn-ro.json",
        "expected-decisions/2026-03-23-geobasis-tn-ro.json",
        "NOT_FIT",
    ),
    "A3": (
        "inspire",
        "requests/2026-05-15-geobasis-tn-ro.json",
        "expected-decisions/2026-05-15-geobasis-tn-ro.json",
        "FIT",
    ),
    "A4": (
        "tree-vitality",
        "requests/2026-11-16-a.json",
        "expected-decisions/2026-11-16-a.json",
        "NOT_ASSESSABLE",
    ),
    "A5": (
        "tree-vitality",
        "requests/2026-11-16-b.json",
        "expected-decisions/2026-11-16-b.json",
        "NOT_FIT",
    ),
    "A6": (
        "tree-vitality",
        "requests/2026-11-27-a.json",
        "expected-decisions/2026-11-27-a.json",
        "FIT",
    ),
    "A7": (
        "clinical",
        "requests/aur-301-2026-11-13.json",
        "expected-decisions/aur-301-2026-11-13.json",
        "NOT_ASSESSABLE",
    ),
    "A8": (
        "clinical",
        "requests/aur-301-2026-11-20.json",
        "expected-decisions/aur-301-2026-11-20.json",
        "FIT",
    ),
}
"""Spec table A: row → (example, request, documented decision, documented result)."""

EVALUATOR_ID = {
    "A1": "evaluator-e2e-appendix-a-request-001",
    "A2": "evaluator-e2e-inspire-request-2026-03-23-001",
    "A3": "evaluator-e2e-inspire-request-2026-05-15-001",
    "A4": "evaluator-e2e-tree-vitality-request-2026-11-16-a-001",
    "A5": "evaluator-e2e-tree-vitality-request-2026-11-16-b-001",
    "A6": "evaluator-e2e-tree-vitality-request-2026-11-27-a-001",
    "A7": "evaluator-e2e-clinical-request-2026-11-13-001",
    "A8": "evaluator-e2e-clinical-request-2026-11-20-001",
}

REPORTS: dict[str, tuple[str, str, str]] = {
    "1": ("appendix-a", "report.jwt", "report"),
    "2": ("inspire", "reports/geoqa-2026-0311.jwt", "report-geoqa-2026-0311"),
    "3": ("inspire", "reports/netqa-geobasis-tn-ro-2026-03.jwt", "report-netqa-2026-03"),
    "4": ("inspire", "reports/geoqa-2026-0514.jwt", "report-geoqa-2026-0514"),
    "5": ("tree-vitality", "reports/geodata-dop20-harz-2026-02-qa.jwt", "report-geodata-2026-02"),
    "6": (
        "tree-vitality",
        "reports/orbitview-harz-mosaic-2024-07-v1.jwt",
        "report-orbitview-2024-07",
    ),
    "7": ("tree-vitality", "reports/frsl-2026-117.jwt", "report-frsl-2026-117"),
}
"""Spec tables B and C: number → (example, signed report, object part of the id)."""

VALIDATOR: dict[str, tuple[str, str, str]] = {
    "validator-e2e-appendix-a-definition-schema-conformity-001": (
        "appendix-a",
        "definitions/schema-conformity-1.0.json",
        "AssertionDefinition",
    ),
    "validator-e2e-appendix-a-definition-attribute-completeness-001": (
        "appendix-a",
        "definitions/attribute-completeness-1.0.json",
        "AssertionDefinition",
    ),
    "validator-e2e-appendix-a-profile-001": ("appendix-a", "profile.json", "FitnessProfile"),
    "validator-e2e-appendix-a-trust-policy-001": ("appendix-a", "trust-policy.json", "TrustPolicy"),
    "validator-e2e-appendix-a-request-001": ("appendix-a", "request.json", "EvaluationRequest"),
    "validator-e2e-appendix-a-credential-001": (
        "appendix-a",
        "report.credential.json",
        "FitnessReportCredential",
    ),
    "validator-e2e-appendix-a-decision-001": (
        "appendix-a",
        "expected-decision.json",
        "FitnessDecision",
    ),
    **{
        f"validator-e2e-inspire-definition-{name}-001": (
            "inspire",
            f"definitions/{name}-1.0.json",
            "AssertionDefinition",
        )
        for name in (
            "xsd-validity",
            "link-node-connectivity-errors",
            "link-sequence-continuity-errors",
            "network-property-population",
        )
    },
    "validator-e2e-inspire-profile-001": ("inspire", "profile.json", "FitnessProfile"),
    "validator-e2e-inspire-trust-policy-001": ("inspire", "trust-policy.json", "TrustPolicy"),
    **{
        f"validator-e2e-inspire-request-{date}-001": (
            "inspire",
            f"requests/{date}-geobasis-tn-ro.json",
            "EvaluationRequest",
        )
        for date in ("2026-03-23", "2026-05-15")
    },
    "validator-e2e-inspire-credential-geoqa-2026-0311-001": (
        "inspire",
        "reports/geoqa-2026-0311.credential.json",
        "FitnessReportCredential",
    ),
    "validator-e2e-inspire-credential-netqa-2026-03-001": (
        "inspire",
        "reports/netqa-geobasis-tn-ro-2026-03.credential.json",
        "FitnessReportCredential",
    ),
    "validator-e2e-inspire-credential-geoqa-2026-0514-001": (
        "inspire",
        "reports/geoqa-2026-0514.credential.json",
        "FitnessReportCredential",
    ),
    **{
        f"validator-e2e-inspire-decision-{date}-001": (
            "inspire",
            f"expected-decisions/{date}-geobasis-tn-ro.json",
            "FitnessDecision",
        )
        for date in ("2026-03-23", "2026-05-15")
    },
    **{
        f"validator-e2e-tree-vitality-definition-{name}-001": (
            "tree-vitality",
            f"definitions/{name}-1.0.json",
            "AssertionDefinition",
        )
        for name in (
            "aoi-valid-coverage",
            "ground-sample-distance",
            "band-composition",
            "qualifying-campaign-span",
            "qualifying-campaign-max-gap",
            "vitality-class-representation",
        )
    },
    "validator-e2e-tree-vitality-profile-001": ("tree-vitality", "profile.json", "FitnessProfile"),
    "validator-e2e-tree-vitality-trust-policy-001": (
        "tree-vitality",
        "trust-policy.json",
        "TrustPolicy",
    ),
    **{
        f"validator-e2e-tree-vitality-request-{name}-001": (
            "tree-vitality",
            f"requests/{name}.json",
            "EvaluationRequest",
        )
        for name in ("2026-11-16-a", "2026-11-16-b", "2026-11-27-a")
    },
    "validator-e2e-tree-vitality-credential-geodata-2026-02-001": (
        "tree-vitality",
        "reports/geodata-dop20-harz-2026-02-qa.credential.json",
        "FitnessReportCredential",
    ),
    "validator-e2e-tree-vitality-credential-orbitview-2024-07-001": (
        "tree-vitality",
        "reports/orbitview-harz-mosaic-2024-07-v1.credential.json",
        "FitnessReportCredential",
    ),
    "validator-e2e-tree-vitality-credential-frsl-2026-117-001": (
        "tree-vitality",
        "reports/frsl-2026-117.credential.json",
        "FitnessReportCredential",
    ),
    **{
        f"validator-e2e-tree-vitality-decision-{name}-001": (
            "tree-vitality",
            f"expected-decisions/{name}.json",
            "FitnessDecision",
        )
        for name in ("2026-11-16-a", "2026-11-16-b", "2026-11-27-a")
    },
}
"""Spec table D: id → (example, object file, type)."""

SPEC_COUNTS = {"core-evaluator": 8, "core-verifier": 7, "core-issuer": 7, "core-validator": 37}
ALLOWED_SECTIONS = {
    "core-evaluator": {"2.2", "4.4", "7.3", "10.1", "10.2", "10.3", "10.4", "10.5", "11", "15.1"}
    | {"15.2"},
    "core-verifier": {"8.1", "8.2"},
    "core-issuer": {"6.1", "8.1"},
    "core-validator": {"4.1", "5.1", "5.2", "6.1", "6.2", "7.1", "8.2", "9", "11"},
}
"""The sections that decide each class's expected result (AC-11)."""


def _ids() -> dict[str, str]:
    """Every e2e id with its class."""
    ids = {ident: "core-evaluator" for ident in EVALUATOR_ID.values()}
    for example, _report, obj in REPORTS.values():
        ids[f"verifier-e2e-{example}-{obj}-001"] = "core-verifier"
        ids[f"issuer-e2e-{example}-{obj}-001"] = "core-issuer"
    ids.update(dict.fromkeys(VALIDATOR, "core-validator"))
    return ids


IDS = _ids()


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@functools.cache
def _generated() -> Path:
    """A generated copy of the repository's suite (with the git-ignored files)."""
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj11-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root


def _case_dir(ident: str) -> Path:
    return _generated() / "cases" / IDS[ident] / ident


def _case(ident: str) -> Json:
    return _load(_case_dir(ident) / "case.json")


def _artifact(ident: str, ref: Json) -> bytes:
    """The bytes the index entry with the same id and digest as ``ref`` names."""
    case_dir = _case_dir(ident)
    for entry in _load(case_dir / "artifacts.json")["artifacts"]:
        if entry["id"] == ref["id"] and entry["digest"] == ref["digest"]:
            data: bytes = (case_dir / entry["path"]).read_bytes()
            assert _sha256(data) == ref["digest"]["value"]
            return data
    raise AssertionError(f"{ident}: no index entry for {ref['id']}")


def _example_file(example: str, path: str) -> bytes:
    return (EXAMPLES / FOLDER[example] / path).read_bytes()


def _pinned(example: str) -> dict[str, Json]:
    """The example's index entries by path."""
    index = _load(EXAMPLES / FOLDER[example] / "artifacts.json")["artifacts"]
    return {entry["path"]: entry for entry in index}


def _ref(entry: Json) -> Json:
    return {"id": entry["id"], "digest": entry["digest"]}


# AC-5 ------------------------------------------------------------------------------------------


def test_the_suite_has_exactly_the_59_cases() -> None:
    """AC-5: 8 evaluator, 7 verifier, 7 issuer and 37 validator cases, ids from the tables."""
    assert len(IDS) == 59
    for cls, count in SPEC_COUNTS.items():
        found = sorted(
            path.name for path in (REPO / "cases" / cls).iterdir() if E2E_MARK in path.name
        )
        assert found == sorted(ident for ident, c in IDS.items() if c == cls)
        assert len(found) == count == E2E_PASSED[cls]


@pytest.mark.parametrize("ident", sorted(IDS))
def test_id_status_and_extensions(ident: str) -> None:
    """AC-5: ``<class>-e2e-<example>-<object>-001``, active, no extensions."""
    case = _case(ident)
    match = re.fullmatch(
        r"(evaluator|verifier|issuer|validator)-e2e-(appendix-a|inspire|tree-vitality|clinical)"
        r"-[a-z0-9-]+-001",
        ident,
    )
    assert match is not None
    assert case["id"] == ident
    assert case["class"] == IDS[ident] == f"core-{match.group(1)}"
    assert case["status"] == "active"
    assert case["extensions"] == []


# AC-6 to AC-8: evaluator -----------------------------------------------------------------------


def _documented(decision: Json) -> Json:
    """The expectation of a completed case, derived from the documented decision (AC-6)."""
    results = []
    for result in decision["requirementResults"]:
        excluded = []
        for entry in result["excludedTrace"]:
            wanted: Json = {"report": entry["report"]}
            if "assertion" in entry:
                wanted["assertion"] = entry["assertion"]
            wanted["reasons"] = {"mustInclude": entry["reasons"]}
            excluded.append(wanted)
        results.append(
            {
                "id": result["id"],
                "outcome": result["outcome"],
                "reasons": {"mustInclude": result["reasons"]},
                "acceptedTrace": result["acceptedTrace"],
                "excludedTrace": excluded,
            }
        )
    return {
        "evaluationStatus": decision["evaluationStatus"],
        "result": decision["result"],
        "errors": {"mustInclude": decision["errors"]},
        "requirementResults": results,
    }


@pytest.mark.parametrize("row", ["A1", "A2", "A3", "A4", "A5", "A6"])
def test_expectation_is_the_documented_decision(row: str) -> None:
    """AC-6: status, result, outcomes, reasons, exact acceptedTrace and every documented
    excludedTrace entry, with no difference to the case."""
    example, _request, decision_path, result = EVALUATOR[row]
    decision = _load(EXAMPLES / FOLDER[example] / decision_path)
    assert decision["result"] == result
    expected = _case(EVALUATOR_ID[row])["expected"]
    assert expected == _documented(decision)


def test_the_derivation_sees_a_difference() -> None:
    """AC-6: changing one documented reason changes the derived expectation."""
    example, _request, decision_path, _result = EVALUATOR["A2"]
    decision = _load(EXAMPLES / FOLDER[example] / decision_path)
    decision["requirementResults"][1]["excludedTrace"][0]["reasons"] = ["SUBJECT_MISMATCH"]
    assert _case(EVALUATOR_ID["A2"])["expected"] != _documented(decision)


@pytest.mark.parametrize("row", sorted(EVALUATOR))
def test_evaluator_inputs_are_the_examples_bytes(row: str) -> None:
    """The request, the example's trust policy as authorized policy, every published definition
    of the profile as supported, and the example's complete index (EC-4: its own index)."""
    example, request_path, decision_path, _result = EVALUATOR[row]
    ident = EVALUATOR_ID[row]
    case = _case(ident)
    pinned = _pinned(example)
    assert (_case_dir(ident) / "artifacts.json").read_bytes() == _example_file(
        example, "artifacts.json"
    )
    inputs = case["inputs"]
    assert inputs["request"] == _ref(pinned[request_path])
    assert _artifact(ident, inputs["request"]) == _example_file(example, request_path)
    assert inputs["authorizedTrustPolicies"] == [_ref(pinned["trust-policy.json"])]
    profile = _load(EXAMPLES / FOLDER[example] / "profile.json")
    published = {entry["id"]: entry for entry in pinned.values()}
    definitions = []
    for requirement in profile["requirements"]:
        definition = requirement["statement"]["definition"]
        if definition["id"] in published and definition not in definitions:
            definitions.append(definition)
    assert inputs["supportedDefinitions"] == definitions
    assert definitions
    request = _load(EXAMPLES / FOLDER[example] / request_path)
    assert request["profile"] == _ref(pinned["profile.json"])
    for report in request["reportResources"]:
        assert _sha256(_artifact(ident, report)) == report["digest"]["value"]
    if row not in ("A7", "A8"):
        decision = _load(EXAMPLES / FOLDER[example] / decision_path)
        assert decision["request"] == _ref(pinned[request_path])


def test_only_a1_requires_domain_support() -> None:
    """AC-7: A1 names the Appendix A completeness definition; A2 to A8 have none."""
    pinned = _pinned("appendix-a")
    completeness = _ref(pinned["definitions/attribute-completeness-1.0.json"])
    assert completeness["id"] == APPENDIX_A_COMPLETENESS
    assert _case(EVALUATOR_ID["A1"])["requiresDomainSupport"] == [completeness]
    assert "§7.3" in _case(EVALUATOR_ID["A1"])["description"]
    for row in ("A2", "A3", "A4", "A5", "A6", "A7", "A8"):
        assert "requiresDomainSupport" not in _case(EVALUATOR_ID[row])


@pytest.mark.parametrize("row", ["A7", "A8"])
def test_clinical_requests_expect_unsupported_extension(row: str) -> None:
    """AC-8: error, result null, UNSUPPORTED_EXTENSION; the description names E1, E2 and E4
    and the documented decision. The extensions are declared by profile, policy and request."""
    example, request_path, decision_path, documented = EVALUATOR[row]
    case = _case(EVALUATOR_ID[row])
    assert case["expected"] == {
        "evaluationStatus": "error",
        "result": None,
        "errors": {"mustInclude": ["UNSUPPORTED_EXTENSION"]},
    }
    assert "E1, E2 and E4" in case["description"]
    assert f"documented {documented} decision" in case["description"]
    assert _load(EXAMPLES / FOLDER[example] / decision_path)["result"] == documented
    request = _load(EXAMPLES / FOLDER[example] / request_path)
    extensions = {
        f"https://www.open-fitness-framework.org/spec/0.3/extensions/{name}"
        for name in ("E1", "E2", "E4")
    }
    assert set(request["requiredExtensions"]) == extensions
    assert set(_load(EXAMPLES / FOLDER[example] / "trust-policy.json")["requiredExtensions"]) == (
        extensions
    )


# AC-9: verifier and issuer ---------------------------------------------------------------------


@pytest.mark.parametrize("number", sorted(REPORTS))
def test_verifier_uses_the_examples_report_and_policy(number: str) -> None:
    """AC-9: the exact report bytes (the pinned digest) and the example's trust policy."""
    example, report_path, obj = REPORTS[number]
    ident = f"verifier-e2e-{example}-{obj}-001"
    case = _case(ident)
    pinned = _pinned(example)
    assert case["expected"] == {"accepted": True}
    assert case["inputs"]["report"] == _ref(pinned[report_path])
    assert case["inputs"]["trustPolicy"] == _ref(pinned["trust-policy.json"])
    assert _artifact(ident, case["inputs"]["trustPolicy"]) == _example_file(
        example, "trust-policy.json"
    )
    jws = _artifact(ident, case["inputs"]["report"]).decode("ascii")
    payload = jws.split(".")[1]
    credential_path = report_path.removesuffix(".jwt") + ".credential.json"
    if report_path == "report.jwt":
        credential_path = "report.credential.json"
    decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
    assert decoded == rfc8785.dumps(_load(EXAMPLES / FOLDER[example] / credential_path))


def _example_sign(example: str, report_path: str) -> Json:
    manifest = _load(EXAMPLES / FOLDER[example] / "src" / "manifest.json")
    for entry in manifest["artifacts"]:
        if entry["output"] == report_path:
            return {**entry["sign"], "credential": entry["credentialOutput"], "keys": manifest}
    raise AssertionError(report_path)


@pytest.mark.parametrize("number", sorted(REPORTS))
def test_issuer_uses_the_examples_credential_and_key(number: str) -> None:
    """AC-9: body, id, issuer, validity times and kid of the credential, the published key; the
    expected payload is byte-identical to the example's credential after JCS."""
    example, report_path, obj = REPORTS[number]
    ident = f"issuer-e2e-{example}-{obj}-001"
    case = _case(ident)
    sign = _example_sign(example, report_path)
    credential_bytes = _example_file(example, sign["credential"])
    credential = json.loads(credential_bytes)
    inputs = case["inputs"]
    assert (
        json.loads(_artifact(ident, inputs["reportBody"]))
        == (credential["credentialSubject"]["offReport"])
    )
    for name in ("id", "issuer", "validFrom", "validUntil"):
        assert inputs[name] == credential[name]
    assert inputs["kid"] == sign["kid"]
    key_file = sign["keys"]["keys"][sign["key"]]
    assert _artifact(ident, inputs["privateKey"]) == _example_file(example, f"src/{key_file}")
    assert case["expected"]["protectedHeader"] == {
        "alg": "ES256",
        "typ": "vc+jwt",
        "cty": "vc",
        "kid": sign["kid"],
    }
    payload = _artifact(ident, case["expected"]["payload"])
    assert payload == credential_bytes
    assert rfc8785.dumps(json.loads(payload)) == rfc8785.dumps(credential)


# AC-10: validator ------------------------------------------------------------------------------


def test_every_object_of_the_core_examples_has_one_validator_case() -> None:
    """AC-10: every definition, profile, policy, request, credential and documented decision of
    the three core examples, read from their manifests, has exactly one validator case."""
    expected: set[tuple[str, str]] = set()
    for example in ("appendix-a", "inspire", "tree-vitality"):
        manifest = _load(EXAMPLES / FOLDER[example] / "src" / "manifest.json")
        for entry in manifest["artifacts"]:
            path = entry.get("credentialOutput", entry["output"])
            expected.add((example, path))
    found = [(example, path) for example, path, _type in VALIDATOR.values()]
    assert len(found) == len(set(found)) == len(expected) == 37
    assert set(found) == expected


@pytest.mark.parametrize("ident", sorted(VALIDATOR))
def test_validator_case_uses_the_object_with_its_type(ident: str) -> None:
    """AC-10: the exact object bytes, the matching type, valid."""
    example, path, kind = VALIDATOR[ident]
    case = _case(ident)
    assert case["inputs"]["type"] == kind
    assert case["expected"] == {"valid": True}
    data = _artifact(ident, case["inputs"]["object"])
    assert data == _example_file(example, path)
    document = json.loads(data)
    if kind == "FitnessReportCredential":
        assert case["inputs"]["object"]["id"] == document["id"]
        assert "OffFitnessReportCredential" in document["type"]
    else:
        assert document["type"] == kind


# AC-11 -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("ident", sorted(IDS))
def test_spec_refs_and_description(ident: str) -> None:
    """AC-11: specRefs name the deciding sections; the description names the example in one or
    two sentences."""
    case = _case(ident)
    sections = {ref["section"] for ref in case["specRefs"]}
    assert sections
    assert sections <= ALLOWED_SECTIONS[case["class"]] | statement_sections(case)
    example = re.match(r"[a-z]+-e2e-(appendix-a|inspire|tree-vitality|clinical)-", ident)
    assert example is not None
    assert NAME[example.group(1)] in case["description"]
    sentences = re.findall(r"[.!?](?:\s|$)", case["description"])
    assert 1 <= len(sentences) <= 2, case["description"]
    assert 0 < len(case["title"]) <= 200


# AC-12, AC-13, EC-3 ----------------------------------------------------------------------------


def test_check_passes_on_the_e2e_cases() -> None:
    """AC-12: check (regeneration, rules, index digests) has no finding for the 59 cases."""
    result = check_suite(_generated(), sorted(IDS))
    assert result.findings == ()
    assert result.total == 59


def test_fake_adapter_passes_all_59_and_every_other_case(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-13: with the plug-in for the Appendix A definition, every case of the suite passes."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(capsys, _generated(), adapter, "--jobs", "4", report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    summary = load_summary(report_dir)
    outcomes = {case["id"]: case["outcome"] for case in summary["cases"]}
    assert all(outcomes[ident] == "passed" for ident in IDS)
    for totals in summary["classes"].values():
        assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0


def test_a1_is_skipped_without_the_domain_plug_in(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """EC-3: an adapter without the Appendix A definition skips A1 ("definition support")."""
    adapter = Adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    selected = [arg for ident in EVALUATOR_ID.values() for arg in ("--case", ident)]
    outcome = run(capsys, _generated(), adapter, *selected, report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    entry = case_entry(report_dir, EVALUATOR_ID["A1"])
    assert entry["outcome"] == "skipped"
    assert entry["skipReason"].startswith("definition support")
    assert APPENDIX_A_COMPLETENESS in entry["skipReason"]
    assert load_summary(report_dir)["classes"]["core-evaluator"]["passed"] == 7


def test_same_artifact_ids_across_examples_do_not_conflict() -> None:
    """EC-4: every case has its own index; within one, no (id, digest) pair repeats."""
    for ident in IDS:
        entries = _load(_case_dir(ident) / "artifacts.json")["artifacts"]
        pairs = [(entry["id"], entry["digest"]["value"]) for entry in entries]
        assert len(pairs) == len(set(pairs)), ident
