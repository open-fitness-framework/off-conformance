"""The core issuer cases of OFF §6.1 and §8.1 (PROJ-9) as committed under ``cases/core-issuer``.

These tests check the suite's own guarantees: the 11 ids and their inputs, that every case differs
from the baseline case (A1) in exactly its one described place, that every expected credential is
the §6.1 assembly of its inputs, that the expected protected header and the test key belong
together, and that the changed report bodies stay valid. The expected credentials come from the
specification and are reviewed; the assembly here only re-derives them from the case's inputs.
"""

import atexit
import base64
import functools
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import rfc8785
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature

from helpers import copy_sources, is_e2e, statement_sections
from off_conformance.compare import compare_issuer
from off_conformance.generator import generate_suite
from off_conformance.keys import CURVE_ORDER, derive_key
from off_conformance.selection import Case
from runner_support import E2E_PASSED, full_support_adapter, load_summary, run

REPO = Path(__file__).resolve().parents[1]
CLASS_DIR = REPO / "cases" / "core-issuer"

Json = Any

TABLE: dict[str, tuple[str, tuple[str, ...]]] = {
    "A1": ("issuer-baseline-001", ()),
    "A2": ("issuer-no-valid-until-001", ()),
    "A3": ("issuer-second-issuer-001", ()),
    "A4": ("issuer-second-key-001", ()),
    "B1": ("issuer-full-body-001", ()),
    "B2": ("issuer-unicode-001", ("4.1",)),
    "B3": ("issuer-integer-edges-001", ("4.1",)),
    "B4": ("issuer-decimal-trailing-zeros-001", ("4.2",)),
    "B5": ("issuer-empty-containers-001", ()),
    "C1": ("issuer-snapshot-id-verbatim-001", ("4.1",)),
    "C2": ("issuer-report-id-verbatim-001", ("4.1",)),
}
"""Spec table: number → (case id, sections beyond §6.1 and §8.1 in ``specRefs``)."""

ID = {number: ident for number, (ident, _) in TABLE.items()}
NUMBERS = list(TABLE)
OTHERS = [number for number in NUMBERS if number != "A1"]

BASELINE = {
    "id": "https://issuer-a.example/reports/baseline",
    "issuer": "https://issuer-a.example",
    "validFrom": "2026-06-10T10:00:00Z",
    "validUntil": "2027-06-10T10:00:00Z",
    "kid": "https://issuer-a.example#key-1",
    "key": "issuer-a",
}
"""The baseline case of the spec (``issuer-baseline-001``)."""

CONTEXT: Json = [
    "https://www.w3.org/ns/credentials/v2",
    {
        "OffFitnessReportCredential": (
            "https://www.open-fitness-framework.org/spec/0.3/FitnessReportCredential"
        ),
        "OffAssetSnapshot": "https://www.open-fitness-framework.org/spec/0.3/AssetSnapshot",
        "offReport": {
            "@id": "https://www.open-fitness-framework.org/spec/0.3/report",
            "@type": "@json",
        },
    },
]
"""The fixed ``@context`` of §6.1: the VC v2 context, then the inline OFF context."""

MAX_INTEGER = 9007199254740991
SNAPSHOT_C1 = "https://data.example/roads/snapshots/2026-06-01/?v=%7E1"
REPORT_ID_C2 = "https://issuer-a.example/reports/baseline?rev=%7E2"


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


@functools.cache
def _generated() -> Path:
    """The class directory of a generated copy of the suite, with the git-ignored keys."""
    root = Path(tempfile.mkdtemp(prefix="off-conformance-proj9-"))
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    copy_sources(REPO, root)
    result = generate_suite(root)
    assert not result.errors, result.errors
    return root / "cases" / "core-issuer"


def _case(number: str) -> Json:
    return _load(_generated() / ID[number] / "case.json")


