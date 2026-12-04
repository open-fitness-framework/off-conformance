"""The core validator cases of object validity per type (PROJ-14) under ``cases/core-validator``.

These tests check the suite's own guarantees for the 121 cases of this feature: ids, types and
expected results (AC-1, AC-4), specRefs and descriptions (AC-2), that every case changes its
named carrier in exactly the one described place (AC-3, on the parsed value), the carriers and
full variants as shared fixtures (AC-5, AC-6), the shape of the extension members (AC-7) and the
committed rule list (AC-8). The expected results come from the specification and are reviewed,
not computed here. The one-place edits below are also what the case sources were written from.
"""

import copy
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from helpers import E2E_MARK
from off_conformance.jsonio import JsonNumber, parse_json
from off_conformance.keys import b64url, derive_key
from off_conformance.strict_json import parse_strict
from runner_support import PROJ15_IDS
from test_core_validator_cases import ID as PROJ8_ID
from test_core_validator_cases import _add, _generated, _ordered, _parent, _remove, uncovered_rules

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-validator"
FIXTURES = REPO / "fixtures"
UNITLESS = "http://qudt.org/vocab/unit/UNITLESS"
E1 = "https://www.open-fitness-framework.org/spec/0.3/extensions/E1"
E3 = "https://www.open-fitness-framework.org/spec/0.3/extensions/E3"

Json = Any
Edit = Callable[[Json], None]
VALUE, TIME = "INVALID_VALUE", "INVALID_TIME"

DEFINITIONS = ("completeness-1", "schema-conformity-1", "schema-conformity-2")
REQUEST_OUTPUTS = (
    ("requests/baseline.json", "request.json"),
    ("profiles/height-completeness.json", "profile.json"),
    ("policies/baseline.json", "trust-policy.json"),
)


@dataclass(frozen=True)
class Carrier:
    """A valid object the cases change: fixture, ``inputs.type``, output, id, defining section
    and the case of group A that validates it unchanged."""

    fixture: str
    kind: str
    output: str
    object_id: str
    section: str
    number: str
    definitions: tuple[str, ...] = ("completeness-1",)
    request: bool = False


CARRIERS: dict[str, Carrier] = {
    "profile": Carrier(
        "profiles/height-completeness.json",
        "FitnessProfile",
        "profile.json",
        "https://profiles.example/roads/height-completeness",
        "5.1",
        "PROJ8-A1",
    ),
    "profile-full": Carrier(
        "profiles/height-completeness-full.json",
        "FitnessProfile",
        "profile.json",
        "https://profiles.example/roads/height-completeness-full",
        "5.1",
        "A5",
    ),
    "definition": Carrier(
        "definitions/completeness-1.json",
        "AssertionDefinition",
        "definition.json",
        "https://definitions.example/completeness/1",
        "7.1",
        "A1",
        (),
    ),
    "definition-test": Carrier(
        "definitions/schema-conformity-1.json",
        "AssertionDefinition",
        "definition.json",
        "https://definitions.example/schema-conformity/1",
        "7.1",
        "A2",
        (),
    ),
    "definition-full": Carrier(
        "definitions/completeness-full-1.json",
        "AssertionDefinition",
        "definition.json",
        "https://definitions.example/completeness-detailed/1",
        "7.1",
        "A6",
        (),
    ),
    "policy": Carrier(
        "policies/baseline.json",
        "TrustPolicy",
        "trust-policy.json",
        "https://policies.example/roads/baseline",
        "8.2",
        "PROJ8-A3",
        DEFINITIONS,
    ),
    "policy-full": Carrier(
        "policies/full.json",
        "TrustPolicy",
        "trust-policy.json",
        "https://policies.example/roads/full",
        "8.2",
        "A7",
        DEFINITIONS,
    ),
    "request": Carrier(
        "requests/baseline.json",
        "EvaluationRequest",
        "request.json",
        "https://evaluator.example/requests/baseline",
        "9",
        "PROJ8-A4",
        DEFINITIONS,
        request=True,
    ),
    "report": Carrier(
        "report-bodies/baseline.json",
        "FitnessReport",
        "report-body.json",
        "https://issuer-a.example/reports/baseline",
        "6.2",
        "PROJ8-A2",
    ),
    "report-full": Carrier(
        "report-bodies/full.json",
        "FitnessReport",
        "report-body.json",
        "https://issuer-a.example/reports/full",
        "6.2",
        "A8",
        ("completeness-1", "schema-conformity-1"),
    ),
    "credential": Carrier(
        "credentials/baseline.credential.json",
        "FitnessReportCredential",
        "credential.json",
        "https://issuer-a.example/reports/baseline",
        "6.1",
        "PROJ8-A5",
    ),
    "decision-fit": Carrier(
        "decisions/baseline-fit.json",
        "FitnessDecision",
        "decision.json",
        "https://evaluator.example/decisions/baseline-fit",
        "11",
        "A3",
        DEFINITIONS,
        request=True,
    ),
    "decision-error": Carrier(
        "decisions/baseline-error.json",
        "FitnessDecision",
        "decision.json",
        "https://evaluator.example/decisions/baseline-error",
        "11",
        "A4",
        DEFINITIONS,
        request=True,
    ),
    "decision-full": Carrier(
        "decisions/full.json",
        "FitnessDecision",
        "decision.json",
        "https://evaluator.example/decisions/full",
        "11",
        "A9",
        DEFINITIONS,
        request=True,
    ),
}
"""Every carrier of this feature: the PROJ-8 carriers, the two definitions, the decision
carriers and the full variants."""


@dataclass(frozen=True)
class Row:
    """One row of the spec's tables: id, carrier, expected code (``None``: valid), pointer,
    the sections ``specRefs`` start with, and the coverage tag (groups B-I)."""

    ident: str
    carrier: str
    code: str | None
    pointer: str | None
    sections: tuple[str, ...]
    tag: str = ""


def _ref(ident: str, label: str) -> Json:
    """An ArtifactRef with the illustrative digest of ``label`` (fixtures/README.md)."""
    import hashlib

    text = f"off-conformance illustrative: {label}".encode()
    return {
        "id": ident,
        "digest": {"algorithm": "sha-256", "value": hashlib.sha256(text).hexdigest()},
    }


EV = "/requirements/0/evidence"
COND = "/requirements/0/condition"
KEY = "/trustedIssuers/0/keys/0"
RR = "/requirements/0"
RESULTS = "/requirementResults/0"
P256_GX = "axfR8uEsQkf4vOblY6RA8ncDfYEt6zOg9KE5RdiYwpY"
P256_GY_PLUS_1 = "T-NC4v4af5uO5-tKfA-eFivOM1drMV7Oy7ZAaDe_UfY"
"""E7: the P-256 base point's x (SEC 2) and its y plus one, a fixed point off the curve."""

SAMPLED = {
    "kind": "sampled",
    "samplingPlan": _ref("https://issuer-a.example/sampling-plans/roads", "roads sampling plan"),
}
SELECTION = {
    "kind": "selection",
    "selector": _ref("https://issuer-a.example/selectors/main-roads", "main roads selector"),
}
STATUS_ENTRY = {
    "id": "https://issuer-a.example/status/2026-06#17",
    "type": "BitstringStatusListEntry",
    "statusPurpose": "revocation",
    "statusListIndex": "17",
    "statusListCredential": "https://issuer-a.example/status/2026-06",
}
VERIFICATION_RESOURCE = {
    "role": "evidence",
    "artifact": _ref("https://issuer-a.example/logs/baseline", "roads checker log baseline"),
    "retrievedFrom": "https://issuer-a.example/logs/baseline.txt",
    "observedAt": "2026-06-15T11:00:00Z",
}
PROOF = {
    "type": "DataIntegrityProof",
    "proofPurpose": "assertionMethod",
    "verificationMethod": "https://issuer-a.example#key-1",
}
ERROR = {"code": "INVALID_PROFILE", "message": "The pinned profile could not be validated."}


