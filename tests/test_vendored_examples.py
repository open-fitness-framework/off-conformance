"""The vendored OFF worked examples and spec text (PROJ-11 AC-1 to AC-4, EC-2; PROJ-12 AC-1, AC-2).

``vendor/off-specification/examples/`` is an unchanged copy of ``spec/0.3/examples/`` of the
specification repository and ``open-fitness-framework-spec.md`` one of its specification text, both
at one pinned commit; these tests check the copy against its committed digest list and the
examples' own artifact indexes, the sync script (on a local Git repository, no network), the
rebuilding of the examples' signed reports with their published keys, the manifest rules of
``examples:`` sources and the ``check`` exception for the published TEST-ONLY keys.
"""

import base64
import datetime
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import rfc8785
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from off_conformance.examples import (
    ExampleError,
    SignedReport,
    examples_root,
    find_signed_report,
    is_published_key,
    load_published_key,
    pinned_digest,
    sign_report,
)
from off_conformance.generator import Kind, build_case, generate_suite, select_pointer
from off_conformance.layout import find_cases
from off_conformance.manifest import parse_manifest
from off_conformance.suite_check import check_suite

REPO = Path(__file__).resolve().parents[1]
VENDOR = REPO / "vendor" / "off-specification"
EXAMPLES = VENDOR / "examples"
COMMIT = "8c3a7b8ca497ec5735e658ee5a4fca634bc27d3b"
SPEC_TEXT = VENDOR / "open-fitness-framework-spec.md"
SPEC_TEXT_SHA256 = "87f516a106caf1d056ce74fedf4360e336c66aa4cffa1ac7a378996fbd0d9b2f"
"""SHA-256 of spec/0.3/open-fitness-framework-spec.md at 8c3a7b8 (PROJ-12 AC-1)."""
EXAMPLE_DIRS = (
    "appendix-a",
    "clinical-trial-submission",
    "inspire-road-network",
    "tree-vitality-orthoimagery",
)
PUBLISHED_KEYS = 10  # 12 reports: conformiq signs two of the clinical reports
SIGNED_REPORTS = 12

Json = Any


def _load(path: Path) -> Json:
    return json.loads(path.read_bytes())


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _vendored_files() -> dict[str, bytes]:
    files = {
        path.relative_to(VENDOR).as_posix(): path.read_bytes()
        for path in sorted(EXAMPLES.rglob("*"))
        if path.is_file()
    }
    files[SPEC_TEXT.name] = SPEC_TEXT.read_bytes()
    return files