def _artifact(number: str, ref: Json) -> bytes:
    """The bytes of the index entry ``ref`` names (same id and digest)."""
    case_dir = _generated() / ID[number]
    for entry in _load(case_dir / "artifacts.json")["artifacts"]:
        if entry["id"] == ref["id"] and entry["digest"] == ref["digest"]:
            data: bytes = (case_dir / entry["path"]).read_bytes()
            assert hashlib.sha256(data).hexdigest() == ref["digest"]["value"]
            return data
    raise AssertionError(f"{ID[number]}: no index entry for {ref['id']}")


def _body_bytes(number: str) -> bytes:
    return _artifact(number, _case(number)["inputs"]["reportBody"])


def _body(number: str) -> Json:
    return json.loads(_body_bytes(number))


def _credential(number: str) -> Json:
    return json.loads(_artifact(number, _case(number)["expected"]["payload"]))


def _key_name(number: str) -> str:
    """The test key of ``inputs.privateKey``, named by its file and checked against its scalar."""
    case = _case(number)
    ref = case["inputs"]["privateKey"]
    case_dir = _generated() / ID[number]
    paths = [
        entry["path"]
        for entry in _load(case_dir / "artifacts.json")["artifacts"]
        if entry["id"] == ref["id"]
    ]
    assert len(paths) == 1
    match = re.fullmatch(r"keys/TEST-ONLY-([a-z0-9-]+)\.private\.jwk\.json", paths[0])
    assert match, paths[0]
    name = match.group(1)
    jwk = json.loads(_artifact(number, ref))
    key = derive_key(name)
    assert jwk["kty"] == "EC"
    assert jwk["crv"] == "P-256"
    assert _b64decode(jwk["d"]) == key.d.to_bytes(32, "big")
    assert _b64decode(jwk["x"]) == key.x.to_bytes(32, "big")
    assert _b64decode(jwk["y"]) == key.y.to_bytes(32, "big")
    return name


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _view(number: str) -> Json:
    """Everything a case fixes, with the referenced files replaced by their parsed content."""
    case = _case(number)
    inputs = dict(case["inputs"])
    inputs["reportBody"] = _body(number)
    inputs["privateKey"] = _key_name(number)
    return {
        "inputs": inputs,
        "header": case["expected"]["protectedHeader"],
        "credential": _credential(number),
    }


def _diff(left: Json, right: Json, path: str = "") -> set[str]:
    """JSON Pointers of the places where two parsed values differ (a member present only on one
    side counts at its own pointer; arrays of other lengths count as a whole)."""
    if isinstance(left, dict) and isinstance(right, dict):
        found: set[str] = set()
        for name in sorted(set(left) | set(right)):
            pointer = f"{path}/{name.replace('~', '~0').replace('/', '~1')}"
            if name not in left or name not in right:
                found.add(pointer)
            else:
                found |= _diff(left[name], right[name], pointer)
        return found
    if isinstance(left, list) and isinstance(right, list) and len(left) == len(right):
        found = set()
        for index, (a, b) in enumerate(zip(left, right, strict=True)):
            found |= _diff(a, b, f"{path}/{index}")
        return found
    if type(left) is type(right) and left == right:
        return set()
    return {path or "/"}


def _in_body(*paths: str) -> set[str]:
    """A change of the report body: in the input and in the credential's ``offReport``."""
    return {f"/inputs/reportBody{p}" for p in paths} | {
        f"/credential/credentialSubject/offReport{p}" for p in paths
    }