def _set(pointer: str, new: Json) -> Edit:
    """Replace the existing member or array element at ``pointer`` by a different value."""

    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        if isinstance(parent, list):
            assert isinstance(key, int) and 0 <= key < len(parent), pointer
        else:
            assert key in parent, pointer
        assert parent[key] != new, "the change must change something"
        parent[key] = copy.deepcopy(new)

    return edit


def _append(pointer: str, item: Json) -> Edit:
    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        parent[key].append(copy.deepcopy(item))

    return edit


def _append_copy(pointer: str, index: int = 0, change: Edit | None = None) -> Edit:
    """Append a copy of element ``index`` (changed by ``change``) to the array at ``pointer``."""

    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        item = copy.deepcopy(parent[key][index])
        if change is not None:
            change(item)
        parent[key].append(item)

    return edit


def _transform(pointer: str, function: Callable[[str], str]) -> Edit:
    """Replace the string at ``pointer`` by ``function`` of it (F3, F4: literal digests)."""

    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        parent[key] = function(parent[key])

    return edit


def _both(*edits: Edit) -> Edit:
    def edit(value: Json) -> None:
        for one in edits:
            one(value)

    return edit


def _private_scalar() -> str:
    return b64url(derive_key("issuer-a").d.to_bytes(32, "big"))


def _add_private_member(value: Json) -> None:
    _add(KEY + "/key/d", _private_scalar())(value)


