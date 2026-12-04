"""The core validator cases of OFF §4.1 and §4.2 (PROJ-8) under ``cases/core-validator``.

These tests check the suite's own guarantees: the 43 ids and their expected results, that every
case changes one of the five valid carrier objects (A1-A5) in exactly its one described place
(on the bytes for the JSON-level defects of group B, on the parsed value otherwise), that the
byte-level sources are raw and contain their defect, and that every rule of §4.1 and §4.2 this
feature covers has an active case. The expected results come from the specification and are
reviewed, not computed here.
"""

import atexit
import copy
import functools
import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from helpers import copy_sources, is_e2e
from off_conformance.generator import generate_suite
from off_conformance.jsonio import JsonNumber, parse_json
from off_conformance.strict_json import parse_strict
from runner_support import E2E_PASSED, PROJ15_PASSED, full_support_adapter, load_summary, run

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-validator"
UNITLESS = "http://qudt.org/vocab/unit/UNITLESS"

Json = Any

CARRIERS: dict[str, tuple[str, str, str, str]] = {
    "profile": (
        "A1",
        "FitnessProfile",
        "profile.json",
        "https://profiles.example/roads/height-completeness",
    ),
    "report": (
        "A2",
        "FitnessReport",
        "report-body.json",
        "https://issuer-a.example/reports/baseline",
    ),
    "policy": ("A3", "TrustPolicy", "trust-policy.json", "https://policies.example/roads/baseline"),
    "request": (
        "A4",
        "EvaluationRequest",
        "request.json",
        "https://evaluator.example/requests/baseline",
    ),
    "credential": (
        "A5",
        "FitnessReportCredential",
        "credential.json",
        "https://issuer-a.example/reports/baseline",
    ),
}
"""Carrier → its case number, ``inputs.type``, object file and object ArtifactRef id."""

CARRIER_SECTION = {"profile": "5.1", "report": "6.2", "policy": "8.2", "request": "9"}
CARRIER_SECTION["credential"] = "6.1"
"""The section that defines each carrier object."""

VALUE, TIME = "INVALID_VALUE", "INVALID_TIME"
COND = "/requirements/0/condition/expected"
REC = "/assertions/0/value"
PARAM = "/requirements/0/statement/parameters/sampleSize"
DETAILS = "/assertions/0/details/recordCount"

TABLE: dict[str, tuple[str, str, str | None, str | None]] = {
    "A1": ("validator-carrier-profile-001", "profile", None, None),
    "A2": ("validator-carrier-report-001", "report", None, None),
    "A3": ("validator-carrier-policy-001", "policy", None, None),
    "A4": ("validator-carrier-request-001", "request", None, None),
    "A5": ("validator-carrier-credential-001", "credential", None, None),
    "B1": ("validator-json-duplicate-member-001", "profile", VALUE, None),
    "B2": ("validator-json-duplicate-nested-member-001", "profile", VALUE, None),
    "B3": ("validator-json-nan-001", "profile", VALUE, None),
    "B4": ("validator-json-infinity-001", "profile", VALUE, None),
    "B5": ("validator-json-invalid-utf8-001", "profile", VALUE, None),
    "B6": ("validator-json-lone-surrogate-001", "profile", VALUE, None),
    "B7": ("validator-json-bom-001", "profile", VALUE, None),
    "B8": ("validator-json-top-level-array-001", "profile", VALUE, None),
    "B9": ("validator-json-trailing-content-001", "profile", VALUE, None),
    "C1": ("validator-decimal-exponent-001", "profile", VALUE, COND + "/value"),
    "C2": ("validator-decimal-plus-001", "profile", VALUE, COND + "/value"),
    "C3": ("validator-decimal-leading-zero-001", "profile", VALUE, COND + "/value"),
    "C4": ("validator-decimal-no-integer-part-001", "profile", VALUE, COND + "/value"),
    "C5": ("validator-decimal-no-fraction-digits-001", "profile", VALUE, COND + "/value"),
    "C6": ("validator-decimal-negative-zero-001", "profile", VALUE, COND + "/value"),
    "C7": ("validator-integer-negative-zero-001", "report", VALUE, REC + "/value"),
    "C8": ("validator-integer-fraction-001", "report", VALUE, REC + "/value"),
    "C9": ("validator-unit-missing-001", "profile", VALUE, None),
    "C10": ("validator-unit-relative-001", "profile", VALUE, COND + "/unit"),
    "C11": ("validator-iri-non-ascii-001", "report", VALUE, REC + "/value"),
    "C12": ("validator-boolean-as-string-001", "report", VALUE, REC + "/value"),
    "C13": ("validator-decimal-trailing-zeros-001", "profile", None, None),
    "D1": ("validator-parameter-fraction-001", "profile", VALUE, PARAM),
    "D2": ("validator-parameter-exponent-001", "profile", VALUE, PARAM),
    "D3": ("validator-parameter-negative-zero-001", "profile", VALUE, PARAM),
    "D4": ("validator-details-out-of-range-001", "report", VALUE, DETAILS),
    "D5": ("validator-details-max-integer-001", "report", None, None),
    "E1": ("validator-timestamp-fraction-001", "request", TIME, "/evaluatedAt"),
    "E2": ("validator-timestamp-offset-001", "request", TIME, "/evaluatedAt"),
    "E3": ("validator-timestamp-lowercase-z-001", "request", TIME, "/evaluatedAt"),
    "E4": ("validator-timestamp-second-60-001", "request", TIME, "/evaluatedAt"),
    "E5": ("validator-timestamp-february-30-001", "request", TIME, "/evaluatedAt"),
    "E6": ("validator-duration-negative-001", "policy", TIME, "/maxAssessmentAgeSeconds"),
    "E7": ("validator-duration-fraction-001", "policy", TIME, "/maxAssessmentAgeSeconds"),
    "F1": ("validator-uri-relative-001", "profile", VALUE, "/id"),
    "F2": ("validator-http-issuer-001", "credential", VALUE, "/issuer"),
    "F3": ("validator-http-report-id-001", "credential", VALUE, "/id"),
    "F4": ("validator-kid-fragment-001", "policy", None, None),
}
"""Case number of the PROJ-8 tables → case id, carrier, expected code (``None``: valid) and
pointer."""