EXPECTED_CHANGES: dict[str, set[str]] = {
    "A2": {"/inputs/validUntil", "/credential/validUntil"},
    "A3": {
        "/inputs/id",
        "/inputs/issuer",
        "/inputs/kid",
        "/inputs/privateKey",
        "/header/kid",
        "/credential/id",
        "/credential/issuer",
    },
    "A4": {"/inputs/kid", "/inputs/privateKey", "/header/kid"},
    "B2": _in_body("/assertions/0/limitations"),
    "B3": _in_body("/assertions/0/details"),
    "B4": _in_body("/assertions/0/value/value"),
    "B5": _in_body(
        "/assessment/mode",
        "/assessment/tools",
        "/assertions/0/parameters/attribute",
        "/assertions/0/details",
    ),
    "C1": _in_body("/subject/snapshotId") | {"/credential/credentialSubject/id"},
    "C2": {"/inputs/id", "/credential/id"},
}
"""AC-4: where each case differs from A1 (B1 is checked against the full body fixture)."""


# AC-1 ------------------------------------------------------------------------------------------


def test_core_issuer_has_exactly_the_11_cases() -> None:
    """AC-1: the class directory holds exactly the cases of the spec tables."""
    own = sorted(ID.values())
    assert sorted(path.name for path in CLASS_DIR.iterdir() if not is_e2e(path)) == own
    assert sorted(path.name for path in _generated().iterdir() if not is_e2e(path)) == own


@pytest.mark.parametrize("number", NUMBERS)
def test_status_extensions_and_sign_inputs(number: str) -> None:
    """AC-1: active, no extensions, and the ``sign`` inputs of PROJ-3 (§6.1, §8.1)."""
    case = _case(number)
    assert case["id"] == ID[number]
    assert case["class"] == "core-issuer"
    assert case["status"] == "active"
    assert case["extensions"] == []
    names = ["reportBody", "id", "issuer", "validFrom", "validUntil", "kid", "privateKey"]
    if number == "A2":
        names.remove("validUntil")
    assert list(case["inputs"]) == names
    assert list(case["expected"]) == ["protectedHeader", "payload"]


# AC-2 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", NUMBERS)
def test_spec_refs_and_description(number: str) -> None:
    """AC-2: §6.1 and §8.1, plus §4.1 / §4.2 where they decide; the description gives the rule
    and why the expected credential follows, in one or two sentences."""
    case = _case(number)
    sections = [ref["section"] for ref in case["specRefs"]]
    required = {"6.1", "8.1", *TABLE[number][1]}
    assert len(set(sections)) == len(sections)
    assert required <= set(sections)
    assert set(sections) - required <= statement_sections(case)  # PROJ-12 statements
    description = case["description"]
    assert "§" in description
    assert description.endswith(".")
    assert " so " in description
    assert len(re.findall(r"[.!?]\s+[A-Z]", description)) <= 1, description


# AC-3 ------------------------------------------------------------------------------------------


def _resolved_fixture(path: str, number: str) -> bytes:
    """A shared fixture with its ``@digest:`` placeholders resolved in the case of ``number``."""
    text = (REPO / "fixtures" / path).read_bytes()
    case_dir = _generated() / ID[number]

    def digest(match: re.Match[bytes]) -> bytes:
        target = case_dir / match.group(1).decode("utf-8")
        return b'"' + hashlib.sha256(target.read_bytes()).hexdigest().encode() + b'"'

    return re.sub(rb'"@digest:([^"]+)"', digest, text)


def test_baseline_reproduces_the_shared_body_and_credential() -> None:
    """AC-3: A1's body and expected payload are the bytes of the shared baseline fixtures."""
    case = _case("A1")
    assert _body_bytes("A1") == _resolved_fixture("report-bodies/baseline.json", "A1")
    payload = _artifact("A1", case["expected"]["payload"])
    assert payload == _resolved_fixture("credentials/baseline.credential.json", "A1")
    inputs = case["inputs"]
    for name in ("id", "issuer", "validFrom", "validUntil", "kid"):
        assert inputs[name] == BASELINE[name]
    assert _key_name("A1") == BASELINE["key"]