TABLE: dict[str, Row] = {
    # A. Valid objects
    "A1": Row("validator-carrier-definition-measurement-001", "definition", None, None, ("7.1",)),
    "A2": Row("validator-carrier-definition-test-001", "definition-test", None, None, ("7.1",)),
    "A3": Row("validator-carrier-decision-fit-001", "decision-fit", None, None, ("11",)),
    "A4": Row("validator-carrier-decision-error-001", "decision-error", None, None, ("11",)),
    "A5": Row("validator-full-profile-001", "profile-full", None, None, ("5.1",)),
    "A6": Row("validator-full-definition-001", "definition-full", None, None, ("7.1",)),
    "A7": Row("validator-full-policy-001", "policy-full", None, None, ("8.2",)),
    "A8": Row("validator-full-report-001", "report-full", None, None, ("6.2",)),
    "A9": Row("validator-full-decision-001", "decision-full", None, None, ("11",)),
    "A10": Row(
        "validator-profile-empty-allowed-coverage-001", "profile-full", None, None, ("5.3",)
    ),
    "A11": Row("validator-request-repeated-report-resource-001", "request", None, None, ("9",)),
    "A12": Row("validator-request-no-reports-001", "request", None, None, ("9",)),
    "A13": Row("validator-report-manual-no-tools-001", "report", None, None, ("6.2",)),
    "A14": Row("validator-report-no-started-at-001", "report", None, None, ("6.2",)),
    "A15": Row("validator-credential-no-valid-until-001", "credential", None, None, ("6.1",)),
    # B. Members, versions and extension declarations
    "B1": Row(
        "validator-unknown-member-profile-001",
        "profile",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a profile",
    ),
    "B2": Row(
        "validator-unknown-member-definition-001",
        "definition",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a definition",
    ),
    "B3": Row(
        "validator-unknown-member-policy-001",
        "policy",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a trust policy",
    ),
    "B4": Row(
        "validator-unknown-member-request-001",
        "request",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a request",
    ),
    "B5": Row(
        "validator-unknown-member-report-001",
        "report",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a report body",
    ),
    "B6": Row(
        "validator-unknown-member-credential-001",
        "credential",
        VALUE,
        "/proof",
        ("8.1", "4.1"),
        "proof member in the credential payload",
    ),
    "B7": Row(
        "validator-unknown-member-decision-001",
        "decision-fit",
        VALUE,
        "/note",
        ("4.1",),
        "undefined member in a decision",
    ),
    "B8": Row(
        "validator-unknown-member-nested-001",
        "profile",
        VALUE,
        "/requirements/0/weight",
        ("4.1", "5.2"),
        "undefined member in a requirement",
    ),
    "B9": Row(
        "validator-missing-member-profile-001",
        "profile",
        VALUE,
        None,
        ("5.1",),
        "required profile member purpose",
    ),
    "B10": Row(
        "validator-missing-member-definition-001",
        "definition",
        VALUE,
        None,
        ("7.1",),
        "required definition member indeterminateCases",
    ),
    "B11": Row(
        "validator-missing-member-policy-001",
        "policy",
        VALUE,
        None,
        ("8.2",),
        "required policy member trustedIssuers",
    ),
    "B12": Row(
        "validator-missing-member-request-001",
        "request",
        VALUE,
        None,
        ("9",),
        "required request member evaluatedAt",
    ),
    "B13": Row(
        "validator-missing-member-report-001",
        "report",
        VALUE,
        None,
        ("6.2", "4.5"),
        "required report body member coverage",
    ),
    "B14": Row(
        "validator-missing-member-credential-001",
        "credential",
        VALUE,
        None,
        ("6.1",),
        "required credential member validFrom",
    ),
    "B15": Row(
        "validator-missing-member-decision-001",
        "decision-fit",
        VALUE,
        None,
        ("11",),
        "required decision member limitations",
    ),
    "B16": Row(
        "validator-spec-version-001",
        "profile",
        VALUE,
        "/specVersion",
        ("4.1", "5.1"),
        "specVersion is 0.3-draft",
    ),
    "B17": Row(
        "validator-type-value-001",
        "profile",
        VALUE,
        "/type",
        ("5.1",),
        "type value of the validated type",
    ),
    "B18": Row(
        "validator-required-extensions-empty-001",
        "profile",
        VALUE,
        "/requiredExtensions",
        ("4.1", "5.1"),
        "requiredExtensions is nonempty",
    ),
    "B19": Row(
        "validator-required-extensions-duplicate-001",
        "profile",
        VALUE,
        None,
        ("4.1", "2.2", "5.1"),
        "requiredExtensions without duplicates",
    ),
    "B20": Row(
        "validator-undeclared-extension-profile-001",
        "profile",
        VALUE,
        "/acceptance",
        ("2.2", "4.1", "5.4.1", "5.1"),
        "undeclared E3 member in a profile",
    ),
    "B21": Row(
        "validator-undeclared-extension-report-001",
        "report",
        VALUE,
        None,
        ("2.2", "4.5.1", "6.2"),
        "undeclared E1 coverage in a report body",
    ),
    "B22": Row(
        "validator-undeclared-extension-policy-001",
        "policy",
        VALUE,
        "/allowNoCredentialStatus",
        ("2.2", "4.1", "8.3", "8.2"),
        "undeclared E4 member in a trust policy",
    ),
    "B23": Row(
        "validator-undeclared-extension-credential-001",
        "credential",
        VALUE,
        "/credentialStatus",
        ("2.2", "6.1", "8.3"),
        "undeclared E4 credentialStatus",
    ),
    "B24": Row(
        "validator-undeclared-extension-request-001",
        "request",
        VALUE,
        "/verificationResources",
        ("2.2", "4.1", "9.1", "9"),
        "undeclared E5 member in a request",
    ),
    "B25": Row(
        "validator-local-id-pattern-001",
        "profile",
        VALUE,
        "/requirements/0/id",
        ("4.1", "5.2"),
        "local identifier pattern",
    ),
    # C. Profiles
    "C1": Row(
        "validator-profile-no-requirements-001",
        "profile",
        VALUE,
        "/requirements",
        ("5.4", "5.1"),
        "nonempty requirements",
    ),
    "C2": Row(
        "validator-profile-duplicate-requirement-id-001",
        "profile",
        VALUE,
        None,
        ("5.4", "5.1", "5.2"),
        "unique requirement ids",
    ),
    "C3": Row(
        "validator-profile-missing-condition-001",
        "profile",
        VALUE,
        None,
        ("5.4", "5.2"),
        "requirement condition is required",
    ),
    "C4": Row(
        "validator-profile-operator-token-001",
        "profile",
        VALUE,
        COND + "/operator",
        ("5.2",),
        "condition operator token",
    ),
    "C5": Row(
        "validator-profile-operator-type-001",
        "profile",
        VALUE,
        None,
        ("5.2", "4.2"),
        "operator valid for the expected type",
    ),
    "C6": Row(
        "validator-profile-allowed-issuers-empty-001",
        "profile-full",
        VALUE,
        EV + "/allowedIssuers",
        ("5.3",),
        "nonempty allowedIssuers",
    ),
    "C7": Row(
        "validator-profile-allowed-issuer-http-001",
        "profile-full",
        VALUE,
        EV + "/allowedIssuers/0",
        ("4.1", "5.3"),
        "HTTPS issuer in allowedIssuers",
    ),
    "C8": Row(
        "validator-profile-sampled-coverage-001",
        "profile-full",
        VALUE,
        EV + "/allowedCoverage/0",
        ("5.3", "2.2", "4.5.1"),
        "sampled allowedCoverage without E1",
    ),
    "C9": Row(
        "validator-profile-retrievable-access-001",
        "profile-full",
        VALUE,
        EV + "/evidenceAccess",
        ("5.3", "2.2", "5.3.1"),
        "retrievable evidenceAccess without E2",
    ),
    "C10": Row(
        "validator-profile-evidence-access-token-001",
        "profile-full",
        VALUE,
        EV + "/evidenceAccess",
        ("5.3",),
        "evidenceAccess token",
    ),
    "C11": Row(
        "validator-profile-classification-fraction-001",
        "profile-full",
        VALUE,
        "/classification/priority",
        ("4.1", "5.1"),
        "number rules in classification",
    ),
    # D. Assertion definitions
    "D1": Row(
        "validator-definition-kind-001",
        "definition",
        VALUE,
        "/kind",
        ("7.1",),
        "definition kind token",
    ),
    "D2": Row(
        "validator-definition-value-type-missing-001",
        "definition",
        VALUE,
        None,
        ("7.1",),
        "valueType required for a measurement",
    ),
    "D3": Row(
        "validator-definition-value-type-token-001",
        "definition",
        VALUE,
        "/valueType",
        ("7.1", "4.2"),
        "valueType token",
    ),
    "D4": Row(
        "validator-definition-test-value-type-001",
        "definition-test",
        VALUE,
        "/valueType",
        ("7.1",),
        "valueType only for a measurement",
    ),
    "D5": Row(
        "validator-definition-unit-missing-001",
        "definition",
        VALUE,
        None,
        ("7.1",),
        "unit required for decimal and integer",
    ),
    "D6": Row(
        "validator-definition-test-unit-001",
        "definition-test",
        VALUE,
        "/unit",
        ("7.1",),
        "unit only for decimal and integer measurements",
    ),
    "D7": Row(
        "validator-definition-test-range-001",
        "definition-test",
        VALUE,
        "/range",
        ("7.1",),
        "range only for a measurement",
    ),
    "D8": Row(
        "validator-definition-range-number-001",
        "definition",
        VALUE,
        "/range/minimum",
        ("7.1", "4.2"),
        "range bound in the representation of valueType",
    ),
    "D9": Row(
        "validator-definition-parameter-schema-type-001",
        "definition",
        VALUE,
        "/parameterSchema",
        ("7.1",),
        "parameterSchema is a JSON Schema object",
    ),
    "D10": Row(
        "validator-definition-parameter-schema-invalid-001",
        "definition",
        VALUE,
        None,
        ("7.1",),
        "parameterSchema satisfies the 2020-12 metaschema",
    ),
    "D11": Row(
        "validator-definition-indeterminate-cases-001",
        "definition",
        VALUE,
        "/indeterminateCases",
        ("7.1",),
        "indeterminateCases is an array",
    ),
    # E. Trust policies
    "E1": Row(
        "validator-policy-no-trusted-issuers-001",
        "policy",
        VALUE,
        "/trustedIssuers",
        ("8.2",),
        "nonempty trustedIssuers",
    ),
    "E2": Row(
        "validator-policy-no-keys-001",
        "policy",
        VALUE,
        "/trustedIssuers/0/keys",
        ("8.2",),
        "nonempty keys",
    ),
    "E3": Row(
        "validator-policy-no-allowed-definitions-001",
        "policy",
        VALUE,
        "/trustedIssuers/0/allowedDefinitions",
        ("8.2",),
        "nonempty allowedDefinitions",
    ),
    "E4": Row(
        "validator-policy-algorithm-001",
        "policy",
        VALUE,
        KEY + "/algorithm",
        ("8.2", "8.1"),
        "key algorithm ES256",
    ),
    "E5": Row(
        "validator-policy-key-curve-001",
        "policy",
        VALUE,
        KEY + "/key/crv",
        ("8.2", "8.1"),
        "P-256 key curve",
    ),
    "E6": Row(
        "validator-policy-key-private-001",
        "policy",
        VALUE,
        KEY + "/key/d",
        ("8.2",),
        "public JWK without a private member",
    ),
    "E7": Row(
        "validator-policy-key-off-curve-001", "policy", VALUE, None, ("8.2",), "key point on P-256"
    ),
    "E8": Row(
        "validator-policy-http-key-id-001",
        "policy",
        VALUE,
        KEY + "/id",
        ("4.1", "8.2"),
        "HTTPS key identifier",
    ),
    "E9": Row(
        "validator-policy-allowed-issuers-001",
        "policy",
        VALUE,
        "/allowedIssuers",
        ("5.3", "8.2", "4.1"),
        "allowedIssuers only in a profile",
    ),
    "E10": Row(
        "validator-policy-allowed-methods-empty-001",
        "policy-full",
        VALUE,
        "/allowedMethods",
        ("5.3", "8.2"),
        "nonempty allowedMethods",
    ),
    # F. Requests, references and bindings
    "F1": Row(
        "validator-request-report-digest-conflict-001",
        "request",
        VALUE,
        None,
        ("9",),
        "same report resource id with the same digest",
    ),
    "F2": Row(
        "validator-digest-algorithm-001",
        "request",
        VALUE,
        "/profile/digest/algorithm",
        ("4.3", "9"),
        "digest algorithm sha-256",
    ),
    "F3": Row(
        "validator-digest-uppercase-001",
        "request",
        VALUE,
        "/profile/digest/value",
        ("4.3", "9"),
        "lowercase hexadecimal digest",
    ),
    "F4": Row(
        "validator-digest-length-001",
        "request",
        VALUE,
        "/profile/digest/value",
        ("4.3", "9"),
        "64-character digest",
    ),
    "F5": Row(
        "validator-request-selection-scope-001",
        "request",
        VALUE,
        None,
        ("2.2", "4.5", "4.5.1", "9"),
        "undeclared E1 selection scope",
    ),
    "F6": Row(
        "validator-request-digest-kind-001",
        "request",
        VALUE,
        "/subject/digestKind",
        ("4.4", "9"),
        "digestKind token",
    ),
    # G. Report bodies
    "G1": Row(
        "validator-report-no-assertions-001",
        "report",
        VALUE,
        "/assertions",
        ("6.2",),
        "nonempty assertions",
    ),
    "G2": Row(
        "validator-report-duplicate-record-id-001",
        "report",
        VALUE,
        None,
        ("4.1", "6.3", "6.2"),
        "unique record ids",
    ),
    "G3": Row(
        "validator-report-record-kind-001",
        "report",
        VALUE,
        "/assertions/0/kind",
        ("6.3", "6.2"),
        "record kind token",
    ),
    "G4": Row(
        "validator-report-completed-without-value-001",
        "report",
        VALUE,
        None,
        ("6.3", "6.2"),
        "completed measurement has a value",
    ),
    "G5": Row(
        "validator-report-error-with-value-001",
        "report",
        VALUE,
        None,
        ("6.3", "6.2"),
        "measurement without a value has no value",
    ),
    "G6": Row(
        "validator-report-execution-status-token-001",
        "report",
        VALUE,
        "/assertions/0/executionStatus",
        ("6.3", "6.2"),
        "executionStatus token",
    ),
    "G7": Row(
        "validator-report-test-with-value-001",
        "report-full",
        VALUE,
        "/assertions/1/value",
        ("6.3", "6.2"),
        "test record has no value",
    ),
    "G8": Row(
        "validator-report-test-outcome-token-001",
        "report-full",
        VALUE,
        "/assertions/1/result/outcome",
        ("6.3", "6.2"),
        "EARL outcome token",
    ),
    "G9": Row(
        "validator-report-reason-with-passed-001",
        "report-full",
        VALUE,
        None,
        ("6.3", "6.2"),
        "result reason only with earl:cantTell",
    ),
    "G10": Row(
        "validator-report-reason-token-001",
        "report-full",
        VALUE,
        "/assertions/1/result/reason",
        ("6.3", "6.2"),
        "result reason token",
    ),
    "G11": Row(
        "validator-report-dangling-evidence-001",
        "report-full",
        VALUE,
        "/assertions/0/evidence/0",
        ("6.3", "6.4", "6.2"),
        "evidence reference resolves within the report",
    ),
    "G12": Row(
        "validator-report-duplicate-evidence-id-001",
        "report-full",
        VALUE,
        None,
        ("4.1", "6.4", "6.2"),
        "unique evidence ids",
    ),
    "G13": Row(
        "validator-report-mode-token-001",
        "report",
        VALUE,
        "/assessment/mode",
        ("6.2",),
        "assessment mode token",
    ),
    "G14": Row(
        "validator-report-automatic-without-tools-001",
        "report",
        VALUE,
        None,
        ("6.2",),
        "automatic assessment names a tool",
    ),
    "G15": Row(
        "validator-report-tool-version-empty-001",
        "report",
        VALUE,
        "/assessment/tools/0/version",
        ("6.2",),
        "nonempty tool version",
    ),
    "G16": Row(
        "validator-report-started-after-ended-001",
        "report",
        TIME,
        None,
        ("6.2", "4.1"),
        "startedAt not after endedAt",
    ),
    "G17": Row(
        "validator-report-ended-after-issued-001",
        "report",
        TIME,
        None,
        ("6.2", "4.1"),
        "endedAt not after issuedAt",
    ),
    "G18": Row(
        "validator-report-evidence-role-token-001",
        "report-full",
        VALUE,
        "/evidence/0/role",
        ("6.4", "6.2"),
        "evidence role token",
    ),
    "G19": Row(
        "validator-report-media-type-001",
        "report-full",
        VALUE,
        "/evidence/0/mediaType",
        ("6.4", "6.2"),
        "media type syntax",
    ),
    "G20": Row(
        "validator-report-evidence-http-href-001",
        "report-full",
        VALUE,
        "/evidence/0/href",
        ("4.1", "6.4", "6.2"),
        "HTTPS evidence retrieval link",
    ),
    # H. Credentials
    "H1": Row(
        "validator-credential-context-inline-missing-001",
        "credential",
        VALUE,
        "/@context",
        ("6.1",),
        "inline context entry",
    ),
    "H2": Row(
        "validator-credential-context-v1-001",
        "credential",
        VALUE,
        None,
        ("6.1",),
        "VC v2 context first",
    ),
    "H3": Row(
        "validator-credential-type-order-001",
        "credential",
        VALUE,
        "/type",
        ("6.1",),
        "credential type array",
    ),
    "H4": Row(
        "validator-credential-id-fragment-001",
        "credential",
        VALUE,
        "/id",
        ("6.1",),
        "report identifier without a fragment",
    ),
    "H5": Row(
        "validator-credential-valid-until-equal-001",
        "credential",
        TIME,
        None,
        ("6.1", "4.1"),
        "validUntil later than validFrom",
    ),
    "H6": Row(
        "validator-credential-subject-id-001",
        "credential",
        VALUE,
        None,
        ("6.1",),
        "credentialSubject id equals the snapshotId",
    ),
    "H7": Row(
        "validator-credential-subject-type-001",
        "credential",
        VALUE,
        "/credentialSubject/type",
        ("6.1",),
        "credentialSubject type OffAssetSnapshot",
    ),
    "H8": Row(
        "validator-credential-jwt-claim-001",
        "credential",
        VALUE,
        "/iat",
        ("8.1", "4.1", "6.1"),
        "no registered JWT claims",
    ),
    "H9": Row(
        "validator-credential-invalid-body-001",
        "credential",
        VALUE,
        "/credentialSubject/offReport/assertions",
        ("6.1", "6.2"),
        "embedded report body is valid",
    ),
    # I. Decisions
    "I1": Row(
        "validator-decision-completed-with-errors-001",
        "decision-fit",
        VALUE,
        None,
        ("11",),
        "completed decision has no errors",
    ),
    "I2": Row(
        "validator-decision-error-with-result-001",
        "decision-error",
        VALUE,
        None,
        ("11",),
        "error decision has result null",
    ),
    "I3": Row(
        "validator-decision-completed-null-result-001",
        "decision-fit",
        VALUE,
        None,
        ("11",),
        "completed decision has a result",
    ),
    "I4": Row(
        "validator-decision-error-without-errors-001",
        "decision-error",
        VALUE,
        None,
        ("11",),
        "error decision has an error",
    ),
    "I5": Row(
        "validator-decision-status-token-001",
        "decision-fit",
        VALUE,
        "/evaluationStatus",
        ("11",),
        "evaluationStatus token",
    ),
    "I6": Row(
        "validator-decision-result-token-001",
        "decision-fit",
        VALUE,
        "/result",
        ("11",),
        "decision result token",
    ),
    "I7": Row(
        "validator-decision-unknown-reason-001",
        "decision-fit",
        VALUE,
        RESULTS + "/reasons/0",
        ("11",),
        "closed list of reason codes",
    ),
    "I8": Row(
        "validator-decision-x-code-alone-001",
        "decision-fit",
        VALUE,
        None,
        ("11",),
        "X_ code only in addition to a listed code",
    ),
    "I9": Row(
        "validator-decision-reason-mismatch-001",
        "decision-fit",
        VALUE,
        None,
        ("11",),
        "outcome reason matches the outcome",
    ),
    "I10": Row(
        "validator-decision-empty-reasons-001",
        "decision-fit",
        VALUE,
        RESULTS + "/reasons",
        ("11",),
        "nonempty requirement reasons",
    ),
    "I11": Row(
        "validator-decision-outcome-token-001",
        "decision-fit",
        VALUE,
        RESULTS + "/outcome",
        ("11",),
        "requirement outcome token",
    ),
    "I12": Row(
        "validator-decision-predicate-token-001",
        "decision-fit",
        VALUE,
        RESULTS + "/acceptedTrace/0/predicate",
        ("11",),
        "acceptedTrace predicate token",
    ),
    "I13": Row(
        "validator-decision-excluded-empty-reasons-001",
        "decision-full",
        VALUE,
        RESULTS + "/excludedTrace/0/reasons",
        ("11",),
        "nonempty excludedTrace reasons",
    ),
    "I14": Row(
        "validator-decision-unknown-error-code-001",
        "decision-error",
        VALUE,
        "/errors/0/code",
        ("11",),
        "closed list of error codes",
    ),
}
"""Case number of the PROJ-14 tables → its row."""