ID = {number: ident for number, (ident, _, _, _) in TABLE.items()}
BYTE_LEVEL = [f"B{n}" for n in range(1, 10)]
VALUE_LEVEL = [n for n in TABLE if n[0] in "CDEF"]

RULES: tuple[tuple[str, str], ...] = (
    ("§4.1: duplicate member names", "duplicate member"),
    ("§4.1: non-finite numbers", "non-finite number"),
    ("§4.1: invalid Unicode", "invalid Unicode"),
    ("§4.1: UTF-8 JSON without a byte order mark", "byte order mark"),
    ("§4.1: a core object is a JSON object", "top-level value that is not an object"),
    ("§4.1: trailing content", "trailing content"),
    ("§4.2: decimal grammar", "decimal grammar"),
    ("§4.2: integer grammar", "integer grammar"),
    ("§4.2: negative zero", "negative zero"),
    ("§4.2: missing units", "missing unit"),
    ("§4.2: relative units", "relative unit"),
    ("§4.2: non-ASCII iri values", "non-ASCII iri"),
    ("§4.1: numbers in parameters", "number in parameters"),
    ("§4.1: numbers in details", "number in details"),
    ("§4.2: timestamp form", "timestamp form"),
    ("§4.2: durations", "duration rule"),
    ("§4.1: absolute URIs", "absolute URI"),
    ("§4.1: HTTPS identifiers", "HTTPS identifier"),
)
"""The committed coverage list (AC-6): each rule of §4.1 and §4.2 this feature covers, with the
tag phrase an active case's description must contain."""

ALLOWED_HOSTS = {"www.w3.org", "www.open-fitness-framework.org", "qudt.org"}


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


@functools.cache
def _generated() -> Path:
    """The class directory of a generated copy of the suite, with the git-ignored copies."""
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj8-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root / "cases" / "core-validator"


def _case(number: str) -> Json:
    return _load(_generated() / ID[number] / "case.json")


def _object_bytes(number: str) -> bytes:
    carrier = TABLE[number][1]
    return (_generated() / ID[number] / CARRIERS[carrier][2]).read_bytes()


def _carrier_bytes(number: str) -> bytes:
    carrier = TABLE[number][1]
    return _object_bytes(CARRIERS[carrier][0])


# AC-1, AC-5 ------------------------------------------------------------------------------------