# AC-4 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", OTHERS)
def test_case_differs_from_the_baseline_in_its_one_place(number: str) -> None:
    """AC-4: inputs, header and expected credential differ from A1 only where the table says."""
    changes = _diff(_view("A1"), _view(number))
    if number == "B1":
        assert changes
        prefixes = ("/inputs/reportBody/", "/credential/credentialSubject/offReport/")
        assert all(change.startswith(prefixes) for change in changes), changes
        full = json.loads(_resolved_fixture("report-bodies/full.json", "B1"))
        assert _body("B1") == full
    else:
        assert changes == EXPECTED_CHANGES[number]


def test_diff_finds_a_second_change() -> None:
    """The AC-4 check would notice a case that changes one more place."""
    view = _view("A2")
    view["inputs"]["issuer"] = "https://issuer-b.example"
    view["credential"]["credentialSubject"]["offReport"]["evidence"] = [{}]
    assert _diff(_view("A1"), view) == EXPECTED_CHANGES["A2"] | {
        "/inputs/issuer",
        "/credential/credentialSubject/offReport/evidence",
    }
    assert _diff({"n": 1}, {"n": True}) == {"/n"}
    assert _diff("a", "b") == {"/"}


def test_changed_values_are_the_ones_of_the_spec() -> None:
    """AC-4: the changed values are exactly the ones the tables give."""
    assert _case("A3")["inputs"]["issuer"] == "https://issuer-b.example"
    assert _case("A3")["inputs"]["kid"] == "https://issuer-b.example#key-1"
    assert _case("A3")["inputs"]["id"] == "https://issuer-b.example/reports/baseline"
    assert _key_name("A3") == "issuer-b"
    assert _case("A4")["inputs"]["kid"] == "https://issuer-a.example#key-2"
    assert _key_name("A4") == "issuer-a-2"
    assert _body("B4")["assertions"][0]["value"]["value"] == "0.980"
    assert _body("C1")["subject"]["snapshotId"] == SNAPSHOT_C1
    assert _case("C2")["inputs"]["id"] == REPORT_ID_C2
    b5 = _body("B5")
    record = b5["assertions"][0]
    assert b5["assessment"]["tools"] == []
    assert (record["parameters"], record["details"]) == ({}, {})
    assert (record["evidence"], record["limitations"], b5["evidence"]) == ([], [], [])


# AC-5 ------------------------------------------------------------------------------------------


def _assemble(inputs: Json, body: Json) -> Json:
    """The credential of §6.1 for ``sign`` inputs and their report body."""
    credential: Json = {
        "@context": CONTEXT,
        "id": inputs["id"],
        "type": ["VerifiableCredential", "OffFitnessReportCredential"],
        "issuer": inputs["issuer"],
        "validFrom": inputs["validFrom"],
    }
    if "validUntil" in inputs:
        credential["validUntil"] = inputs["validUntil"]
    credential["credentialSubject"] = {
        "id": body["subject"]["snapshotId"],
        "type": "OffAssetSnapshot",
        "offReport": body,
    }
    return credential


@pytest.mark.parametrize("number", NUMBERS)
def test_expected_credential_is_the_6_1_assembly(number: str) -> None:
    """AC-5 (§6.1): the expected credential is built from the inputs and the body, nothing else."""
    case = _case(number)
    credential = _credential(number)
    assert credential == _assemble(case["inputs"], _body(number))
    assert list(credential) == list(_assemble(case["inputs"], _body(number)))
    assert ("validUntil" in credential) == (number != "A2")
    payload = case["expected"]["payload"]
    assert payload["id"] == case["inputs"]["id"] == case["inputs"]["reportBody"]["id"]


# AC-6 ------------------------------------------------------------------------------------------


@functools.cache
def _readme_keys() -> dict[str, str]:
    """Key name → ``kid`` from the key table of ``fixtures/README.md``."""
    table: dict[str, str] = {}
    text = (REPO / "fixtures" / "README.md").read_text(encoding="utf-8")
    for match in re.finditer(r"^\| `([a-z0-9-]+)` \| [^|]+ \| `(https://[^`]+)` \|", text, re.M):
        table[match.group(1)] = match.group(2)
    return table