EDITS: dict[str, Edit] = {
    "A10": _set(EV + "/allowedCoverage", []),
    "A11": _append_copy("/reportResources"),
    "A12": _set("/reportResources", []),
    "A13": _both(_set("/assessment/mode", "earl:manual"), _set("/assessment/tools", [])),
    "A14": _remove("/assessment/startedAt"),
    "A15": _remove("/validUntil"),
    "B1": _add("/note", "Synthetic note."),
    "B2": _add("/note", "Synthetic note."),
    "B3": _add("/note", "Synthetic note."),
    "B4": _add("/note", "Synthetic note."),
    "B5": _add("/note", "Synthetic note."),
    "B6": _add("/proof", PROOF),
    "B7": _add("/note", "Synthetic note."),
    "B8": _add("/requirements/0/weight", JsonNumber("1")),
    "B9": _remove("/purpose"),
    "B10": _remove("/indeterminateCases"),
    "B11": _remove("/trustedIssuers"),
    "B12": _remove("/evaluatedAt"),
    "B13": _remove("/coverage"),
    "B14": _remove("/validFrom"),
    "B15": _remove("/limitations"),
    "B16": _set("/specVersion", "0.2-draft"),
    "B17": _set("/type", "TrustPolicy"),
    "B18": _add("/requiredExtensions", []),
    "B19": _add("/requiredExtensions", [E3, E3]),
    "B20": _add("/acceptance", {"allOf": [{"requirement": "completeness"}]}),
    "B21": _set("/coverage", SAMPLED),
    "B22": _add("/allowNoCredentialStatus", False),
    "B23": _add("/credentialStatus", STATUS_ENTRY, "validUntil"),
    "B24": _add("/verificationResources", [VERIFICATION_RESOURCE]),
    "B25": _set("/requirements/0/id", "1-completeness"),
    "C1": _set("/requirements", []),
    "C2": _append_copy("/requirements"),
    "C3": _remove(COND),
    "C4": _set(COND + "/operator", "ge"),
    "C5": _set(COND + "/expected", {"type": "boolean", "value": True}),
    "C6": _set(EV + "/allowedIssuers", []),
    "C7": _set(EV + "/allowedIssuers/0", "http://issuer-a.example"),
    "C8": _set(EV + "/allowedCoverage/0", "sampled"),
    "C9": _set(EV + "/evidenceAccess", "retrievable"),
    "C10": _set(EV + "/evidenceAccess", "full"),
    "C11": _set("/classification/priority", JsonNumber("1.5")),
    "D1": _set("/kind", "metric"),
    "D2": _remove("/valueType"),
    "D3": _set("/valueType", "float"),
    "D4": _add("/valueType", "boolean"),
    "D5": _remove("/unit"),
    "D6": _add("/unit", UNITLESS),
    "D7": _add("/range", {"minimum": "0", "maximum": "1"}),
    "D8": _set("/range/minimum", JsonNumber("0")),
    "D9": _set("/parameterSchema", "object"),
    "D10": _set("/parameterSchema/type", JsonNumber("5")),
    "D11": _set("/indeterminateCases", "No indeterminate cases."),
    "E1": _set("/trustedIssuers", []),
    "E2": _set("/trustedIssuers/0/keys", []),
    "E3": _set("/trustedIssuers/0/allowedDefinitions", []),
    "E4": _set(KEY + "/algorithm", "ES384"),
    "E5": _set(KEY + "/key/crv", "P-384"),
    "E6": _add_private_member,
    "E7": _set(KEY + "/key", {"kty": "EC", "crv": "P-256", "x": P256_GX, "y": P256_GY_PLUS_1}),
    "E8": _set(KEY + "/id", "http://issuer-a.example#key-1"),
    "E9": _add("/allowedIssuers", ["https://issuer-a.example"]),
    "E10": _set("/allowedMethods", []),
    "F1": _append_copy(
        "/reportResources",
        change=_set("/digest", _ref("x", "another baseline report")["digest"]),
    ),
    "F2": _set("/profile/digest/algorithm", "sha-512"),
    "F3": _transform("/profile/digest/value", str.upper),
    "F4": _transform("/profile/digest/value", lambda text: text[:63]),
    "F5": _set("/scope", SELECTION),
    "F6": _set("/subject/digestKind", "file"),
    "G1": _set("/assertions", []),
    "G2": _append_copy("/assertions"),
    "G3": _set("/assertions/0/kind", "assessment"),
    "G4": _remove("/assertions/0/value"),
    "G5": _set("/assertions/0/executionStatus", "error"),
    "G6": _set("/assertions/0/executionStatus", "failed"),
    "G7": _add("/assertions/1/value", {"type": "boolean", "value": True}, "result"),
    "G8": _set("/assertions/1/result/outcome", "earl:pass"),
    "G9": _set("/assertions/1/result/outcome", "earl:passed"),
    "G10": _set("/assertions/1/result/reason", "TIMEOUT"),
    "G11": _set("/assertions/0/evidence/0", "missing-log"),
    "G12": _append_copy("/evidence"),
    "G13": _set("/assessment/mode", "earl:auto"),
    "G14": _set("/assessment/tools", []),
    "G15": _set("/assessment/tools/0/version", ""),
    "G16": _set("/assessment/startedAt", "2026-06-10T09:30:00Z"),
    "G17": _set("/assessment/endedAt", "2026-06-10T10:30:00Z"),
    "G18": _set("/evidence/0/role", "data"),
    "G19": _set("/evidence/0/mediaType", "json"),
    "G20": _set("/evidence/0/href", "http://issuer-a.example/logs/baseline.txt"),
    "H1": _set("/@context", ["https://www.w3.org/ns/credentials/v2"]),
    "H2": _set("/@context/0", "https://www.w3.org/2018/credentials/v1"),
    "H3": _set("/type", ["OffFitnessReportCredential", "VerifiableCredential"]),
    "H4": _set("/id", "https://issuer-a.example/reports/baseline#report"),
    "H5": _set("/validUntil", "2026-06-10T10:00:00Z"),
    "H6": _set("/credentialSubject/id", "https://data.example/roads/snapshots/2026-05-01"),
    "H7": _set("/credentialSubject/type", "AssetSnapshot"),
    "H8": _add("/iat", JsonNumber("1781085600"), "validUntil"),
    "H9": _set("/credentialSubject/offReport/assertions", []),
    "I1": _append("/errors", ERROR),
    "I2": _set("/result", "NOT_FIT"),
    "I3": _set("/result", None),
    "I4": _set("/errors", []),
    "I5": _set("/evaluationStatus", "failed"),
    "I6": _set("/result", "FITTING"),
    "I7": _set(RESULTS + "/reasons/0", "UNKNOWN_ISSUER"),
    "I8": _set(RESULTS + "/reasons", ["X_SATISFIED"]),
    "I9": _set(RESULTS + "/reasons/0", "PREDICATE_VIOLATED"),
    "I10": _set(RESULTS + "/reasons", []),
    "I11": _set(RESULTS + "/outcome", "PASSED"),
    "I12": _set(RESULTS + "/acceptedTrace/0/predicate", "UNKNOWN"),
    "I13": _set(RESULTS + "/excludedTrace/0/reasons", []),
    "I14": _set("/errors/0/code", "BAD_PROFILE"),
}
"""The one described change of each case (A10-A15 and B-I), applied to its carrier's parsed
value; number literals are kept as written."""