def test_core_validator_has_the_43_cases() -> None:
    """AC-1: the 43 ids of the tables (A1-A5 included) are in the class directory; the other
    cases there are those of PROJ-14 (``test_core_validator_objects.py``)."""
    names = {path.name for path in CLASS_DIR.iterdir() if not path.name.startswith(".")}
    assert len(TABLE) == 43
    assert set(ID.values()) <= names


@pytest.mark.parametrize("number", list(TABLE))
def test_status_inputs_and_expected_result(number: str) -> None:
    """AC-1, AC-5: status, ``inputs.type``, the object reference and the expected result."""
    ident, carrier, code, pointer = TABLE[number]
    _, kind, output, object_id = CARRIERS[carrier]
    case = _load(CLASS_DIR / ident / "case.json")
    assert case["id"] == ident
    assert case["class"] == "core-validator"
    assert case["status"] == "active"
    assert case["extensions"] == []
    assert case["inputs"]["type"] == kind
    assert case["inputs"]["object"]["id"] == object_id
    index = _load(CLASS_DIR / ident / "artifacts.json")["artifacts"]
    assert index == [{**case["inputs"]["object"], "path": output}], "only the object is indexed"
    if code is None:
        assert case["expected"] == {"valid": True}
        return
    entry = {"code": code} if pointer is None else {"code": code, "pointer": pointer}
    assert case["expected"] == {
        "valid": False,
        "errors": {"mustInclude": [entry], "mustNotInclude": []},
    }


def test_codes_by_group() -> None:
    """AC-5: INVALID_VALUE for B, C, D, F; INVALID_TIME for E; no pointer for B and C9."""
    for number, (_, _, code, pointer) in TABLE.items():
        if code is None:
            continue
        assert code == (TIME if number[0] == "E" else VALUE), number
        assert (pointer is None) == (number[0] == "B" or number == "C9"), number


# AC-2 ------------------------------------------------------------------------------------------


def _sentences(text: str) -> int:
    return len(re.findall(r"[.!?](?=\s+[A-Z§]|$)", text.strip()))


@pytest.mark.parametrize("number", list(TABLE))
def test_spec_refs_and_description(number: str) -> None:
    """AC-2: §4.1 or §4.2 first, the carrier's section, and a description of one or two
    sentences that names the deciding section and, for an invalid case, the code."""
    case = _load(CLASS_DIR / ID[number] / "case.json")
    sections = [ref["section"] for ref in case["specRefs"]]
    assert sections[0] == ("4.2" if number[0] in "CE" else "4.1")
    assert CARRIER_SECTION[TABLE[number][1]] in sections
    assert len(sections) == len(set(sections))
    description = case["description"]
    assert 1 <= _sentences(description) <= 2, description
    assert f"§{sections[0]}" in description
    code = TABLE[number][2]
    assert (code or "valid") in description


# AC-3 ------------------------------------------------------------------------------------------

ByteEdit = Callable[[bytes], bytes]
ValueEdit = Callable[[Json], None]


def _replace_once(old: bytes, new: bytes) -> ByteEdit:
    def edit(data: bytes) -> bytes:
        assert data.count(old) == 1, old
        return data.replace(old, new)

    return edit


def _wrap(data: bytes) -> bytes:
    assert data.endswith(b"}\n")
    return b"[" + data[:-1] + b"]\n"


VERSION = b'\n  "version": "1",\n'
DESCRIPTION = b'\n      "description": "At least 0.98 of the road records have a height.",\n'
PARAMETERS = b'"attribute": "height"\n'
NAME = b'"name": "Road heights"'


def _parameter(literal: bytes) -> ByteEdit:
    return _replace_once(
        PARAMETERS, b'"attribute": "height",\n          "sampleSize": ' + literal + b"\n"
    )


BYTE_EDITS: dict[str, ByteEdit] = {
    "B1": _replace_once(VERSION, VERSION + VERSION[1:]),
    "B2": _replace_once(DESCRIPTION, DESCRIPTION + DESCRIPTION[1:]),
    "B3": _parameter(b"NaN"),
    "B4": _parameter(b"Infinity"),
    "B5": _replace_once(NAME, b'"name": "Road heights\xff"'),
    "B6": _replace_once(NAME, b'"name": "Road heights\\ud800"'),
    "B7": lambda data: b"\xef\xbb\xbf" + data,
    "B8": _wrap,
    "B9": lambda data: data + b"{}\n",
}
"""The one described byte-level change of each B case, applied to carrier A1's bytes."""


