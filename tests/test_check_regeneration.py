"""``off-conformance check`` regenerates the suite (PROJ-4 AC-27 to AC-31, EC-3)."""

import json
from pathlib import Path

import pytest

from helpers import EXAMPLES, copy_sources
from off_conformance.cli import EXIT_FINDINGS, EXIT_OK, main
from off_conformance.generator import generate_suite
from off_conformance.keys import b64url, derive_key
from off_conformance.suite_check import check_suite

VE = "core-verifier"
VERIFIER = "verifier-expired-report-001"
CASE = f"cases/{VE}/{VERIFIER}"


def tree(root: Path) -> dict[str, tuple[bytes, int]]:
    return {
        path.relative_to(root).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    return root


@pytest.fixture
def generated(sources: Path) -> Path:
    assert generate_suite(sources).errors == ()
    return sources


def _committed_only(root: Path) -> None:
    """Remove the git-ignored outputs, as in a fresh checkout of committed files."""
    for path in list((root / "cases").rglob("*")):
        rel = path.as_posix()
        if path.is_file() and (
            rel.endswith((".jws", ".jwt")) or "/keys/TEST-ONLY-" in rel or "trust-policy" in rel
        ):
            path.unlink()


def test_fresh_checkout_passes_and_nothing_is_written(
    generated: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-27."""
    _committed_only(generated)
    before = tree(generated)
    assert main(["check", str(generated)]) == EXIT_OK
    assert "4 cases checked, no findings" in capsys.readouterr().out
    assert tree(generated) == before


def test_sources_only_report_the_missing_committed_outputs(sources: Path) -> None:
    """AC-27, AC-28: without generate, every committed output is missing."""
    findings = check_suite(sources).findings
    assert {finding.rule for finding in findings} == {"generated-missing"}
    missing = {finding.file for finding in findings}
    assert f"{CASE}/case.json" in missing
    assert f"{CASE}/report.credential.json" in missing
    assert f"{CASE}/report.jws" not in missing
    assert all("run off-conformance generate" in finding.message for finding in findings)


@pytest.mark.parametrize(
    "file", ["case.json", "artifacts.json", "report.credential.json", ".gitignore"]
)
def test_committed_output_that_differs(generated: Path, file: str) -> None:
    """AC-28."""
    path = generated / CASE / file
    path.write_bytes(path.read_bytes() + b" ")
    findings = check_suite(generated).findings
    assert [(f.file, f.rule) for f in findings] == [(f"{CASE}/{file}", "generated-differs")]
    assert findings[0].message == (
        f"{file} differs from the bytes regenerated from the sources; run off-conformance generate"
    )


def test_ignored_output_that_differs(generated: Path) -> None:
    """AC-28: a present git-ignored output must still be current."""
    path = generated / CASE / "report.jws"
    path.write_bytes(path.read_bytes()[:-1])
    findings = check_suite(generated).findings
    assert [(f.file, f.rule) for f in findings] == [(f"{CASE}/report.jws", "generated-differs")]


def test_proj3_rules_apply_to_the_regenerated_case(generated: Path) -> None:
    """AC-27: a PROJ-3 finding in the sources is reported for the generated file."""
    source = generated / CASE / "src" / "case.json"
    document = json.loads(source.read_text())
    document["status"] = "draft"
    source.write_text(json.dumps(document, indent=2) + "\n")
    assert generate_suite(generated).errors == ()
    findings = check_suite(generated).findings
    assert [(f.file, f.pointer, f.rule) for f in findings] == [
        (f"{CASE}/case.json", "/status", "status-value")
    ]


def test_stale_file_is_a_finding(generated: Path) -> None:
    """AC-29 (replaces PROJ-3 EC-5)."""
    (generated / CASE / "notes.txt").write_text("x")
    (generated / CASE / "src" / "notes.txt").write_text("kept")
    findings = check_suite(generated).findings
    assert [(f.file, f.rule) for f in findings] == [(f"{CASE}/notes.txt", "stale-file")]
    assert "off-conformance generate removes it" in findings[0].message


def _jws() -> str:
    header = b64url(b'{"alg":"ES256"}')
    payload = b64url(b'{"iss":"x"}')
    return f"{header}.{payload}.{b64url(bytes(64))}"


def _private_jwk() -> dict[str, object]:
    return derive_key("guard-test").private_jwk()


@pytest.mark.parametrize(
    ("place", "content", "rule", "pointer"),
    [
        ("src/notes.txt", lambda: f"see {_jws()}\n".encode(), "committed-jws", ""),
        (
            "src/key.json",
            lambda: json.dumps({"keys": [_private_jwk()]}).encode(),
            "committed-private-jwk",
            "/keys/0",
        ),
        (
            "src/key.txt",
            lambda: b'not json "kty": "EC", "d": "x"',
            "committed-private-jwk",
            "",
        ),
    ],
)
def test_committed_jws_or_private_jwk_in_a_case(
    generated: Path, place: str, content: object, rule: str, pointer: str
) -> None:
    """AC-30."""
    assert callable(content)
    (generated / CASE / place).write_bytes(content())
    findings = [f for f in check_suite(generated).findings if f.rule == rule]
    assert [(f.case_id, f.file, f.pointer) for f in findings] == [
        (VERIFIER, f"{CASE}/{place}", pointer)
    ]


def test_committed_jws_in_fixtures(generated: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-30."""
    (generated / "fixtures" / "report.txt").write_text(_jws())
    (generated / "fixtures" / "key.json").write_text(json.dumps(_private_jwk()))
    assert main(["check", str(generated)]) == EXIT_FINDINGS
    lines = capsys.readouterr().out.splitlines()
    assert lines == [
        "fixtures: fixtures/key.json#: committed-private-jwk: contains a JWK with a private "
        "member d; private keys are generated as keys/TEST-ONLY-<name>.private.jwk.json and "
        "git-ignored, never committed",
        "fixtures: fixtures/report.txt#: committed-jws: contains a JWS compact serialization; "
        "JWS are generated and git-ignored, never committed",
    ]


def test_ignored_outputs_are_not_flagged(generated: Path) -> None:
    """AC-30: generated JWS, keys and fixture copies are git-ignored, so they are allowed."""
    issuer = generated / "cases" / "core-issuer" / "issuer-report-credential-001"
    assert (issuer / "keys" / "TEST-ONLY-issuer-a.private.jwk.json").exists()
    assert (generated / CASE / "report.jws").exists()
    assert check_suite(generated).findings == ()


def test_dotted_names_and_urls_are_not_jws(generated: Path) -> None:
    (generated / "fixtures" / "names.txt").write_text(
        "www.example.com a.b.c validator.example.reports eyJ.x.y"
    )
    assert check_suite(generated).findings == ()


def test_missing_manifest_is_a_finding(generated: Path) -> None:
    """AC-31."""
    (generated / CASE / "src" / "manifest.json").unlink()
    findings = check_suite(generated).findings
    assert [(f.file, f.rule) for f in findings] == [
        (f"{CASE}/src/manifest.json", "manifest-missing")
    ]


def test_case_option_reports_only_that_case(generated: Path) -> None:
    (generated / CASE / "notes.txt").write_text("x")
    (generated / "fixtures" / "report.txt").write_text(_jws())
    other = "evaluator-expired-report-001"
    assert check_suite(generated, [other]).findings == ()
    assert [f.rule for f in check_suite(generated, [VERIFIER]).findings] == ["stale-file"]


def test_failed_case_still_counts_for_suite_wide_rules(generated: Path) -> None:
    """A case with a generator error keeps its id for the duplicate-id rule of others."""
    evaluator = generated / "cases" / "core-evaluator" / "evaluator-expired-report-001"
    source = evaluator / "src" / "case.json"
    document = json.loads(source.read_text())
    document["id"] = VERIFIER
    source.write_text(json.dumps(document, indent=2) + "\n")
    assert generate_suite(generated).errors == ()
    (generated / CASE / "src" / "manifest.json").write_text("{")
    rules = {(f.case_id, f.rule) for f in check_suite(generated).findings}
    assert ("evaluator-expired-report-001", "id-duplicate") in rules
    assert (VERIFIER, "manifest-invalid") in rules


def test_unreadable_committed_output(generated: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    original = Path.read_bytes

    def failing(self: Path) -> bytes:
        working_tree = "src" not in self.parts and "off-conformance-check" not in str(self)
        if self.name == "report.credential.json" and working_tree:
            raise PermissionError(13, "Permission denied")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", failing)
    findings = check_suite(generated).findings
    assert [(f.file, f.rule) for f in findings] == [
        (f"{CASE}/report.credential.json", "unreadable")
    ]