UNCHANGED = [f"A{n}" for n in range(1, 10)]
CHANGED = [number for number in TABLE if number not in UNCHANGED]
INVALID = [number for number, row in TABLE.items() if row.code is not None]
ADDS_ONE_ELEMENT = {"B19", "C2", "F1", "G2", "G12"}
REMOVES_ONE_MEMBER = {f"B{n}" for n in range(9, 16)} | {"C3", "D2", "D5", "G4"}
PRIVATE_FIXTURE = "policies/private-key-member.json"

RULES: tuple[tuple[str, str], ...] = tuple(
    (f"§{row.sections[0]}: {row.tag}", row.tag) for number, row in TABLE.items() if row.tag
)
"""The committed coverage list (AC-8): one rule per row of groups B to I, named with its
deciding section, with the tag phrase an active case's description must contain."""


def _parse(data: bytes) -> Any:
    """``data`` parsed with number literals kept (the package's reader)."""
    return parse_json(data)


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


def _case_dir(number: str) -> Path:
    return CLASS_DIR / TABLE[number].ident


def _object_bytes(number: str) -> bytes:
    row = TABLE[number]
    return (_generated() / row.ident / CARRIERS[row.carrier].output).read_bytes()


def _carrier_bytes(carrier: str) -> bytes:
    """The generated bytes of ``carrier`` from the case of group A that validates it."""
    spec = CARRIERS[carrier]
    if spec.number.startswith("PROJ8-"):
        ident = PROJ8_ID[spec.number.removeprefix("PROJ8-")]
    else:
        ident = TABLE[spec.number].ident
    return (_generated() / ident / spec.output).read_bytes()