def test_readme_key_table_is_read() -> None:
    assert _readme_keys()["issuer-a"] == "https://issuer-a.example#key-1"
    assert _readme_keys()["issuer-a-2"] == "https://issuer-a.example#key-2"
    assert _readme_keys()["issuer-b"] == "https://issuer-b.example#key-1"


@pytest.mark.parametrize("number", NUMBERS)
def test_protected_header_and_kid_of_the_key(number: str) -> None:
    """AC-6 (§8.1): the exact protected header with the input kid, the kid of the case's key."""
    case = _case(number)
    kid = case["inputs"]["kid"]
    assert case["expected"]["protectedHeader"] == {
        "alg": "ES256",
        "typ": "vc+jwt",
        "cty": "vc",
        "kid": kid,
    }
    assert _readme_keys()[_key_name(number)] == kid


# AC-7 and AC-8 ---------------------------------------------------------------------------------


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


def test_b2_strings_are_valid_and_carry_the_characters() -> None:
    """AC-7 (§4.1): no lone surrogate; the limitation has the listed characters."""
    body = _body("B2")
    for text in _strings(body):
        text.encode("utf-8")  # raises on a lone surrogate
        assert not any(0xD800 <= ord(char) <= 0xDFFF for char in text)
    (limitation,) = body["assertions"][0]["limitations"]
    assert "ß" in limitation
    assert "é" in limitation
    assert any(ord(char) > 0xFFFF for char in limitation)
    assert '"' in limitation
    assert "\\" in limitation
    assert any(ord(char) < 0x20 for char in limitation)


def test_b2_bytes() -> None:
    """AC-8: the non-BMP character is raw UTF-8, the control character is escaped as \\u001f."""
    data = _body_bytes("B2")
    assert "ß".encode() in data
    assert "é".encode() in data
    assert "𝄞".encode() == b"\xf0\x9d\x84\x9e"
    assert b"\xf0\x9d\x84\x9e" in data
    assert b"\\u001f" in data
    assert b'\\"' in data
    assert b"\\\\" in data
    assert b"\x1f" not in data
    assert b"\\ud834" not in data.lower()
    credential = _artifact("B2", _case("B2")["expected"]["payload"])
    assert b"\xf0\x9d\x84\x9e" in credential
    assert b"\\u001f" in credential


def test_b3_integers_are_in_range() -> None:
    """AC-7 (§4.1): the details numbers are integers in the allowed range."""
    details = _body("B3")["assertions"][0]["details"]
    values = list(details.values())
    assert sorted(values) == [-MAX_INTEGER, 0, MAX_INTEGER]
    for value in values:
        assert type(value) is int
        assert -MAX_INTEGER <= value <= MAX_INTEGER
    data = _body_bytes("B3")
    assert b": 9007199254740991" in data
    assert b": -9007199254740991" in data


DECIMAL = re.compile(r"-?(0|[1-9][0-9]*)(\.[0-9]+)?")
"""The decimal grammar of §4.2 (without negative zero)."""


def test_b4_value_matches_the_decimal_grammar() -> None:
    """AC-7 (§4.2): ``"0.980"`` is a valid decimal."""
    value = _body("B4")["assertions"][0]["value"]
    assert value["type"] == "decimal"
    assert DECIMAL.fullmatch(value["value"])
    assert not re.fullmatch(r"-0(\.0+)?", value["value"])


def test_b5_is_a_manual_assessment() -> None:
    """AC-7 (§6.2): empty tools are allowed only for a manual assessment."""
    assert _body("B5")["assessment"]["mode"] == "earl:manual"


@pytest.mark.parametrize(
    "value",
    [SNAPSHOT_C1, REPORT_ID_C2],
)
def test_c_identifiers_are_absolute_https_without_fragment(value: str) -> None:
    """AC-7 (§4.1): C1 and C2 are absolute HTTPS URIs without a fragment."""
    assert re.fullmatch(r"https://[a-z0-9.-]+\.example/[^#\s]*", value)
    assert "#" not in value