def _parent(value: Json, pointer: str) -> tuple[Json, str | int]:
    tokens = pointer.split("/")[1:]
    for token in tokens[:-1]:
        value = value[int(token)] if isinstance(value, list) else value[token]
    last = tokens[-1]
    return value, (int(last) if isinstance(value, list) else last)


def _set(pointer: str, new: Json) -> ValueEdit:
    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        assert key in parent, pointer
        assert parent[key] != new, "the change must change something"
        parent[key] = new

    return edit


def _add(pointer: str, new: Json, after: str | None = None) -> ValueEdit:
    """Add a member that the carrier does not have (``after``: insert behind that member)."""

    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        assert key not in parent, pointer
        items = list(parent.items())
        position = len(items) if after is None else [n for n, _ in items].index(after) + 1
        items.insert(position, (key, new))
        parent.clear()
        parent.update(items)

    return edit


def _remove(pointer: str) -> ValueEdit:
    def edit(value: Json) -> None:
        parent, key = _parent(value, pointer)
        del parent[key]

    return edit


def _record_value(kind: str, text: str, unit: bool) -> ValueEdit:
    return _set(REC, {"type": kind, "value": text, **({"unit": UNITLESS} if unit else {})})


VALUE_EDITS: dict[str, ValueEdit] = {
    "C1": _set(COND + "/value", "9.8e-1"),
    "C2": _set(COND + "/value", "+0.98"),
    "C3": _set(COND + "/value", "00.98"),
    "C4": _set(COND + "/value", ".98"),
    "C5": _set(COND + "/value", "0."),
    "C6": _set(COND + "/value", "-0"),
    "C7": _record_value("integer", "-0", unit=True),
    "C8": _record_value("integer", "5.0", unit=True),
    "C9": _remove(COND + "/unit"),
    "C10": _set(COND + "/unit", "m"),
    "C11": _record_value("iri", "https://data.example/straße", unit=False),
    "C12": _record_value("boolean", "true", unit=False),
    "C13": _set(COND + "/value", "0.980"),
    "D1": _add(PARAM, JsonNumber("5.0")),
    "D2": _add(PARAM, JsonNumber("1e2")),
    "D3": _add(PARAM, JsonNumber("-0")),
    "D4": _add("/assertions/0/details", {"recordCount": JsonNumber("9007199254740992")}, "value"),
    "D5": _add("/assertions/0/details", {"recordCount": JsonNumber("9007199254740991")}, "value"),
    "E1": _set("/evaluatedAt", "2026-06-15T12:00:00.000Z"),
    "E2": _set("/evaluatedAt", "2026-06-15T13:00:00+01:00"),
    "E3": _set("/evaluatedAt", "2026-06-15T12:00:00z"),
    "E4": _set("/evaluatedAt", "2026-06-15T12:00:60Z"),
    "E5": _set("/evaluatedAt", "2026-02-30T12:00:00Z"),
    "E6": _set("/maxAssessmentAgeSeconds", JsonNumber("-1")),
    "E7": _set("/maxAssessmentAgeSeconds", JsonNumber("1.5")),
    "F1": _set("/id", "profiles/roads"),
    "F2": _set("/issuer", "http://issuer-a.example"),
    "F3": _set("/id", "http://issuer-a.example/reports/baseline"),
    "F4": _set("/trustedIssuers/0/keys/0/id", "https://issuer-a.example#signing-key"),
}
"""The one described change of each C-F case, applied to its carrier's parsed value (number
literals kept as written)."""


def _ordered(value: Json) -> Json:
    """``value`` with member order made visible, so a comparison also sees reordering."""
    if isinstance(value, dict):
        return [(name, _ordered(member)) for name, member in value.items()]
    if isinstance(value, list):
        return [_ordered(item) for item in value]
    return value


def _differs_in_one_place(number: str, data: bytes) -> bool:
    if number in BYTE_EDITS:
        return data == BYTE_EDITS[number](_carrier_bytes(number))
    expected = copy.deepcopy(parse_json(_carrier_bytes(number)))
    VALUE_EDITS[number](expected)
    same: bool = _ordered(parse_json(data)) == _ordered(expected)
    return same