def expected_object(number: str) -> Json:
    """The carrier's parsed value with the case's one change applied."""
    value = _parse(_carrier_bytes(TABLE[number].carrier))
    EDITS[number](value)
    return value


# AC-1, AC-4 ------------------------------------------------------------------------------------


def test_table_has_121_cases_in_the_groups_of_the_spec() -> None:
    groups = {letter: sum(1 for n in TABLE if n[0] == letter) for letter in "ABCDEFGHI"}
    assert groups == {
        "A": 15, "B": 25, "C": 11, "D": 11, "E": 10, "F": 6, "G": 20, "H": 9, "I": 14
    }  # fmt: skip
    assert len({row.ident for row in TABLE.values()}) == 121


def test_core_validator_has_the_164_cases() -> None:
    """AC-1: the 121 ids of this feature and the 43 of PROJ-8 (and the 2 of PROJ-15), nothing
    else."""
    names = sorted(
        path.name
        for path in CLASS_DIR.iterdir()
        if not path.name.startswith(".") and E2E_MARK not in path.name
    )
    proj15 = list(PROJ15_IDS["core-validator"])
    expected = sorted([row.ident for row in TABLE.values()] + list(PROJ8_ID.values()) + proj15)
    assert len(expected) == 166
    assert names == expected


@pytest.mark.parametrize("number", list(TABLE))
def test_status_inputs_and_expected_result(number: str) -> None:
    """AC-1, AC-4: status, ``inputs.type``, the object reference, the index and the expected
    result: one ``mustInclude`` entry with the pointer of the tables, empty ``mustNotInclude``."""
    row = TABLE[number]
    carrier = CARRIERS[row.carrier]
    case = _load(_case_dir(number) / "case.json")
    assert case["id"] == row.ident
    assert case["class"] == "core-validator"
    assert case["status"] == "active"
    assert case["extensions"] == []
    assert case["inputs"]["type"] == carrier.kind
    assert case["inputs"]["object"]["id"] == carrier.object_id
    index = _load(_case_dir(number) / "artifacts.json")["artifacts"]
    assert index == [{**case["inputs"]["object"], "path": carrier.output}], "only the object"
    if row.code is None:
        assert case["expected"] == {"valid": True}
        return
    entry = (
        {"code": row.code} if row.pointer is None else {"code": row.code, "pointer": row.pointer}
    )
    assert case["expected"] == {
        "valid": False,
        "errors": {"mustInclude": [entry], "mustNotInclude": []},
    }


def test_codes_follow_the_tables() -> None:
    """AC-4: INVALID_TIME exactly for G16, G17 and H5; every other invalid case INVALID_VALUE."""
    times = sorted(number for number, row in TABLE.items() if row.code == TIME)
    assert times == ["G16", "G17", "H5"]
    assert all(TABLE[n].code == VALUE for n in INVALID if n not in times)
    assert len(INVALID) == 106


# AC-2 ------------------------------------------------------------------------------------------


def _sentences(text: str) -> int:
    return len(re.findall(r"[.!?](?=\s+[A-Z§]|$)", text.strip()))


@pytest.mark.parametrize("number", list(TABLE))
def test_spec_refs_and_description(number: str) -> None:
    """AC-2: the deciding sections first, the carrier's section included, and a description of
    one or two sentences that names the deciding section and the code (or ``valid``)."""
    row = TABLE[number]
    case = _load(_case_dir(number) / "case.json")
    sections = [ref["section"] for ref in case["specRefs"]]
    assert sections[: len(row.sections)] == list(row.sections)
    assert CARRIERS[row.carrier].section in sections
    assert len(sections) == len(set(sections))
    description = case["description"]
    assert 1 <= _sentences(description) <= 2, description
    assert f"§{sections[0]}" in description
    assert (row.code or "valid") in description
    assert row.tag.lower() in description.replace("`", "").lower()


# AC-3 ------------------------------------------------------------------------------------------


def _differs_in_one_place(number: str, data: bytes) -> bool:
    same: bool = _ordered(_parse(data)) == _ordered(expected_object(number))
    return same


def test_every_case_has_a_defined_change() -> None:
    """AC-3: A1-A9 are the fixtures unchanged; every other case has exactly one edit."""
    assert sorted(EDITS) == sorted(CHANGED)