def _digest_list() -> dict[str, str]:
    listed: dict[str, str] = {}
    for line in (VENDOR / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, path = line.split("  ", 1)
        listed[path] = digest
    return listed


def _signed_reports() -> Iterator[SignedReport]:
    for example in EXAMPLE_DIRS:
        manifest = _load(EXAMPLES / example / "src" / "manifest.json")
        for entry in manifest["artifacts"]:
            if "sign" in entry:
                report = find_signed_report(EXAMPLES, f"{example}/{entry['output']}")
                assert report is not None
                yield report


# AC-1 ------------------------------------------------------------------------------------------


def test_vendored_folder_holds_the_four_examples() -> None:
    """AC-1: the four example folders of spec/0.3/examples/ are vendored."""
    folders = sorted(path.name for path in EXAMPLES.iterdir() if path.is_dir())
    assert folders == list(EXAMPLE_DIRS)


def test_every_vendored_file_matches_the_committed_digest_list() -> None:
    """AC-1: no file missing, no file extra, no byte changed against SHA256SUMS (120 example
    files and, since PROJ-12, the spec text)."""
    files = _vendored_files()
    listed = _digest_list()
    assert len(files) == 121
    assert sorted(files) == sorted(listed)
    for path, data in files.items():
        assert _sha256(data) == listed[path], path


@pytest.mark.parametrize("example", EXAMPLE_DIRS)
def test_every_indexed_file_has_the_digest_its_example_pins(example: str) -> None:
    """AC-1: every vendored file of an example's artifacts.json has its pinned digest; the
    entries without a file are exactly the example's signed reports (not committed)."""
    signed = {
        entry["output"]
        for entry in _load(EXAMPLES / example / "src" / "manifest.json")["artifacts"]
        if "sign" in entry
    }
    missing = set()
    for entry in _load(EXAMPLES / example / "artifacts.json")["artifacts"]:
        path = EXAMPLES / example / entry["path"]
        if not path.exists():
            missing.add(entry["path"])
            continue
        assert _sha256(path.read_bytes()) == entry["digest"]["value"], entry["path"]
    assert missing == signed


def test_vendored_spec_text_is_the_pinned_file() -> None:
    """PROJ-12 AC-1: the spec text is byte-identical to spec/0.3/ at 8c3a7b8 and listed."""
    assert _sha256(SPEC_TEXT.read_bytes()) == SPEC_TEXT_SHA256
    assert _digest_list()["open-fitness-framework-spec.md"] == SPEC_TEXT_SHA256


def test_source_note_and_license() -> None:
    """AC-1: the source note names repository, commit, paths and date; the license notices."""
    note = (VENDOR / "SOURCE.md").read_text(encoding="utf-8")
    assert "https://github.com/open-fitness-framework/off-specification" in note
    assert f"`{COMMIT}`" in note
    assert "`spec/0.3/examples/`" in note
    assert "`spec/0.3/open-fitness-framework-spec.md`" in note
    assert "W3C" in note
    assert re.search(r"\| Commit date \| \d{4}-\d{2}-\d{2} \|", note)
    assert re.search(r"\| Synced \| \d{4}-\d{2}-\d{2} \|", note)
    assert "Apache License 2.0" in note
    license_text = (VENDOR / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in license_text
    assert "Version 2.0, January 2004" in license_text


def test_vendored_bytes_are_never_normalised_by_git() -> None:
    """AC-1: line-ending conversion is off for the vendored folder."""
    attributes = (REPO / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "vendor/** -text" in attributes
    assert all(b"\r\n" not in data for data in _vendored_files().values())


# AC-2: the sync script -------------------------------------------------------------------------


def _sync_module() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "sync_examples", REPO / "scripts" / "sync_examples.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sync_examples"] = module
    spec.loader.exec_module(module)
    return module


def _git(directory: Path, *args: str) -> str:
    completed = subprocess.run(  # noqa: S603 - fixed git command in a test directory
        ["git", *args],  # noqa: S607 - git from PATH
        cwd=directory,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


@pytest.fixture
def upstream(tmp_path: Path) -> Path:
    """A local stand-in for the specification repository, with two commits."""
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    repo = tmp_path / "upstream"
    examples = repo / "spec" / "0.3" / "examples"
    (examples / "one" / "src").mkdir(parents=True)
    (examples / "README.md").write_bytes(b"# Examples\n")
    (examples / "one" / "request.json").write_bytes(b'{\n  "a": 1\n}\n')
    (examples / "one" / "src" / "crlf.txt").write_bytes(b"kept\r\nas is\r\n")
    (repo / "other.md").write_bytes(b"not an example\n")
    (repo / "spec" / "0.3" / "open-fitness-framework-spec.md").write_bytes(b"# Spec\r\nfirst\n")
    _git(repo.parent, "init", "--quiet", str(repo))
    _git(repo, "config", "user.email", "test@example.org")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "core.autocrlf", "false")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "first")
    (examples / "one" / "request.json").unlink()
    (examples / "two").mkdir()
    (examples / "two" / "profile.json").write_bytes(b"{}\n")
    (repo / "spec" / "0.3" / "open-fitness-framework-spec.md").write_bytes(b"# Spec\nsecond\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "--quiet", "-m", "second")
    return repo


def test_sync_replaces_the_vendored_copy_with_a_commit(upstream: Path, tmp_path: Path) -> None:
    """AC-2: the copy is replaced with the commit's examples and spec text, byte for byte, and
    the source note and digest list are rewritten (PROJ-11 AC-2, PROJ-12 AC-2)."""
    sync = _sync_module()
    suite = tmp_path / "suite"
    stale = suite / "vendor" / "off-specification" / "examples" / "stale.json"
    stale.parent.mkdir(parents=True)
    stale.write_bytes(b"{}\n")
    first = _git(upstream, "rev-parse", "HEAD~1")
    full = sync.sync(first[:7], str(upstream), suite, datetime.date(2026, 12, 4))
    assert full == first
    vendor = suite / "vendor" / "off-specification"
    copied = {
        path.relative_to(vendor / "examples").as_posix(): path.read_bytes()
        for path in (vendor / "examples").rglob("*")
        if path.is_file()
    }
    assert copied == {
        "README.md": b"# Examples\n",
        "one/request.json": b'{\n  "a": 1\n}\n',
        "one/src/crlf.txt": b"kept\r\nas is\r\n",
    }
    note = (vendor / "SOURCE.md").read_text(encoding="utf-8")
    assert f"`{first}`" in note
    assert str(upstream) in note
    assert "| Synced | 2026-12-04 |" in note
    sums = (vendor / "SHA256SUMS").read_text(encoding="utf-8")
    assert f"{_sha256(b'# Examples\n')}  examples/README.md\n" in sums
    spec_text = vendor / "open-fitness-framework-spec.md"
    assert spec_text.read_bytes() == b"# Spec\r\nfirst\n"
    assert sums.endswith(f"{_sha256(b'# Spec\r\nfirst\n')}  open-fitness-framework-spec.md\n")
    assert len(sums.splitlines()) == 4

    second = _git(upstream, "rev-parse", "HEAD")
    assert sync.main([second, "--repository", str(upstream), "--suite", str(suite)]) == 0
    names = sorted(
        path.relative_to(vendor / "examples").as_posix()
        for path in (vendor / "examples").rglob("*")
        if path.is_file()
    )
    assert names == ["README.md", "one/src/crlf.txt", "two/profile.json"]
    assert f"`{second}`" in (vendor / "SOURCE.md").read_text(encoding="utf-8")
    assert spec_text.read_bytes() == b"# Spec\nsecond\n"


def test_sync_fails_without_changing_anything(
    upstream: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-2: an unknown commit or one without the examples folder changes nothing."""
    sync = _sync_module()
    suite = tmp_path / "suite"
    kept = suite / "vendor" / "off-specification" / "examples" / "kept.json"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"{}\n")
    assert sync.main(["0" * 40, "--repository", str(upstream), "--suite", str(suite)]) == 1
    assert "sync failed: git rev-parse failed" in capsys.readouterr().err
    _git(upstream, "rm", "--quiet", "-r", "spec")
    _git(upstream, "commit", "--quiet", "-m", "no examples")
    head = _git(upstream, "rev-parse", "HEAD")
    assert sync.main([head, "--repository", str(upstream), "--suite", str(suite)]) == 1
    assert "does not exist at commit" in capsys.readouterr().err
    assert kept.read_bytes() == b"{}\n"


def test_sync_fails_without_the_spec_text(
    upstream: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """PROJ-12 AC-2: a commit without the spec text, or with a folder in its place, changes
    nothing."""
    sync = _sync_module()
    suite = tmp_path / "suite"
    spec_text = upstream / "spec" / "0.3" / "open-fitness-framework-spec.md"
    _git(upstream, "rm", "--quiet", str(spec_text))
    _git(upstream, "commit", "--quiet", "-m", "no spec text")
    head = _git(upstream, "rev-parse", "HEAD")
    assert sync.main([head, "--repository", str(upstream), "--suite", str(suite)]) == 1
    assert "open-fitness-framework-spec.md does not exist at commit" in capsys.readouterr().err
    spec_text.mkdir()
    (spec_text / "part.md").write_bytes(b"x\n")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "--quiet", "-m", "a folder")
    head = _git(upstream, "rev-parse", "HEAD")
    assert sync.main([head, "--repository", str(upstream), "--suite", str(suite)]) == 1
    assert "is a tree, not a file" in capsys.readouterr().err
    assert not (suite / "vendor").exists()


def test_sync_reports_a_missing_git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    sync = _sync_module()
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    with pytest.raises(sync.SyncError, match="cannot run git"):
        sync.sync("HEAD", str(tmp_path), tmp_path, datetime.date(2026, 12, 4))


def test_only_the_sync_script_downloads() -> None:
    """AC-2: the tooling imports no network module; only scripts/sync_examples.py clones."""
    network = re.compile(r"^\s*(import|from)\s+(urllib|http|socket|ssl|ftplib|requests)\b", re.M)
    for path in sorted((REPO / "src" / "off_conformance").glob("*.py")):
        assert not network.search(path.read_text(encoding="utf-8")), path
        assert '"clone"' not in path.read_text(encoding="utf-8"), path
    assert '"clone"' in (REPO / "scripts" / "sync_examples.py").read_text(encoding="utf-8")


# AC-3 and EC-2: the signed reports ---------------------------------------------------------------


def _b64decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def test_every_signed_report_is_rebuilt_with_its_pinned_digest() -> None:
    """AC-3: JCS header and payload, RFC 6979 with the published key: exactly the pinned bytes,
    and the signature verifies with the key the example's trust policy lists for the kid."""
    reports = list(_signed_reports())
    assert len(reports) == SIGNED_REPORTS
    for report in reports:
        data = sign_report(EXAMPLES, report)
        assert _sha256(data) == pinned_digest(EXAMPLES, report)
        header, payload, signature = data.decode("ascii").split(".")
        assert _b64decode(header) == rfc8785.dumps(
            {"alg": "ES256", "typ": "vc+jwt", "cty": "vc", "kid": report.kid}
        )
        credential = _load(EXAMPLES / report.credential)
        assert _b64decode(payload) == rfc8785.dumps(credential)
        policy = _load(EXAMPLES / report.example / "trust-policy.json")
        jwk = next(
            key["key"]
            for issuer in policy["trustedIssuers"]
            for key in issuer["keys"]
            if key["id"] == report.kid
        )
        public = ec.EllipticCurvePublicNumbers(
            int.from_bytes(_b64decode(jwk["x"]), "big"),
            int.from_bytes(_b64decode(jwk["y"]), "big"),
            ec.SECP256R1(),
        ).public_key()
        raw = _b64decode(signature)
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        public.verify(der, f"{header}.{payload}".encode("ascii"), ec.ECDSA(hashes.SHA256()))


def _suite_with(tmp_path: Path, *case_ids: str) -> Path:
    """A suite with the vendored examples, the inventory and the sources of the named repository
    cases."""
    root = tmp_path / "suite"
    shutil.copytree(REPO / "vendor", root / "vendor")
    shutil.copytree(REPO / "inventory", root / "inventory")
    for ident in case_ids:
        source = next((REPO / "cases").glob(f"*/{ident}"))
        shutil.copytree(source / "src", root / source.relative_to(REPO) / "src")
    return root


VERIFIER_A = "verifier-e2e-appendix-a-report-001"
ISSUER_A = "issuer-e2e-appendix-a-report-001"
EVALUATOR_CLINICAL = "evaluator-e2e-clinical-request-2026-11-20-001"


def test_generate_writes_the_pinned_report_bytes(tmp_path: Path) -> None:
    """AC-3: the generated report of a case is the example's pinned JWS; the published key is
    copied to keys/ and every other example file is a byte copy, all git-ignored."""
    root = _suite_with(tmp_path, VERIFIER_A, ISSUER_A, EVALUATOR_CLINICAL)
    result = generate_suite(root)
    assert result.errors == ()
    verifier = root / "cases" / "core-verifier" / VERIFIER_A
    pinned = _load(EXAMPLES / "appendix-a" / "artifacts.json")["artifacts"]
    report_digest = next(e for e in pinned if e["path"] == "report.jwt")["digest"]["value"]
    assert _sha256((verifier / "report.jwt").read_bytes()) == report_digest
    assert (verifier / "artifacts.json").read_bytes() == (
        EXAMPLES / "appendix-a" / "artifacts.json"
    ).read_bytes()
    clinical = root / "cases" / "core-evaluator" / EVALUATOR_CLINICAL
    for entry in _load(EXAMPLES / "clinical-trial-submission" / "artifacts.json")["artifacts"]:
        data = (clinical / entry["path"]).read_bytes()
        assert _sha256(data) == entry["digest"]["value"], entry["path"]
    issuer = root / "cases" / "core-issuer" / ISSUER_A
    key = "keys/TEST-ONLY-issuer.private.jwk.json"
    assert (issuer / key).read_bytes() == (
        EXAMPLES / "appendix-a" / "src" / "keys" / "TEST-ONLY-issuer.private.jwk.json"
    ).read_bytes()
    kinds = {
        file.path: file.kind
        for case in find_cases(root)[0]
        if case.name == ISSUER_A
        for file in build_case(root, case).files
    }
    assert kinds[key] is Kind.KEY
    assert kinds["report-body.json"] is Kind.EXAMPLE_COPY
    gitignore = (issuer / ".gitignore").read_text(encoding="utf-8")
    assert gitignore.endswith("/expected-credential.json\n/report-body.json\n")
    assert "vendored" in gitignore


def test_a_changed_example_credential_stops_generate(tmp_path: Path) -> None:
    """EC-2: a report whose rebuilt bytes differ from the pinned digest is an error that names
    the example and the report; the case is not written, check reports the same."""
    root = _suite_with(tmp_path, VERIFIER_A)
    credential = root / "vendor/off-specification/examples/appendix-a/report.credential.json"
    credential.write_bytes(credential.read_bytes().replace(b"2026-0042", b"2026-0043"))
    result = generate_suite(root)
    assert [error.rule for error in result.errors] == ["example-report"]
    error = result.errors[0]
    assert error.case_id == VERIFIER_A
    assert re.fullmatch(r"/artifacts/\d+/source", error.pointer)
    assert "example appendix-a" in error.message
    assert "report.jwt" in error.message
    assert not (root / "cases" / "core-verifier" / VERIFIER_A / "case.json").exists()
    assert error in check_suite(root).findings


def _manifest_case(root: Path, cls: str, ident: str, artifacts: list[Json]) -> Path:
    case = root / "cases" / cls / ident
    (case / "src").mkdir(parents=True)
    (case / "src" / "manifest.json").write_text(json.dumps({"artifacts": artifacts}))
    (case / "src" / "case.json").write_text("{}")
    return case


@pytest.mark.parametrize(
    ("artifact", "rule", "message"),
    [
        (
            {"id": "https://x.example/a", "source": "examples:appendix-a/nothing.json"},
            "example-unknown",
            "does not exist",
        ),
        (
            {"id": "https://x.example/a", "source": "examples:appendix-a/other.jwt"},
            "example-unknown",
            "is no signed report",
        ),
        (
            {"id": "https://x.example/a", "source": "examples:nowhere/report.jwt"},
            "example-unknown",
            "is no signed report",
        ),
        (
            {"id": "https://x.example/a", "source": "examples:README.md", "select": "/a"},
            "source-invalid",
            "",
        ),
        (
            {
                "id": "https://x.example/a",
                "source": "examples:appendix-a/request.json",
                "select": "/missing",
            },
            "source-invalid",
            "names no value",
        ),
    ],
)
def test_example_source_errors(tmp_path: Path, artifact: Json, rule: str, message: str) -> None:
    root = _suite_with(tmp_path)
    output = "report.jwt" if artifact["source"].endswith(".jwt") else "out.json"
    _manifest_case(root, "core-verifier", "verifier-x-001", [{**artifact, "output": output}])
    errors = generate_suite(root).errors
    assert [error.rule for error in errors] == [rule]
    assert message in errors[0].message


def test_a_malformed_example_manifest_is_an_example_report_error(tmp_path: Path) -> None:
    root = _suite_with(tmp_path)
    manifest = root / "vendor/off-specification/examples/appendix-a/src/manifest.json"
    manifest.write_text('{"keys": [], "artifacts": []}')
    _manifest_case(
        root,
        "core-verifier",
        "verifier-x-001",
        [
            {
                "id": "https://x.example/a",
                "source": "examples:appendix-a/report.jwt",
                "output": "report.jwt",
            }
        ],
    )
    errors = generate_suite(root).errors
    assert [error.rule for error in errors] == ["example-report"]


def test_without_vendored_examples_every_example_source_is_unknown(tmp_path: Path) -> None:
    root = tmp_path / "suite"
    _manifest_case(
        root,
        "core-validator",
        "validator-x-001",
        [
            {
                "id": "https://x.example/a",
                "source": "examples:appendix-a/request.json",
                "output": "r.json",
            },
            {
                "id": "https://x.example/b",
                "source": "examples:appendix-a/report.jwt",
                "output": "r.jwt",
            },
        ],
    )
    errors = generate_suite(root).errors
    assert [error.rule for error in errors] == ["example-unknown"]


@pytest.mark.parametrize(
    ("cls", "artifact", "message"),
    [
        ("core-verifier", {"source": "fixtures:a.json", "select": "/a"}, "only allowed with"),
        ("core-verifier", {"source": "examples:a/b.json", "select": "a"}, "JSON Pointer"),
        ("core-verifier", {"source": "examples:a/b.json", "select": 3}, "JSON Pointer"),
        ("core-verifier", {"source": "examples:a/report.jwt", "select": "/a"}, "a JSON file"),
        ("core-verifier", {"source": "examples:a/b.json", "raw": True}, "byte for byte"),
        (
            "core-verifier",
            {"source": "examples:a/b.json", "sign": {"key": "k", "kid": "k"}},
            "named directly",
        ),
        (
            "core-verifier",
            {"source": "examples:a/src/keys/TEST-ONLY-k.private.jwk.json"},
            "only allowed in core-issuer",
        ),
        (
            "core-issuer",
            {"source": "examples:a/src/keys/TEST-ONLY-k.private.jwk.json"},
            "must be written to keys/TEST-ONLY-k.private.jwk.json",
        ),
    ],
)
def test_manifest_rules_of_example_sources(cls: str, artifact: Json, message: str) -> None:
    document = {"artifacts": [{"id": "https://x.example/a", "output": "out.json", **artifact}]}
    entries, problems = parse_manifest(document, cls)
    assert entries == []
    assert any(message in problem.message for problem in problems), problems


@pytest.mark.parametrize(
    ("source", "output", "message"),
    [
        ("examples:a/report.jwt", "report.json", "must end in .jws or .jwt"),
        ("examples:a/request.json", "request.jwt", "is not signed"),
        ("examples:a/request.json", "keys/TEST-ONLY-a.private.jwk.json", "reserved"),
    ],
)
def test_output_paths_of_example_sources(source: str, output: str, message: str) -> None:
    document = {"artifacts": [{"id": "https://x.example/a", "source": source, "output": output}]}
    _entries, problems = parse_manifest(document, "core-issuer")
    assert [problem.rule for problem in problems] == ["output-path"]
    assert message in problems[0].message


def test_select_pointer() -> None:
    document: Json = {"a/b": [{"~c": 1}], "": None}
    assert select_pointer(document, "") == (True, document)
    assert select_pointer(document, "/a~1b/0/~0c") == (True, 1)
    assert select_pointer(document, "/") == (True, None)
    assert select_pointer(document, "/a~1b/1") == (False, None)
    assert select_pointer(document, "/a~1b/x") == (False, None)
    assert select_pointer(document, "/a~1b/0/~0c/d") == (False, None)


# The published keys ------------------------------------------------------------------------------


def _write_key(path: Path, **members: Json) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    source = EXAMPLES / "appendix-a" / "src" / "keys" / "TEST-ONLY-issuer.private.jwk.json"
    path.write_text(json.dumps({**_load(source), **members}))


@pytest.mark.parametrize(
    ("members", "message"),
    [
        ({"crv": "P-384"}, "not a P-256 JWK"),
        ({"d": None}, "member d is missing"),
        ({"d": "A"}, "not base64url"),
        ({"d": "AAAA"}, "not 32 bytes"),
        ({"d": "A" * 43}, "out of range"),
        ({"x": "B" * 43}, "not the public key"),
    ],
)
def test_published_key_must_be_a_consistent_p256_key(
    tmp_path: Path, members: Json, message: str
) -> None:
    _write_key(tmp_path / "k.json", **members)
    with pytest.raises(ExampleError, match=message):
        load_published_key(tmp_path, "k.json")


def test_published_key_and_report_lookups(tmp_path: Path) -> None:
    assert is_published_key("appendix-a/src/keys/TEST-ONLY-issuer.private.jwk.json")
    assert not is_published_key("appendix-a/keys/TEST-ONLY-issuer.private.jwk.json")
    assert not is_published_key("a/b/src/keys/TEST-ONLY-issuer.private.jwk.json")
    assert find_signed_report(EXAMPLES, "appendix-a/request.json") is None
    assert find_signed_report(EXAMPLES, "appendix-a") is None
    assert examples_root(REPO) == EXAMPLES
    with pytest.raises(ExampleError, match="no vendored examples"):
        load_published_key(tmp_path / "missing", "k.json")
    (tmp_path / "bad.json").write_bytes(b"{")
    with pytest.raises(ExampleError, match=r"bad\.json"):
        load_published_key(tmp_path, "bad.json")


@pytest.mark.parametrize(
    ("manifest", "message"),
    [
        ([], "is not a JSON object"),
        ({"artifacts": {}}, "wrong type"),
        ({"artifacts": [{"output": "r.jwt", "sign": []}]}, "not an object"),
        ({"artifacts": [{"output": "r.jwt", "sign": {"key": "k"}}]}, "the file of key k"),
    ],
)
def test_malformed_example_manifests(tmp_path: Path, manifest: Json, message: str) -> None:
    (tmp_path / "e" / "src").mkdir(parents=True)
    (tmp_path / "e" / "src" / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ExampleError, match=message):
        find_signed_report(tmp_path, "e/r.jwt")


def test_a_report_without_pin_or_with_a_bad_credential(tmp_path: Path) -> None:
    shutil.copytree(EXAMPLES / "appendix-a", tmp_path / "appendix-a")
    report = find_signed_report(tmp_path, "appendix-a/report.jwt")
    assert report is not None
    (tmp_path / "appendix-a" / "artifacts.json").write_text('{"artifacts": []}')
    with pytest.raises(ExampleError, match=r"pins no digest for report\.jwt"):
        sign_report(tmp_path, report)
    (tmp_path / "appendix-a" / "report.credential.json").write_text('{"n": 1e400}')
    with pytest.raises(ExampleError, match=r"report\.credential\.json"):
        sign_report(tmp_path, report)


# AC-4: check -----------------------------------------------------------------------------------


def test_the_published_keys_are_the_only_committed_private_keys() -> None:
    """AC-4: exactly the 12 published TEST-ONLY keys are vendored, and the repository's check
    has no finding for them (the full check runs as a factory check)."""
    keys = sorted(EXAMPLES.glob("*/src/keys/TEST-ONLY-*.private.jwk.json"))
    assert len(keys) == PUBLISHED_KEYS
    for key in keys:
        assert "d" in _load(key)


def test_check_allows_private_jwks_only_as_published_keys(tmp_path: Path) -> None:
    """AC-4: a private JWK elsewhere in vendor/ or in fixtures/ and any JWS are findings."""
    root = _suite_with(tmp_path)
    assert check_suite(root).findings == ()
    key = EXAMPLES / "appendix-a" / "src" / "keys" / "TEST-ONLY-issuer.private.jwk.json"
    vendor = root / "vendor" / "off-specification"
    shutil.copy(key, vendor / "examples" / "appendix-a" / "key.json")
    shutil.copy(key, vendor / "TEST-ONLY-issuer.private.jwk.json")
    (root / "fixtures").mkdir()
    shutil.copy(key, root / "fixtures" / "TEST-ONLY-issuer.private.jwk.json")
    report = next(_signed_reports())
    (vendor / "examples" / "appendix-a" / "report.jwt").write_bytes(sign_report(EXAMPLES, report))
    found = {(finding.file, finding.rule) for finding in check_suite(root).findings}
    assert found == {
        ("vendor/off-specification/examples/appendix-a/key.json", "committed-private-jwk"),
        ("vendor/off-specification/TEST-ONLY-issuer.private.jwk.json", "committed-private-jwk"),
        ("fixtures/TEST-ONLY-issuer.private.jwk.json", "committed-private-jwk"),
        ("vendor/off-specification/examples/appendix-a/report.jwt", "committed-jws"),
    }


def test_git_tracks_no_jws_and_no_other_private_key() -> None:
    """AC-4: in the repository, no JWS is tracked and the only private keys are the published."""
    git = shutil.which("git")
    if git is None or not (REPO / ".git").exists():
        pytest.skip("not a git checkout")
    tracked = subprocess.run(  # noqa: S603 - fixed git command
        [git, "ls-files", "-z"], cwd=REPO, capture_output=True, check=True
    ).stdout.decode("utf-8")
    paths = [path for path in tracked.split("\0") if path]
    assert not [path for path in paths if path.endswith((".jws", ".jwt"))]
    keys = [path for path in paths if path.endswith(".private.jwk.json")]
    assert len(keys) == PUBLISHED_KEYS
    assert all(path.startswith("vendor/off-specification/examples/") for path in keys)


def test_generate_out_copies_the_vendored_examples(tmp_path: Path) -> None:
    root = _suite_with(tmp_path, VERIFIER_A)
    out = tmp_path / "out"
    assert generate_suite(root, out=out).errors == ()
    assert (out / "vendor" / "off-specification" / "SHA256SUMS").is_file()
    assert (out / "cases" / "core-verifier" / VERIFIER_A / "report.jwt").is_file()