def test_every_changed_case_has_a_defect_check() -> None:
    """AC-3: every case of groups B-F has its described change (and nothing else does)."""
    assert sorted(BYTE_EDITS) == sorted(BYTE_LEVEL)
    assert sorted(VALUE_EDITS) == sorted(VALUE_LEVEL)


@pytest.mark.parametrize("number", BYTE_LEVEL + VALUE_LEVEL)
def test_case_differs_from_its_carrier_in_one_place(number: str) -> None:
    """AC-3: the object equals its carrier with exactly the one described change: on the bytes
    for the JSON-level defects (B), on the parsed value for the others (C-F)."""
    assert _differs_in_one_place(number, _object_bytes(number))


def test_defect_check_detects_a_second_change() -> None:
    """AC-3: a second change, on the bytes or on the value, fails the check."""
    data = _object_bytes("B7").replace(b'"version": "1"', b'"version": "2"')
    assert not _differs_in_one_place("B7", data)
    data = _object_bytes("C1").replace(b'"name": "Road heights"', b'"name": "Roads"')
    assert not _differs_in_one_place("C1", data)
    data = _object_bytes("D1").replace(b'"sampleSize": 5.0', b'"sampleSize": 5.00')
    assert not _differs_in_one_place("D1", data), "a changed number literal is a difference"


def test_carriers_are_the_shared_fixtures() -> None:
    """EC-2: A1-A5 validate the shared fixtures themselves, so a corrected fixture changes the
    carrier and every case derived from it."""
    fixtures = {
        "A1": "profiles/height-completeness.json",
        "A2": "report-bodies/baseline.json",
        "A3": "policies/baseline.json",
        "A4": "requests/baseline.json",
        "A5": "credentials/baseline.credential.json",
    }
    for number, fixture in fixtures.items():
        (entry, *_) = _load(CLASS_DIR / ID[number] / "src" / "manifest.json")["artifacts"]
        assert entry["source"] == f"fixtures:{fixture}"
        assert "raw" not in entry


def test_report_body_fixture_is_the_credentials_report_body() -> None:
    """The report body carrier is exactly the ``offReport`` of the baseline credential."""
    body = parse_json((REPO / "fixtures" / "report-bodies" / "baseline.json").read_bytes())
    credential: Json = parse_json(
        (REPO / "fixtures" / "credentials" / "baseline.credential.json").read_bytes()
    )
    assert _ordered(body) == _ordered(credential["credentialSubject"]["offReport"])


# AC-4 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", BYTE_LEVEL)
def test_byte_level_sources_are_raw_and_rejected_by_a_strict_parser(number: str) -> None:
    """AC-4: B1-B9 are raw sources, and a strict JSON reader rejects their bytes (§4.1)."""
    (entry, *_) = _load(CLASS_DIR / ID[number] / "src" / "manifest.json")["artifacts"]
    assert entry["raw"] is True
    assert parse_strict(_object_bytes(number)).value is None


def test_byte_level_defects_are_exactly_as_described() -> None:
    """AC-4: the bytes on disk contain each defect as the table describes it."""
    data = {number: _object_bytes(number) for number in BYTE_LEVEL}
    assert data["B1"].count(b'\n  "version": "1",') == 2
    assert data["B2"].count(DESCRIPTION[1:]) == 2
    assert b'"sampleSize": NaN\n' in data["B3"]
    assert b'"sampleSize": Infinity\n' in data["B4"]
    with pytest.raises(UnicodeDecodeError):
        data["B5"].decode("utf-8")
    assert b"\xff" in data["B5"]
    assert b'"Road heights\\ud800"' in data["B6"]
    assert data["B7"].startswith(b"\xef\xbb\xbf{")
    assert data["B8"].startswith(b"[{") and data["B8"].endswith(b"}]\n")
    assert data["B9"].endswith(b"}\n{}\n")


@pytest.mark.parametrize("number", [n for n in TABLE if n not in BYTE_LEVEL])
def test_other_objects_are_strict_json(number: str) -> None:
    """EC-5: outside group B the defect is in a value, never in the JSON itself."""
    assert parse_strict(_object_bytes(number)).problems == ()


# AC-6 ------------------------------------------------------------------------------------------


def _tag_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("`", "")).lower()