@pytest.mark.parametrize("number", CHANGED)
def test_case_differs_from_its_carrier_in_one_place(number: str) -> None:
    """AC-3: the object equals its carrier with exactly the one described change, compared on
    the parsed value with number literals and member order."""
    assert _differs_in_one_place(number, _object_bytes(number))


@pytest.mark.parametrize("number", sorted(ADDS_ONE_ELEMENT | REMOVES_ONE_MEMBER))
def test_additions_and_removals_change_one_element(number: str) -> None:
    """AC-3: B19, C2, F1, G2 and G12 add one element; the missing-member cases remove one."""
    carrier = _parse(_carrier_bytes(TABLE[number].carrier))
    changed = _parse(_object_bytes(number))

    def count(value: Json) -> int:
        if isinstance(value, dict):
            return len(value) + sum(count(member) for member in value.values())
        if isinstance(value, list):
            return len(value) + sum(count(item) for item in value)
        return 0

    if number in REMOVES_ONE_MEMBER:
        assert TABLE[number].pointer is None
        assert count(changed) < count(carrier)
    else:
        assert count(changed) > count(carrier)


def test_defect_check_detects_a_second_change() -> None:
    """AC-3: a second change fails the check."""
    data = _object_bytes("I6").replace(
        b'"decidedAt": "2026-06-15T12:00:00Z"', b'"decidedAt": "2026-06-15T12:00:01Z"'
    )
    assert not _differs_in_one_place("I6", data)
    data = _object_bytes("C11").replace(b'"priority": 1.5', b'"priority": 1.50')
    assert not _differs_in_one_place("C11", data), "a changed number literal is a difference"


@pytest.mark.parametrize("number", list(TABLE))
def test_objects_are_strict_json(number: str) -> None:
    """The defects of this feature are in values, never in the JSON itself (§4.1 is PROJ-8)."""
    assert parse_strict(_object_bytes(number)).problems == ()


def test_sources_are_the_carrier_with_the_change() -> None:
    """The changed cases have their own source; group A validates the shared fixtures."""
    for number, row in TABLE.items():
        (entry, *_) = _load(_case_dir(number) / "src" / "manifest.json")["artifacts"]
        assert "raw" not in entry
        if number in UNCHANGED:
            assert entry["source"] == f"fixtures:{CARRIERS[row.carrier].fixture}"
        elif number == "E6":
            assert entry["source"] == f"fixtures:{PRIVATE_FIXTURE}"
        else:
            assert entry["source"] == CARRIERS[row.carrier].output


def test_literal_digests_follow_the_profile() -> None:
    """F3/F4 carry the profile's real digest in uppercase or cut to 63 characters."""
    request = _parse(_carrier_bytes("request"))
    digest = request["profile"]["digest"]["value"]
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert _parse(_object_bytes("F3"))["profile"]["digest"]["value"] == digest.upper()
    assert _parse(_object_bytes("F4"))["profile"]["digest"]["value"] == digest[:63]


def test_e6_has_the_matching_private_scalar_and_e7_is_off_the_curve() -> None:
    """E6: the key's own private scalar, so the JWK is consistent and only ``d`` is wrong. E7:
    the fixed point (base point x, y plus one) does not satisfy the P-256 equation."""
    e6 = _parse(_object_bytes("E6"))["trustedIssuers"][0]["keys"][0]["key"]
    key = derive_key("issuer-a")
    assert (e6["x"], e6["y"], e6["d"]) == (key.x_b64, key.y_b64, _private_scalar())
    p = 2**256 - 2**224 + 2**192 + 2**96 - 1
    b = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B

    def number(text: str) -> int:
        import base64

        return int.from_bytes(base64.urlsafe_b64decode(text + "="), "big")

    gx, gy = number(P256_GX), number(P256_GY_PLUS_1) - 1
    assert (gy * gy - (gx**3 - 3 * gx + b)) % p == 0, "the base point is on the curve"
    assert ((gy + 1) ** 2 - (gx**3 - 3 * gx + b)) % p != 0


def test_private_scalar_is_never_committed() -> None:
    """E6's object is a git-ignored copy of a fixture that holds only the placeholder."""
    fixture = (FIXTURES / PRIVATE_FIXTURE).read_text(encoding="utf-8")
    assert '"d": "@key:issuer-a.d"' in fixture
    assert _private_scalar() not in fixture
    gitignore = (_case_dir("E6") / ".gitignore").read_text(encoding="utf-8")
    assert "/trust-policy.json\n" in gitignore
    for path in REPO.glob("cases/core-validator/*/src/*.json"):
        assert _private_scalar().encode() not in path.read_bytes(), path


# AC-5, AC-6 ------------------------------------------------------------------------------------


def test_carriers_are_documented_shared_fixtures() -> None:
    """AC-5: every carrier and full variant is a fixture listed in fixtures/README.md."""
    readme = (FIXTURES / "README.md").read_text(encoding="utf-8")
    for carrier in CARRIERS.values():
        assert (FIXTURES / carrier.fixture).is_file()
        assert f"`{carrier.fixture}`" in readme, carrier.fixture
    assert f"`{PRIVATE_FIXTURE}`" in readme


def _hosts(value: Json) -> list[str]:
    text = json.dumps(value)
    return re.findall(r"https?://([^/#?\s\"]+)", text)


@pytest.mark.parametrize("carrier", list(CARRIERS))
def test_carrier_values_are_synthetic(carrier: str) -> None:
    """AC-5: every URI of a carrier is under .example or a vocabulary host."""
    allowed = {"www.w3.org", "www.open-fitness-framework.org", "qudt.org"}
    for host in _hosts(_load(FIXTURES / CARRIERS[carrier].fixture)):
        assert host.endswith(".example") or host in allowed, host


@pytest.mark.parametrize("carrier", ["decision-fit", "decision-error", "decision-full"])
def test_decisions_pin_the_baseline_request(carrier: str) -> None:
    """AC-5: the decisions pin the baseline request by digest; ``decidedAt`` equals the
    baseline ``evaluatedAt``."""
    decision = _parse(_carrier_bytes(carrier))
    request_bytes = _carrier_bytes("request")
    import hashlib

    assert decision["request"] == {
        "id": "https://evaluator.example/requests/baseline",
        "digest": {"algorithm": "sha-256", "value": hashlib.sha256(request_bytes).hexdigest()},
    }
    assert decision["decidedAt"] == _parse(request_bytes)["evaluatedAt"]