# The runner comparison on these cases (EC-1 to EC-4) -------------------------------------------


def _sign(number: str, header: bytes, payload: bytes, high_s: bool = False) -> bytes:
    key = derive_key(_key_name(number)).private_key()

    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    signing_input = f"{b64(header)}.{b64(payload)}".encode()
    r, s = decode_dss_signature(key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
    if high_s and s < CURVE_ORDER // 2:
        s = CURVE_ORDER - s
    signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    return signing_input + b"." + b64(signature).encode()


def _compare(number: str, data: bytes) -> list[str]:
    case = Case(ID[number], "core-issuer", "active", _generated() / ID[number], _case(number))
    return compare_issuer(case, data).failures


def _jcs_header(number: str) -> bytes:
    return rfc8785.dumps(_case(number)["expected"]["protectedHeader"])


@pytest.mark.parametrize("number", NUMBERS)
def test_correct_jws_passes(number: str) -> None:
    """§8.1: the JWS of the expected header and credential, signed with the case key, passes."""
    data = _sign(number, _jcs_header(number), rfc8785.dumps(_credential(number)))
    assert _compare(number, data) == []


def test_other_member_order_whitespace_and_high_s_pass() -> None:
    """EC-1, EC-2: header member order, payload formatting and high-S do not matter (§8.1)."""
    header = _case("A1")["expected"]["protectedHeader"]
    reordered = json.dumps(dict(reversed(list(header.items())))).encode()
    pretty = json.dumps(_credential("A1"), indent=4, ensure_ascii=False).encode()
    assert _compare("A1", _sign("A1", reordered, pretty, high_s=True)) == []


def test_validuntil_null_fails_a2() -> None:
    """EC-3: ``"validUntil": null`` is not an absent member."""
    credential = _credential("A2")
    credential["validUntil"] = None
    failures = _compare("A2", _sign("A2", _jcs_header("A2"), rfc8785.dumps(credential)))
    assert failures


@pytest.mark.parametrize(
    ("number", "path", "value"),
    [
        ("B4", ("credentialSubject", "offReport", "assertions", 0, "value", "value"), "0.98"),
        (
            "C1",
            ("credentialSubject", "id"),
            "https://data.example/roads/snapshots/2026-06-01/?v=~1",
        ),
        (
            "C1",
            ("credentialSubject", "id"),
            "https://data.example/roads/snapshots/2026-06-01?v=%7E1",
        ),
        ("C2", ("id",), "https://issuer-a.example/reports/baseline?rev=%7e2"),
        ("A4", ("issuer",), "https://issuer-a.example/"),
    ],
)
def test_normalised_value_fails(number: str, path: tuple[str | int, ...], value: str) -> None:
    """EC-4 (§4.1, §4.2): a normalised decimal or identifier fails the case."""
    credential = _credential(number)
    target = credential
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = value
    assert _compare(number, _sign(number, _jcs_header(number), rfc8785.dumps(credential)))


def test_wrong_kid_and_trailing_newline_fail() -> None:
    """EC-5 and §8.1: a JWS with a trailing newline or another kid fails."""
    payload = rfc8785.dumps(_credential("A4"))
    assert _compare("A4", _sign("A4", _jcs_header("A4"), payload) + b"\n")
    other = rfc8785.dumps(_case("A1")["expected"]["protectedHeader"])
    assert _compare("A4", _sign("A4", other, payload))


# AC-9 ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("number", NUMBERS)
def test_generate_writes_the_private_key(number: str) -> None:
    """AC-9: ``generate`` writes the name-derived key at ``keys/TEST-ONLY-<name>...``."""
    name = _key_name(number)
    path = _generated() / ID[number] / f"keys/TEST-ONLY-{name}.private.jwk.json"
    assert path.is_file()


def _committed_outputs(case_dir: Path) -> Iterator[Path]:
    yield from (case_dir / name for name in ("case.json", "artifacts.json", ".gitignore"))
    for entry in _load(case_dir / "src" / "manifest.json")["artifacts"]:
        if "key" in entry or entry.get("source", "").startswith("fixtures:"):
            continue
        yield case_dir / entry["output"]


def _git(*args: str, data: bytes | None = None) -> subprocess.CompletedProcess[bytes]:
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    return subprocess.run(  # noqa: S603 - fixed git command on repository paths
        [git, *args], input=data, capture_output=True, cwd=REPO, check=False
    )


def _git_ignored(paths: list[str]) -> list[str]:
    """The paths ``git check-ignore`` reports as ignored (paths as bytes, see PROJ-7)."""
    ignored = _git("check-ignore", "--no-index", "--stdin", data="\n".join(paths).encode() + b"\n")
    assert ignored.returncode in (0, 1), ignored.stderr
    return ignored.stdout.decode("utf-8").split()


def test_keys_and_copies_are_git_ignored_and_readable_outputs_are_not() -> None:
    """AC-9: private keys and fixture copies are git-ignored; the case's own outputs are not."""
    committed = [
        path.relative_to(REPO).as_posix()
        for ident in ID.values()
        for path in _committed_outputs(CLASS_DIR / ident)
    ]
    assert len(committed) >= 11 * 4
    assert _git_ignored(committed) == []
    generated = [
        f"cases/core-issuer/{ID[number]}/keys/TEST-ONLY-{_key_name(number)}.private.jwk.json"
        for number in NUMBERS
    ]
    generated += [f"cases/core-issuer/{ID['A1']}/{name}" for name in ("report-body.json",)]
    generated += [f"cases/core-issuer/{ID['A1']}/expected-credential.json"]
    assert _git_ignored(generated) == generated


def test_no_private_key_or_jws_is_committed() -> None:
    """AC-9: no tracked file of the class has a private key member or a JWS."""
    listed = _git("ls-files", "-z", "cases/core-issuer")
    assert listed.returncode == 0, listed.stderr
    files = [name for name in listed.stdout.decode("utf-8").split("\0") if name]
    if not files:
        pytest.skip("the cases are not committed yet")
    jws = re.compile(rb"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*\.[A-Za-z0-9_-]+")
    for name in files:
        data = (REPO / name).read_bytes()
        assert b'"d"' not in data, name
        assert not jws.search(data), name
        assert "TEST-ONLY" not in name, name


# AC-11 -----------------------------------------------------------------------------------------


def test_all_cases_pass_with_the_fake_adapter(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-11: the fake adapter signing each case with its key and expected credential passes all
    11 issuer cases and every other case."""
    adapter = full_support_adapter(tmp_path / "adapter")
    report_dir = tmp_path / "reports"
    outcome = run(capsys, _generated().parents[1], adapter, "--jobs", "4", report_dir=report_dir)
    assert outcome.code == 0, outcome.out + outcome.err
    classes = load_summary(report_dir)["classes"]
    assert classes["core-issuer"]["passed"] == 11 + E2E_PASSED["core-issuer"]
    for totals in classes.values():
        assert totals["failed"] == totals["harnessFailures"] == totals["skipped"] == 0


def test_sources_use_example_names_only() -> None:
    """Every URI host in the issuer sources is a reserved .example name (or a context URL)."""
    allowed = {"www.w3.org", "www.open-fitness-framework.org", "qudt.org"}
    for path in sorted(path for path in CLASS_DIR.glob("*/src/*.json") if not is_e2e(path)):
        for text in _strings(_load(path)):
            for host in re.findall(r"https?://([^/#?\s\"]+)", text):
                assert host.endswith(".example") or host in allowed, (path, text)