def uncovered_rules(cases: list[Json], rules: tuple[tuple[str, str], ...] = RULES) -> list[str]:
    """The rules whose tag phrase no active core-validator case's description contains."""
    texts = [
        _tag_text(case.get("description", ""))
        for case in cases
        if case.get("status") == "active" and case.get("class") == "core-validator"
    ]
    return [rule for rule, tag in rules if not any(_tag_text(tag) in text for text in texts)]


def _all_cases() -> list[Json]:
    return [_load(path) for path in sorted(REPO.glob("cases/*/*/case.json"))]


def test_every_rule_is_covered_by_an_active_case() -> None:
    """AC-6: every listed rule of §4.1 and §4.2 appears in at least one active case."""
    assert len({rule for rule, _ in RULES}) == len(RULES)
    missing = uncovered_rules(_all_cases())
    assert not missing, "rules without an active validator case: " + "; ".join(missing)


def test_rule_coverage_names_an_uncovered_rule() -> None:
    """AC-6: a rule whose only case is not active counts as missing and is named."""
    cases = [case for case in _all_cases() if case["id"] != ID["B9"]]
    disputed = dict(_case("B9"), status="disputed")
    assert uncovered_rules([*cases, disputed]) == ["§4.1: trailing content"]


# AC-8 ------------------------------------------------------------------------------------------


def test_all_cases_pass_with_the_fake_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-8 (and PROJ-14 AC-10): the fake adapter answering exactly the expected results passes
    all 166 validator cases (43 of PROJ-8, 121 of PROJ-14, 2 of PROJ-15) and every other case."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(capsys, _generated().parents[1], adapter, "--jobs", "4", report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    classes = load_summary(report_dir)["classes"]
    assert classes["core-validator"]["passed"] == (
        164 + E2E_PASSED["core-validator"] + PROJ15_PASSED["core-validator"]
    )
    for totals in classes.values():
        assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0


# The fixture world -----------------------------------------------------------------------------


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


def test_sources_use_example_names_only() -> None:
    """Every URI host in the validator sources is a reserved .example name (the raw sources are
    read leniently, since they are not valid JSON on purpose)."""
    for path in sorted(path for path in CLASS_DIR.glob("*/src/*.json") if not is_e2e(path)):
        text = path.read_bytes().decode("utf-8", errors="replace")
        for host in re.findall(r"https?://([^/#?\s\")]+)", text):
            assert host.endswith(".example") or host in ALLOWED_HOSTS, (path, host)


def _committed_outputs(case_dir: Path) -> Iterator[Path]:
    yield from (case_dir / name for name in ("case.json", "artifacts.json", ".gitignore"))
    for entry in _load(case_dir / "src" / "manifest.json")["artifacts"]:
        if "sign" in entry or entry["source"].startswith("fixtures:"):
            continue
        yield case_dir / entry["output"]


def _git_ignored(git: str, paths: list[str]) -> list[str]:
    """The paths ``git check-ignore`` reports as ignored (paths passed as bytes, see PROJ-7)."""
    ignored = subprocess.run(  # noqa: S603 - fixed git command on repository paths
        [git, "check-ignore", "--no-index", "--stdin"],
        input="\n".join(paths).encode("utf-8") + b"\n",
        capture_output=True,
        cwd=REPO,
        check=False,
    )
    assert ignored.returncode in (0, 1), ignored.stderr
    return ignored.stdout.decode("utf-8").split()


def test_committed_outputs_are_not_git_ignored() -> None:
    """The changed objects are committed; copies of shared fixtures and the request's signed
    baseline report are not."""
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    paths = [
        path.relative_to(REPO).as_posix()
        for case_dir in sorted(CLASS_DIR / ident for ident in ID.values())
        for path in _committed_outputs(case_dir)
    ]
    assert len(paths) == 43 * 3 + len(BYTE_LEVEL) + len(VALUE_LEVEL)
    assert _git_ignored(git, paths) == [], "committed outputs ignored by git"
    carriers = [number for number, _, _, _ in CARRIERS.values()]
    copies = [f"cases/core-validator/{ID[n]}/{CARRIERS[TABLE[n][1]][2]}" for n in carriers]
    requests = [n for n, (_, carrier, _, _) in TABLE.items() if carrier == "request"]
    jws = [f"cases/core-validator/{ID[n]}/reports/baseline.jwt" for n in requests]
    assert _git_ignored(git, copies + jws) == copies + jws