def test_full_variants_use_every_optional_core_member() -> None:
    """AC-6: each full variant uses the optional core members listed under Carrier Objects."""
    profile = _parse(_carrier_bytes("profile-full"))
    assert isinstance(profile["classification"], dict)
    evidence = profile["requirements"][0]["evidence"]
    assert set(evidence) == {
        "allowedIssuers", "allowedMethods", "maxAssessmentAgeSeconds", "allowedCoverage",
        "evidenceAccess",
    }  # fmt: skip
    assert evidence["allowedCoverage"] == ["complete"]
    assert evidence["evidenceAccess"] == "summary"
    assert evidence["allowedIssuers"] and evidence["allowedMethods"]

    definition = _parse(_carrier_bytes("definition-full"))
    assert definition["kind"] == "measurement"
    assert definition["requiredDetails"] and definition["dependencies"] and definition["dimension"]
    assert "range" in definition

    policy = _parse(_carrier_bytes("policy-full"))
    for member in (
        "allowedMethods",
        "allowedCoverage",
        "maxAssessmentAgeSeconds",
        "evidenceAccess",
    ):
        assert member in policy, member

    report = _parse(_carrier_bytes("report-full"))
    assert "configuration" in report["assessment"] and "corrects" in report
    assert "startedAt" in report["assessment"]
    measured, test, inconclusive = report["assertions"]
    assert measured["kind"] == "measurement" and measured["executionStatus"] == "completed"
    assert "assertedBy" in measured and measured["details"]
    assert measured["evidence"] == [report["evidence"][0]["id"]]
    assert test["kind"] == "test"
    assert test["result"] == {"outcome": "earl:cantTell", "reason": "EXECUTION_ERROR"}
    assert inconclusive["executionStatus"] == "inconclusive" and "value" not in inconclusive
    assert "description" in report["evidence"][0]

    decision = _parse(_carrier_bytes("decision-full"))
    assert (decision["evaluationStatus"], decision["result"]) == ("completed", "NOT_ASSESSABLE")
    (result,) = decision["requirementResults"]
    assert result["outcome"] == "UNKNOWN"
    assert result["reasons"][0] == "NO_ADMISSIBLE_EVIDENCE"
    assert any(reason.startswith("X_") for reason in result["reasons"])
    (excluded,) = result["excludedTrace"]
    assert "assertion" not in excluded and excluded["reasons"] == ["UNTRUSTED_ISSUER"]
    assert decision["limitations"]


def test_decision_carriers_follow_the_spec() -> None:
    """AC-5: the completed FIT and the error carrier as the spec describes them."""
    fit = _parse(_carrier_bytes("decision-fit"))
    (result,) = fit["requirementResults"]
    assert (fit["evaluationStatus"], fit["result"], fit["errors"]) == ("completed", "FIT", [])
    assert (result["id"], result["outcome"], result["reasons"]) == (
        "completeness",
        "PASS",
        ["PREDICATE_SATISFIED"],
    )
    assert result["acceptedTrace"] == [
        {
            "report": "https://issuer-a.example/reports/baseline",
            "assertion": "height-completeness",
            "predicate": "PASS",
        }
    ]
    error = _parse(_carrier_bytes("decision-error"))
    assert (error["evaluationStatus"], error["result"]) == ("error", None)
    assert [entry["code"] for entry in error["errors"]] == ["INVALID_PROFILE"]
    assert error["errors"][0]["message"]


# AC-7 ------------------------------------------------------------------------------------------


def _artifact_ref(value: Json) -> bool:
    return (
        set(value) == {"id", "digest"}
        and set(value["digest"]) == {"algorithm", "value"}
        and value["digest"]["algorithm"] == "sha-256"
        and re.fullmatch(r"[0-9a-f]{64}", value["digest"]["value"]) is not None
    )


def test_extension_members_have_their_extensions_shape() -> None:
    """AC-7: B19 uses the provisional E3 URI; the extension members of B20-B24, C8, C9 and F5
    have the shape of their extension's section, so the missing declaration is the defect."""
    assert _parse(_object_bytes("B19"))["requiredExtensions"] == [E3, E3]
    assert E3.endswith("/spec/0.3/extensions/E3") and E1.endswith("/extensions/E1")

    acceptance = _parse(_object_bytes("B20"))["acceptance"]
    assert acceptance == {"allOf": [{"requirement": "completeness"}]}  # §5.4.1

    coverage = _parse(_object_bytes("B21"))["coverage"]
    assert coverage["kind"] == "sampled" and _artifact_ref(coverage["samplingPlan"])  # §4.5.1

    assert _parse(_object_bytes("B22"))["allowNoCredentialStatus"] is False  # §8.3

    status = _parse(_object_bytes("B23"))["credentialStatus"]
    assert status["type"] == "BitstringStatusListEntry"  # §8.3, Bitstring Status List
    assert status["statusPurpose"] in ("revocation", "suspension")
    assert status["statusListCredential"].startswith("https://issuer-a.example/")
    assert re.fullmatch(r"0|[1-9][0-9]*", status["statusListIndex"])

    (resource,) = _parse(_object_bytes("B24"))["verificationResources"]  # §9.1
    assert set(resource) == {"role", "artifact", "retrievedFrom", "observedAt"}
    assert resource["role"] in ("statusList", "evidence", "other")
    assert _artifact_ref(resource["artifact"])
    assert resource["observedAt"] <= "2026-06-15T12:00:00Z"

    profile = _parse(_object_bytes("C8"))
    assert profile["requirements"][0]["evidence"]["allowedCoverage"] == ["sampled"]  # §5.3
    profile = _parse(_object_bytes("C9"))
    assert profile["requirements"][0]["evidence"]["evidenceAccess"] == "retrievable"  # §5.3.1

    scope = _parse(_object_bytes("F5"))["scope"]
    assert scope["kind"] == "selection" and _artifact_ref(scope["selector"])  # §4.5.1

    for number in ("B20", "B21", "B22", "B23", "B24", "C8", "C9", "F5"):
        value = _parse(_object_bytes(number))
        assert "requiredExtensions" not in value, number
        if number == "B23":
            body = value["credentialSubject"]["offReport"]
            assert "requiredExtensions" not in body


# AC-8 ------------------------------------------------------------------------------------------


def _all_cases() -> list[Json]:
    return [_load(path) for path in sorted(REPO.glob("cases/*/*/case.json"))]


def test_rule_list_has_one_rule_per_row_of_groups_b_to_i() -> None:
    """AC-8: the committed list names 106 distinct rules, each with its section."""
    assert len(RULES) == 106
    assert len({rule for rule, _ in RULES}) == len(RULES)
    assert len({tag.lower() for _, tag in RULES}) == len(RULES)
    assert all(re.match(r"§\d+(\.\d+)*: ", rule) for rule, _ in RULES)


def test_every_rule_is_covered_by_an_active_case() -> None:
    """AC-8: every listed rule appears in at least one active core-validator case."""
    missing = uncovered_rules(_all_cases(), RULES)
    assert not missing, "rules without an active validator case: " + "; ".join(missing)


def test_rule_coverage_names_an_uncovered_rule() -> None:
    """AC-8: a rule whose only case is not active counts as missing and is named."""
    cases = [case for case in _all_cases() if case["id"] != TABLE["E7"].ident]
    disputed = dict(_load(_case_dir("E7") / "case.json"), status="disputed")
    assert uncovered_rules([*cases, disputed], RULES) == ["§8.2: key point on P-256"]


# Committed files -------------------------------------------------------------------------------


def test_committed_outputs_are_not_git_ignored() -> None:
    """The changed objects, case.json, artifacts.json and .gitignore of the 121 cases are
    committed; the copies of shared fixtures (E6's object among them) are not."""
    import shutil

    from test_core_validator_cases import _committed_outputs, _git_ignored

    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        path.relative_to(REPO).as_posix()
        for number in TABLE
        for path in _committed_outputs(_case_dir(number))
    ]
    changed = [n for n in CHANGED if n != "E6"]
    assert len(paths) == 121 * 3 + len(changed)
    assert _git_ignored(git, paths) == []
    copies = [
        f"cases/core-validator/{TABLE[n].ident}/{CARRIERS[TABLE[n].carrier].output}"
        for n in [*UNCHANGED, "E6"]
    ]
    assert _git_ignored(git, copies) == copies
