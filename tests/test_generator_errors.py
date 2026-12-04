"""Generator errors: one invalid example per generator rule (PROJ-4 AC-7, AC-14, AC-26, AC-31,
EC-4, EC-5, EC-7). Every error names the case, the file and the JSON Pointer; nothing is written
for that case, the other cases are built, and ``check`` reports the same finding."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from helpers import EXAMPLES, REQUIRES_SYMLINKS, copy_sources
from off_conformance.findings import GENERATOR_RULES
from off_conformance.generator import generate_suite
from off_conformance.suite_check import check_suite

VE = "core-verifier"
VERIFIER = "verifier-invalid-time-001"
CASE = f"cases/{VE}/{VERIFIER}"
MANIFEST = f"{CASE}/src/manifest.json"
Mutation = Callable[[Path], None]


def _case(root: Path) -> Path:
    return root / CASE


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _save(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def manifest(change: Callable[[Any], Any]) -> Mutation:
    """Change the parsed manifest of the verifier example (the result replaces it if not None)."""

    def mutate(root: Path) -> None:
        path = _case(root) / "src" / "manifest.json"
        document = _load(path)
        result = change(document)
        _save(path, document if result is None else result)

    return mutate


def entry(position: int, /, **members: Any) -> Mutation:
    def change(document: Any) -> None:
        for name, value in members.items():
            if value is _DELETE:
                del document["artifacts"][position][name]
            else:
                document["artifacts"][position][name] = value

    return manifest(change)


def sign(**members: Any) -> Mutation:
    def change(document: Any) -> None:
        target = document["artifacts"][0]["sign"]
        for name, value in members.items():
            if value is _DELETE:
                del target[name]
            else:
                target[name] = value

    return manifest(change)


def add(*entries: Any, files: dict[str, Any] | None = None) -> Mutation:
    def mutate(root: Path) -> None:
        manifest(lambda document: document["artifacts"].extend(entries))(root)
        for name, value in (files or {}).items():
            path = _case(root) / "src" / name
            if isinstance(value, bytes):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value)
            else:
                _save(path, value)

    return mutate


def raw_file(name: str, data: bytes) -> Mutation:
    def mutate(root: Path) -> None:
        path = _case(root) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    return mutate


def case_title(value: str) -> Mutation:
    def mutate(root: Path) -> None:
        path = _case(root) / "src" / "case.json"
        _save(path, {**_load(path), "title": value})

    return mutate


def delete(name: str) -> Mutation:
    def mutate(root: Path) -> None:
        (_case(root) / name).unlink()

    return mutate


_DELETE = object()
EXTRA = {"id": "https://x.example/extra", "source": "extra.json", "output": "extra.json"}


@dataclass(frozen=True)
class Example:
    name: str
    mutate: Mutation
    rule: str
    file: str
    pointer: str
    message: str = ""


EXAMPLES_LIST = [
    # AC-31
    Example("no manifest", delete("src/manifest.json"), "manifest-missing", MANIFEST, ""),
    # manifest-invalid
    Example(
        "manifest not JSON",
        raw_file("src/manifest.json", b"{"),
        "manifest-invalid",
        MANIFEST,
        "",
        "invalid JSON",
    ),
    Example(
        "manifest duplicate member",
        raw_file("src/manifest.json", b'{"artifacts": [], "artifacts": []}'),
        "manifest-invalid",
        MANIFEST,
        "/artifacts",
        "more than once",
    ),
    Example("manifest array", manifest(lambda d: []), "manifest-invalid", MANIFEST, ""),
    Example(
        "unknown top-level member",
        manifest(lambda d: d.update(extra=1)),
        "manifest-invalid",
        MANIFEST,
        "/extra",
    ),
    Example("artifacts missing", manifest(lambda d: {}), "manifest-invalid", MANIFEST, "", "array"),
    Example(
        "artifacts not array",
        manifest(lambda d: {"artifacts": {}}),
        "manifest-invalid",
        MANIFEST,
        "/artifacts",
    ),
    Example(
        "entry not object",
        manifest(lambda d: d["artifacts"].append(1)),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/2",
    ),
    Example(
        "unknown entry member",
        entry(1, extra=True),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1/extra",
    ),
    Example(
        "indexed entry without id",
        entry(1, id=_DELETE),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1",
        "needs an id",
    ),
    Example(
        "id not absolute", entry(1, id="relative"), "manifest-invalid", MANIFEST, "/artifacts/1/id"
    ),
    Example(
        "output missing",
        entry(1, output=_DELETE),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1",
        "output must be a string",
    ),
    Example(
        "output not string", entry(1, output=1), "manifest-invalid", MANIFEST, "/artifacts/1/output"
    ),
    Example(
        "source and key",
        entry(1, key="issuer-a"),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1",
        "exactly one of source and key",
    ),
    Example(
        "neither source nor key",
        entry(1, source=_DELETE),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1",
        "exactly one",
    ),
    Example(
        "raw not boolean", entry(1, raw="yes"), "manifest-invalid", MANIFEST, "/artifacts/1/raw"
    ),
    Example(
        "index not boolean", entry(1, index=0), "manifest-invalid", MANIFEST, "/artifacts/1/index"
    ),
    Example(
        "source not string", entry(1, source=1), "manifest-invalid", MANIFEST, "/artifacts/1/source"
    ),
    Example(
        "source leaves src",
        entry(1, source="../case.json"),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/1/source",
    ),
    Example(
        "sign not object", entry(0, sign=True), "manifest-invalid", MANIFEST, "/artifacts/0/sign"
    ),
    Example(
        "sign with raw",
        entry(0, raw=True),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign",
        "raw or key",
    ),
    Example(
        "sign unknown member",
        sign(extra=1),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/extra",
    ),
    Example(
        "sign without kid",
        sign(kid=_DELETE),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign",
        "needs 'kid'",
    ),
    Example("empty kid", sign(kid=""), "manifest-invalid", MANIFEST, "/artifacts/0/sign/kid"),
    Example(
        "key name not string",
        sign(key=1),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/key",
    ),
    Example(
        "unknown nonce",
        sign(nonce="random"),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/nonce",
    ),
    Example(
        "nonce not string",
        sign(nonce=1),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/nonce",
    ),
    Example(
        "empty label (EC-5)",
        sign(nonce="label:"),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/nonce",
        "nonempty",
    ),
    Example(
        "nonce list",
        sign(nonce=["short-r"]),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/nonce",
        "one string",
    ),
    Example(
        "credentialOutput not string",
        sign(credentialOutput=1),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/credentialOutput",
    ),
    Example(
        "operations not array",
        sign(operations="alg-none"),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/0/sign/operations",
    ),
    Example(
        "key output outside core-issuer",
        add(
            {
                "id": "https://x.example/k",
                "key": "issuer-a",
                "output": "keys/TEST-ONLY-issuer-a.private.jwk.json",
            }
        ),
        "manifest-invalid",
        MANIFEST,
        "/artifacts/2/key",
        "only allowed in core-issuer",
    ),
    # source-missing / source-invalid / fixture-unknown
    Example(
        "missing source",
        add(EXTRA),
        "source-missing",
        MANIFEST,
        "/artifacts/2/source",
        f"{CASE}/src/extra.json does not exist",
    ),
    Example(
        "missing src/case.json",
        delete("src/case.json"),
        "source-missing",
        f"{CASE}/src/case.json",
        "",
    ),
    Example(
        "source letter case",
        add(EXTRA, files={"Extra.json": {}}),
        "source-missing",
        MANIFEST,
        "/artifacts/2/source",
        "letter case",
    ),
    Example(
        "source not JSON",
        add(EXTRA, files={"extra.json": b"{"}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "",
    ),
    Example(
        "source with duplicate member",
        add(EXTRA, files={"extra.json": b'{"a": {"b": 1, "b": 2}}'}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "/a/b",
    ),
    Example(
        "source with NaN",
        add(EXTRA, files={"extra.json": b'{"a": NaN}'}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "",
        "not a JSON number",
    ),
    Example(
        "source with BOM",
        add(EXTRA, files={"extra.json": b"\xef\xbb\xbf{}"}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "",
        "byte order mark",
    ),
    Example(
        "source invalid UTF-8",
        add(EXTRA, files={"extra.json": b'{"a": "\xff"}'}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "",
        "UTF-8",
    ),
    Example(
        "source with lone surrogate",
        add(EXTRA, files={"extra.json": b'{"a": "\\ud800"}'}),
        "source-invalid",
        f"{CASE}/src/extra.json",
        "",
        "surrogate",
    ),
    Example(
        "credential without JCS form",
        add(
            {
                "id": "https://x.example/r",
                "source": "big.json",
                "output": "big.jwt",
                "sign": {"key": "issuer-a", "kid": "k"},
            },
            files={"big.json": b'{"n": 9007199254740993}'},
        ),
        "source-invalid",
        f"{CASE}/src/big.json",
        "",
        "JCS",
    ),
    Example(
        "unknown fixture",
        entry(1, source="fixtures:policies/missing.json"),
        "fixture-unknown",
        MANIFEST,
        "/artifacts/1/source",
        "fixtures/policies/missing.json does not exist",
    ),
    # output-path (EC-7)
    Example(
        "output under src",
        entry(1, output="src/x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "output leaves the case",
        entry(1, output="../x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "absolute output",
        entry(1, output="/x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "hidden output", entry(1, output=".x.json"), "output-path", MANIFEST, "/artifacts/1/output"
    ),
    Example(
        "space in output",
        entry(1, output="a b.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "reserved output",
        entry(1, output="case.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "reserved output in other case",
        entry(1, output="Artifacts.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
        "collides",
    ),
    Example(
        "colliding outputs",
        entry(1, output="report.jws"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "outputs differing in letter case",
        entry(1, output="Report.JWS"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "output that is a directory of another",
        entry(1, output="report.jws/x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "SRC in other case",
        entry(1, output="SRC/x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "credentialOutput collides",
        sign(credentialOutput="trust-policy.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
    ),
    Example(
        "signed output without .jws",
        entry(0, output="report.json"),
        "output-path",
        MANIFEST,
        "/artifacts/0/output",
        ".jws or .jwt",
    ),
    Example(
        "unsigned .jwt output",
        entry(1, output="policy.jwt"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
        "not signed",
    ),
    Example(
        "credentialOutput ending in .jws",
        sign(credentialOutput="readable.jws"),
        "output-path",
        MANIFEST,
        "/artifacts/0/sign/credentialOutput",
    ),
    Example(
        "key path for a source",
        entry(1, output="keys/TEST-ONLY-x.json"),
        "output-path",
        MANIFEST,
        "/artifacts/1/output",
        "reserved for key outputs",
    ),
    # placeholders
    Example(
        "empty digest target",
        case_title("@digest:"),
        "placeholder-invalid",
        f"{CASE}/src/case.json",
        "/title",
    ),
    Example(
        "unknown key coordinate",
        case_title("@key:issuer-a.d"),
        "placeholder-invalid",
        f"{CASE}/src/case.json",
        "/title",
    ),
    Example(
        "unknown placeholder kind",
        case_title("@digets:report.jws"),
        "placeholder-invalid",
        f"{CASE}/src/case.json",
        "/title",
        "write @@",
    ),
    Example(
        "invalid placeholder in a raw source",
        add({**EXTRA, "raw": True}, files={"extra.json": b'{"a": "@key:issuer-a"}'}),
        "placeholder-invalid",
        f"{CASE}/src/extra.json",
        "",
        "at byte offset 6",
    ),
    Example(
        "invalid placeholder in an operation value",
        sign(operations=[{"op": "header-set", "member": "kid", "value": "@key:issuer-a"}]),
        "placeholder-invalid",
        MANIFEST,
        "/artifacts/0/sign/operations/0/value",
    ),
    Example(
        "unknown digest target",
        case_title("@digest:missing.json"),
        "placeholder-target",
        f"{CASE}/src/case.json",
        "/title",
    ),
    Example(
        "unknown digest target in an operation value",
        sign(
            operations=[
                {"op": "payload-set", "member": "x", "value": {"d": "@digest:missing.json"}}
            ]
        ),
        "placeholder-target",
        MANIFEST,
        "/artifacts/0/sign/operations/0/value/d",
    ),
    Example(
        "cycle through the index",
        add(EXTRA, files={"extra.json": {"i": "@digest:artifacts.json"}}),
        "placeholder-cycle",
        f"{CASE}/src/extra.json",
        "/i",
        "extra.json -> artifacts.json -> extra.json",
    ),
    # key-name (AC-14)
    Example(
        "invalid key name in a placeholder",
        case_title("@key:Issuer-A.x"),
        "key-name",
        f"{CASE}/src/case.json",
        "/title",
    ),
    Example(
        "invalid signing key name",
        sign(key="issuer_a"),
        "key-name",
        MANIFEST,
        "/artifacts/0/sign/key",
    ),
    # operations (AC-26, EC-4)
    Example(
        "unknown operation",
        sign(operations=["alg-zero"]),
        "operation-invalid",
        MANIFEST,
        "/artifacts/0/sign/operations/0",
    ),
    Example(
        "operation without effect",
        sign(operations=[{"op": "header-remove", "member": "x5c"}]),
        "operation-invalid",
        MANIFEST,
        "/artifacts/0/sign/operations/0",
        "no member 'x5c'",
    ),
    Example(
        "contradicting operations",
        sign(operations=["alg-none", "der-signature"]),
        "operations-conflict",
        MANIFEST,
        "/artifacts/0/sign/operations/1",
    ),
    Example(
        "short-r and short-s (EC-4)",
        sign(nonce=["short-r", "short-s"]),
        "operations-conflict",
        MANIFEST,
        "/artifacts/0/sign/nonce",
    ),
]


@pytest.mark.parametrize("example", EXAMPLES_LIST, ids=lambda example: example.name)
def test_generator_error(example: Example, tmp_path: Path) -> None:
    """AC-7: case, file and pointer; nothing written for the case; the others are built."""
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    example.mutate(root)
    sources_before = {
        path.relative_to(root).as_posix() for path in (root / CASE).rglob("*") if path.is_file()
    }
    result = generate_suite(root)
    matching = [error for error in result.errors if error.rule == example.rule]
    assert matching, [error.line() for error in result.errors]
    error = matching[0]
    assert error.case_id == VERIFIER
    assert (error.file, error.pointer) == (example.file, example.pointer), error.line()
    assert example.message in error.message
    assert all(error.case_id == VERIFIER for error in result.errors)
    after = {
        path.relative_to(root).as_posix() for path in (root / CASE).rglob("*") if path.is_file()
    }
    assert after == sources_before
    assert result.total("built") == 3
    assert result.total("failed") == 1
    assert error in check_suite(root).findings


def test_every_generator_rule_has_an_invalid_example() -> None:
    """AC-7; the check-only rules are in test_check_regeneration.py, signature-invalid in
    test_generator.py, the rules of the vendored examples in test_vendored_examples.py."""
    covered = {example.rule for example in EXAMPLES_LIST}
    covered |= {
        "signature-invalid",
        "generated-missing",
        "generated-differs",
        "stale-file",
        "committed-jws",
        "committed-private-jwk",
        "example-unknown",
        "example-report",
    }
    assert sorted(GENERATOR_RULES - covered) == []


def test_fixture_source_without_fixtures_directory(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    import shutil

    shutil.rmtree(root / "fixtures")
    errors = generate_suite(root).errors
    assert {error.rule for error in errors} == {"fixture-unknown"}


@REQUIRES_SYMLINKS
def test_source_link_out_of_src_is_not_read(tmp_path: Path) -> None:
    """Sources stay confined: a symbolic link out of src/ is not followed."""
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    (tmp_path / "outside.json").write_text("{}")
    (root / CASE / "src" / "extra.json").symlink_to(tmp_path / "outside.json")
    add(EXTRA)(root)
    errors = generate_suite(root).errors
    assert [(error.rule, error.message) for error in errors] == [
        ("source-missing", f"{CASE}/src/extra.json resolves outside src/ (symbolic link); not read")
    ]


def test_source_that_is_a_directory(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    (root / CASE / "src" / "extra.json").mkdir()
    add(EXTRA)(root)
    errors = generate_suite(root).errors
    assert [error.message for error in errors] == [f"{CASE}/src/extra.json is not a regular file"]


def test_unreadable_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    original = Path.read_bytes

    def failing(self: Path) -> bytes:
        if self.name == "request.json":
            raise PermissionError(13, "Permission denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", failing)
    errors = generate_suite(root).errors
    assert [(error.rule, error.message) for error in errors] == [
        ("unreadable", "cannot read: Permission denied")
    ]


def test_unreadable_manifest(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    original = Path.read_bytes

    def failing(self: Path) -> bytes:
        if self.name == "manifest.json" and VERIFIER in str(self):
            raise PermissionError(13, "Permission denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", failing)
    errors = generate_suite(root).errors
    assert [(error.rule, error.file) for error in errors] == [("unreadable", MANIFEST)]
