"""``off-conformance generate`` (PROJ-4 AC-1 to AC-11, AC-13, AC-20, AC-21, EC-1 to EC-10)."""

import base64
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import rfc8785

from helpers import (
    EXAMPLES,
    GENERATOR_EXAMPLES,
    REQUIRES_SYMLINKS,
    Suite,
    copy_sources,
    sha256,
)
from off_conformance import cli, ecdsa, generator
from off_conformance.cli import EXIT_FINDINGS, EXIT_INTERNAL, EXIT_OK, EXIT_USAGE, main
from off_conformance.generator import Kind, build_case, generate_suite
from off_conformance.keys import CURVE_ORDER, TestKey, derive_key
from off_conformance.layout import UnknownCaseError, find_cases
from off_conformance.suite_check import check_suite

REPO = Path(__file__).resolve().parents[1]
VE = "core-verifier"
VERIFIER = "verifier-expired-report-001"
EVALUATOR = "evaluator-expired-report-001"
ISSUER = "issuer-report-credential-001"
VALIDATOR = "validator-profile-unknown-member-001"


def tree(root: Path) -> dict[str, bytes]:
    """Every file below ``root`` with its bytes."""
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def mtimes(root: Path) -> dict[str, int]:
    return {
        path.relative_to(root).as_posix(): path.stat().st_mtime_ns
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def b64decode(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4))


@pytest.fixture
def sources(tmp_path: Path) -> Path:
    """The sources of the valid example suite, not generated (a fresh checkout)."""
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    return root


def case_dir(root: Path, cls: str, ident: str) -> Path:
    return root / "cases" / cls / ident


def manifest_path(root: Path, cls: str = VE, ident: str = VERIFIER) -> Path:
    return case_dir(root, cls, ident) / "src" / "manifest.json"


def edit_manifest(root: Path, change: Any, cls: str = VE, ident: str = VERIFIER) -> None:
    path = manifest_path(root, cls, ident)
    document = load(path)
    change(document)
    write_json(path, document)


# AC-1 ---------------------------------------------------------------------------------------


def test_every_output_exists_with_placeholders_replaced(sources: Path) -> None:
    """AC-1."""
    result = generate_suite(sources)
    assert result.errors == ()
    verifier = case_dir(sources, VE, VERIFIER)
    assert sorted(tree(verifier)) == [
        ".gitignore",
        "artifacts.json",
        "case.json",
        "report.credential.json",
        "report.jws",
        "src/case.json",
        "src/manifest.json",
        "trust-policy.json",
    ]
    for path in verifier.rglob("*.json"):
        if "src" not in path.parts:
            assert b'"@digest:' not in path.read_bytes()
            assert b'"@key:' not in path.read_bytes()
    index = load(verifier / "artifacts.json")
    assert index == {
        "artifacts": [
            {
                "id": "https://validator.example/reports/2026-0042",
                "digest": {
                    "algorithm": "sha-256",
                    "value": sha256((verifier / "report.jws").read_bytes()),
                },
                "path": "report.jws",
            },
            {
                "id": "https://verifier.example/policies/default",
                "digest": {
                    "algorithm": "sha-256",
                    "value": sha256((verifier / "trust-policy.json").read_bytes()),
                },
                "path": "trust-policy.json",
            },
        ]
    }
    case = load(verifier / "case.json")
    assert case["inputs"]["report"]["digest"]["value"] == index["artifacts"][0]["digest"]["value"]
    assert check_suite(sources).findings == ()


def test_index_false_outputs_are_not_indexed_but_can_be_digest_targets(sources: Path) -> None:
    """AC-1, EC-2."""

    def change(document: Any) -> None:
        document["artifacts"].append({"source": "note.json", "output": "note.json", "index": False})

    edit_manifest(sources, change)
    src = case_dir(sources, VE, VERIFIER) / "src"
    write_json(src / "note.json", {"report": "@digest:report.jws"})
    write_json(
        src / "case.json",
        {**load(src / "case.json"), "description": "@digest:note.json"},
    )
    assert generate_suite(sources).errors == ()
    verifier = case_dir(sources, VE, VERIFIER)
    paths = [entry["path"] for entry in load(verifier / "artifacts.json")["artifacts"]]
    assert "note.json" not in paths
    note = (verifier / "note.json").read_bytes()
    assert load(verifier / "case.json")["description"] == sha256(note)
    assert load(verifier / "note.json")["report"] == sha256((verifier / "report.jws").read_bytes())


# AC-2, AC-3 ---------------------------------------------------------------------------------


def test_second_run_changes_nothing(sources: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-2: same bytes, same modification times."""
    assert main(["generate", str(sources)]) == EXIT_OK
    before, times = tree(sources), mtimes(sources)
    capsys.readouterr()
    assert main(["generate", str(sources)]) == EXIT_OK
    assert tree(sources) == before
    assert mtimes(sources) == times
    assert "4 cases built, 0 files written, 0 files removed" in capsys.readouterr().out


def _golden() -> dict[str, dict[str, str]]:
    """The golden digests per example suite (``tests/examples/golden.sha256``)."""
    golden: dict[str, dict[str, str]] = {"valid": {}, "generator": {}}
    text = (REPO / "tests" / "examples" / "golden.sha256").read_text(encoding="utf-8")
    for line in text.splitlines():
        digest, name = line.split("  ", 1)
        suite, path = name.split("/", 1)
        golden[suite][path] = digest
    return golden


@pytest.mark.parametrize(
    ("name", "source"), [("valid", EXAMPLES), ("generator", GENERATOR_EXAMPLES)]
)
def test_generated_files_match_the_golden_digests(name: str, source: Path, tmp_path: Path) -> None:
    """AC-3: every generated file of the example suites, including JWS and keys."""
    copy_sources(source, tmp_path)
    assert generate_suite(tmp_path).errors == ()
    actual = {
        path: sha256(data)
        for path, data in tree(tmp_path / "cases").items()
        if "/src/" not in f"/{path}"
    }
    assert actual == _golden()[name]


def test_committed_generated_files_match_the_golden_digests() -> None:
    """AC-3: the committed outputs are the ones the golden digests describe."""
    for name, source in (("valid", EXAMPLES), ("generator", GENERATOR_EXAMPLES)):
        for path, digest in _golden()[name].items():
            file = source / "cases" / path
            if file.exists():
                assert sha256(file.read_bytes()) == digest, path


def test_output_does_not_depend_on_locale_or_directory(
    sources: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-3: another working directory and locale give the same bytes."""
    generate_suite(sources)
    other = tmp_path / "other place" / "suite"
    copy_sources(EXAMPLES, other)
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.setenv("LANG", "tr_TR.UTF-8")
    monkeypatch.chdir(other / "cases")
    assert generate_suite(Path("..")).errors == ()
    assert tree(other / "cases") == tree(sources / "cases")


# AC-4 ---------------------------------------------------------------------------------------


def test_stale_files_are_removed_and_listed(
    sources: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-4."""
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    (verifier / "old.json").write_text("{}")
    (verifier / "nested" / "deeper").mkdir(parents=True)
    (verifier / "nested" / "deeper" / "x.txt").write_text("x")
    (verifier / ".DS_Store").write_text("x")
    (verifier / "src" / "notes.txt").write_text("kept")
    assert main(["generate", str(sources)]) == EXIT_OK
    out = capsys.readouterr().out
    prefix = f"cases/{VE}/{VERIFIER}"
    assert f"removed {prefix}/.DS_Store\n" in out
    assert f"removed {prefix}/nested/deeper/x.txt\n" in out
    assert f"removed {prefix}/old.json\n" in out
    assert f"{VE}: 1 case built, 0 files written, 3 files removed" in out
    assert not (verifier / "old.json").exists()
    assert not (verifier / "nested").exists()
    assert (verifier / "src" / "notes.txt").exists()


@REQUIRES_SYMLINKS
def test_symbolic_link_directory_is_stale(sources: Path, tmp_path: Path) -> None:
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    (tmp_path / "elsewhere").mkdir()
    (tmp_path / "elsewhere" / "keep.txt").write_text("x")
    os.symlink(tmp_path / "elsewhere", verifier / "link")
    result = generate_suite(sources)
    assert f"cases/{VE}/{VERIFIER}/link" in result.removed
    assert (tmp_path / "elsewhere" / "keep.txt").exists()


def test_output_replaces_a_directory_of_the_same_name(sources: Path) -> None:
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    (verifier / "case.json").unlink()
    (verifier / "case.json").mkdir()
    (verifier / "case.json" / "x").write_text("x")
    assert generate_suite(sources).errors == ()
    assert (verifier / "case.json").is_file()


# AC-5 ---------------------------------------------------------------------------------------


def test_case_option_builds_only_those_cases(
    sources: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-5."""
    args = ["generate", str(sources), "--case", VERIFIER, "--case", ISSUER]
    assert main(args) == EXIT_OK
    assert (case_dir(sources, VE, VERIFIER) / "case.json").exists()
    assert (case_dir(sources, "core-issuer", ISSUER) / "case.json").exists()
    assert not (case_dir(sources, "core-evaluator", EVALUATOR) / "case.json").exists()
    assert "2 cases built" in capsys.readouterr().out


def test_unknown_case_exits_2(sources: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-5."""
    assert main(["generate", str(sources), "--case", "verifier-missing-001"]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no such case: verifier-missing-001" in captured.err
    with pytest.raises(UnknownCaseError):
        generate_suite(sources, ["nope"])


# AC-6, EC-9 ---------------------------------------------------------------------------------


def test_out_writes_a_complete_copy(
    sources: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-6."""
    for name in ("LICENSE", "LICENSE-DATA"):
        shutil.copyfile(REPO / name, sources / name)
    shutil.copytree(REPO / "schema", sources / "schema")
    before, times = tree(sources), mtimes(sources)
    out = tmp_path / "copy"
    assert main(["generate", str(sources), "--out", str(out)]) == EXIT_OK
    assert tree(sources) == before
    assert mtimes(sources) == times
    assert "generated copy of the suite in" in capsys.readouterr().out
    copied = tree(out)
    for name in (
        "LICENSE",
        "LICENSE-DATA",
        "schema/case.schema.json",
        "schema/artifacts.schema.json",
        "fixtures/policies/trust-policy.json",
        f"cases/{VE}/{VERIFIER}/report.jws",
        f"cases/{VE}/{VERIFIER}/trust-policy.json",
        f"cases/{VE}/{VERIFIER}/src/manifest.json",
        "cases/core-issuer/issuer-report-credential-001/keys/TEST-ONLY-issuer-a.private.jwk.json",
    ):
        assert name in copied, name
    reference = tmp_path / "reference"
    copy_sources(EXAMPLES, reference)
    generate_suite(reference)
    copied_cases = {k[len("cases/") :]: v for k, v in copied.items() if k.startswith("cases/")}
    assert copied_cases == tree(reference / "cases")
    assert check_suite(out).findings == ()


def test_out_into_an_empty_directory(sources: Path, tmp_path: Path) -> None:
    """EC-9."""
    out = tmp_path / "empty"
    out.mkdir()
    assert generate_suite(sources, out=out).errors == ()
    assert (out / "cases").is_dir()


@pytest.mark.parametrize("kind", ["non-empty", "file", "inside-cases"])
def test_out_that_cannot_be_used_exits_2(
    sources: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    """EC-9."""
    if kind == "non-empty":
        out = tmp_path / "full"
        out.mkdir()
        (out / "x").write_text("x")
    elif kind == "file":
        out = tmp_path / "file"
        out.write_text("x")
    else:
        out = sources / "cases" / "copy"
    before = tree(tmp_path)
    assert main(["generate", str(sources), "--out", str(out)]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "output directory" in captured.err
    assert tree(tmp_path) == before


# AC-7, AC-8 ---------------------------------------------------------------------------------


def test_case_with_an_error_is_not_written_and_others_are(
    sources: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-7, AC-8."""
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    before = tree(verifier)
    write_json(
        verifier / "src" / "case.json",
        {**load(verifier / "src" / "case.json"), "title": "@digest:nothing.json"},
    )
    (verifier / "stale.txt").write_text("x")
    (case_dir(sources, "core-issuer", ISSUER) / "case.json").unlink()
    assert main(["generate", str(sources)]) == EXIT_FINDINGS
    captured = capsys.readouterr()
    lines = captured.out.splitlines()
    assert lines[0] == (
        f"{VERIFIER}: cases/{VE}/{VERIFIER}/src/case.json#/title: placeholder-target: "
        "@digest:nothing.json names no output of the case"
    )
    assert "core-issuer: 1 case built, 1 file written, 0 files removed" in lines
    assert f"{VE}: 0 cases built, 0 files written, 0 files removed, 1 case with errors" in lines
    assert "3 cases built, 1 file written, 0 files removed, 1 case with errors" in lines
    assert "1 error" in captured.err
    assert {k: v for k, v in tree(verifier).items() if not k.startswith("src/")} == {
        **{k: v for k, v in before.items() if not k.startswith("src/")},
        "stale.txt": b"x",
    }


def test_summary_per_class(sources: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """AC-8."""
    assert main(["generate", str(sources)]) == EXIT_OK
    captured = capsys.readouterr()
    assert captured.out == (
        "core-evaluator: 1 case built, 7 files written, 0 files removed\n"
        "core-verifier: 1 case built, 6 files written, 0 files removed\n"
        "core-validator: 1 case built, 3 files written, 0 files removed\n"
        "core-issuer: 1 case built, 5 files written, 0 files removed\n"
        "4 cases built, 21 files written, 0 files removed\n"
    )
    assert captured.err == ""


def test_default_suite_is_the_current_directory(
    sources: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(sources)
    assert main(["generate"]) == EXIT_OK
    assert "4 cases built" in capsys.readouterr().out


def test_empty_suite(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["generate", str(tmp_path)]) == EXIT_OK
    assert "0 cases built, 0 files written, 0 files removed" in capsys.readouterr().out


def test_missing_suite_directory_exits_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-8."""
    assert main(["generate", str(tmp_path / "missing")]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert captured.err.startswith("usage: off-conformance generate")
    assert "does not exist" in captured.err


def test_unknown_option_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    """AC-8."""
    with pytest.raises(SystemExit) as exit_info:
        main(["generate", "--unknown"])
    assert exit_info.value.code == EXIT_USAGE


def test_internal_error_exits_3(
    sources: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-8."""

    def broken(*args: object, **kwargs: object) -> object:
        raise KeyError("boom")

    monkeypatch.setattr(cli, "generate_suite", broken)
    assert main(["generate", str(sources)]) == EXIT_INTERNAL
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "internal error: KeyError" in captured.err


# AC-9, AC-10, EC-8 --------------------------------------------------------------------------


def test_raw_source_is_copied_byte_for_byte(sources: Path) -> None:
    """AC-9, EC-8: BOM, invalid UTF-8, odd formatting and duplicates stay; tokens are
    replaced."""
    validator = case_dir(sources, "core-validator", VALIDATOR)
    raw = (
        b'\xef\xbb\xbf{ "a":1, "a" : 2,\r\n "bad": "\xff\xfe",'
        b' "key": "@key:issuer-a.x", "lit": "@@key:x", "other": "@note" }'
    )
    (validator / "src" / "profile.json").write_bytes(raw)
    assert generate_suite(sources).errors == ()
    expected = raw.replace(
        b'"@key:issuer-a.x"', b'"' + derive_key("issuer-a").x_b64.encode() + b'"'
    )
    expected = expected.replace(b'"@@key:x"', b'"@key:x"')
    assert (validator / "profile.json").read_bytes() == expected


def test_double_at_escapes_a_literal_at(sources: Path) -> None:
    """AC-10."""
    generate_suite(sources)
    request = load(case_dir(sources, "core-evaluator", EVALUATOR) / "request.json")
    assert request["note"].startswith("@digest:report.jws is written literally")


# AC-11 --------------------------------------------------------------------------------------


def test_shared_fixture_resolves_in_each_case(sources: Path) -> None:
    """AC-11."""
    generate_suite(sources)
    key = derive_key("issuer-a")
    copies = [
        case_dir(sources, "core-evaluator", EVALUATOR) / "trust-policy.json",
        case_dir(sources, VE, VERIFIER) / "trust-policy.json",
    ]
    for copy in copies:
        jwk = load(copy)["trustedIssuers"][0]["publicKeyJwk"]
        assert (jwk["x"], jwk["y"]) == (key.x_b64, key.y_b64)
    assert copies[0].read_bytes() == copies[1].read_bytes()


def test_shared_fixture_digest_resolves_in_the_context_of_the_case(sources: Path) -> None:
    """AC-11: a @digest in a fixture names an output of the case that uses it."""
    fixture = sources / "fixtures" / "with-digest.json"
    write_json(fixture, {"policy": "@digest:trust-policy.json"})
    for cls, ident in ((VE, VERIFIER), ("core-evaluator", EVALUATOR)):

        def change(document: Any) -> None:
            document["artifacts"].append(
                {
                    "id": "https://x.example/d",
                    "source": "fixtures:with-digest.json",
                    "output": "d.json",
                }
            )

        edit_manifest(sources, change, cls, ident)
    assert generate_suite(sources).errors == ()
    for cls, ident in ((VE, VERIFIER), ("core-evaluator", EVALUATOR)):
        directory = case_dir(sources, cls, ident)
        assert load(directory / "d.json")["policy"] == sha256(
            (directory / "trust-policy.json").read_bytes()
        )
        assert "/d.json\n" in (directory / ".gitignore").read_text()


# AC-13 --------------------------------------------------------------------------------------


def test_issuer_private_key_file(sources: Path) -> None:
    """AC-13."""
    generate_suite(sources)
    issuer = case_dir(sources, "core-issuer", ISSUER)
    path = issuer / "keys" / "TEST-ONLY-issuer-a.private.jwk.json"
    jwk = load(path)
    key = derive_key("issuer-a")
    assert jwk == key.private_jwk()
    assert int.from_bytes(b64decode(jwk["d"])) == key.d
    case = load(issuer / "case.json")
    assert case["inputs"]["privateKey"]["digest"]["value"] == sha256(path.read_bytes())


def _git_ignored(path: str) -> bool:
    git = shutil.which("git")
    assert git is not None
    result = subprocess.run(  # noqa: S603 - fixed arguments
        [git, "check-ignore", "--no-index", "-q", path], cwd=REPO, check=False
    )
    return result.returncode == 0


@pytest.mark.parametrize(
    ("path", "ignored"),
    [
        ("cases/core-issuer/issuer-x-001/keys/TEST-ONLY-issuer-a.private.jwk.json", True),
        ("cases/core-verifier/verifier-x-001/report.jwt", True),
        ("cases/core-verifier/verifier-x-001/sub/report.jws", True),
        ("tests/examples/valid/cases/core-verifier/x/report.jws", True),
        ("tests/examples/valid/cases/core-verifier/x/trust-policy.json", False),
        (f"tests/examples/valid/cases/{VE}/{VERIFIER}/trust-policy.json", True),
        ("cases/core-verifier/verifier-x-001/case.json", False),
        ("cases/core-verifier/verifier-x-001/report.credential.json", False),
        ("fixtures/credentials/report.credential.json", False),
    ],
)
def test_gitignore_covers_generated_files(path: str, ignored: bool) -> None:
    """AC-13, AC-32."""
    assert _git_ignored(path) is ignored


def test_gitattributes_marks_cases_and_fixtures_binary() -> None:
    """AC-32."""
    lines = (REPO / ".gitattributes").read_text().splitlines()
    assert "cases/** -text" in lines
    assert "fixtures/** -text" in lines


# AC-20, AC-21 -------------------------------------------------------------------------------


def test_signature_that_does_not_verify_writes_nothing(sources: Path) -> None:
    """AC-20."""

    def broken(key: TestKey, k: int, message: bytes) -> ecdsa.Signature:
        r, s = ecdsa.sign_with_nonce(key, k, message)
        return r, (s + 1) % CURVE_ORDER

    edit_manifest(sources, lambda d: d["artifacts"][0]["sign"].update(nonce="short-s"))
    result = generate_suite(sources, signer=broken)
    assert [(error.rule, error.pointer) for error in result.errors] == [
        ("signature-invalid", "/artifacts/0/sign")
    ]
    assert sorted(tree(case_dir(sources, VE, VERIFIER))) == ["src/case.json", "src/manifest.json"]
    assert (case_dir(sources, "core-issuer", ISSUER) / "case.json").exists()


def test_credential_output_is_the_decoded_payload(sources: Path) -> None:
    """AC-21."""
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    readable = (verifier / "report.credential.json").read_bytes()
    payload = b64decode((verifier / "report.jws").read_text().split(".")[1])
    assert rfc8785.dumps(json.loads(readable)) == payload
    assert b'"score": 1.50' in readable
    assert readable.endswith(b"}\n")


def test_credential_output_follows_payload_operations(sources: Path) -> None:
    """AC-21: the readable credential is what was signed."""
    edit_manifest(
        sources,
        lambda d: d["artifacts"][0]["sign"].update(operations=["payload-wrap-vc"]),
    )
    generate_suite(sources)
    verifier = case_dir(sources, VE, VERIFIER)
    assert list(load(verifier / "report.credential.json")) == ["vc"]


# EC-1, EC-3, EC-7, EC-10 --------------------------------------------------------------------


def test_digest_cycle_is_an_error(sources: Path) -> None:
    """EC-1."""
    src = case_dir(sources, VE, VERIFIER) / "src"

    def change(document: Any) -> None:
        document["artifacts"] += [
            {"id": "https://x.example/a", "source": "a.json", "output": "a.json"},
            {"id": "https://x.example/b", "source": "b.json", "output": "b.json"},
        ]

    edit_manifest(sources, change)
    write_json(src / "a.json", {"b": "@digest:b.json"})
    write_json(src / "b.json", {"a": "@digest:a.json"})
    errors = generate_suite(sources).errors
    assert len(errors) == 1
    error = errors[0]
    assert error.rule == "placeholder-cycle"
    assert error.message.endswith(": a.json -> b.json -> a.json")
    assert error.file == f"cases/{VE}/{VERIFIER}/src/a.json"
    assert error.pointer == "/b"


def test_self_reference_is_a_cycle(sources: Path) -> None:
    src = case_dir(sources, VE, VERIFIER) / "src"
    write_json(src / "case.json", {**load(src / "case.json"), "title": "@digest:case.json"})
    errors = generate_suite(sources).errors
    assert [error.rule for error in errors] == ["placeholder-cycle"]
    assert errors[0].message.endswith("case.json -> case.json")


def test_changed_fixture_is_reported_until_generate(sources: Path) -> None:
    """EC-3."""
    generate_suite(sources)
    fixture = sources / "fixtures" / "policies" / "trust-policy.json"
    write_json(fixture, {**load(fixture), "comment": "changed"})
    rules = {(f.case_id, f.file.rsplit("/", 1)[1], f.rule) for f in check_suite(sources).findings}
    for case_id in (VERIFIER, EVALUATOR):
        assert (case_id, "artifacts.json", "generated-differs") in rules
        assert (case_id, "case.json", "generated-differs") in rules
        assert (case_id, "trust-policy.json", "generated-differs") in rules
    generate_suite(sources)
    assert check_suite(sources).findings == ()


def test_interrupted_run_is_completed_by_the_next(
    sources: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EC-10: a run that stops after some files is detected by check and completed by
    generate."""
    generate_suite(sources)
    reference = tree(sources)
    write_json(
        sources / "fixtures" / "policies" / "trust-policy.json",
        {**load(sources / "fixtures" / "policies" / "trust-policy.json"), "comment": "v2"},
    )
    real = generator._write_atomic
    calls = 0

    def interrupted(target: Path, data: bytes) -> None:
        nonlocal calls
        calls += 1
        if calls == 3:
            target.with_name(f".{target.name}.generate-tmp").write_bytes(data[:5])
            raise KeyboardInterrupt
        real(target, data)

    monkeypatch.setattr(generator, "_write_atomic", interrupted)
    with pytest.raises(KeyboardInterrupt):
        generate_suite(sources)
    monkeypatch.setattr(generator, "_write_atomic", real)
    assert check_suite(sources).findings != ()
    result = generate_suite(sources)
    assert result.errors == ()
    assert any(path.endswith(".generate-tmp") for path in result.removed)
    assert check_suite(sources).findings == ()
    assert tree(sources) != reference


def test_build_case_reports_kinds(sources: Path) -> None:
    cases, _ = find_cases(sources)
    kinds = {
        (build.case.name, file.path): file.kind
        for build in (build_case(sources, case) for case in cases)
        for file in build.files
    }
    assert kinds[(VERIFIER, "report.jws")] is Kind.SIGNED
    assert kinds[(VERIFIER, "trust-policy.json")] is Kind.FIXTURE_COPY
    assert kinds[(VERIFIER, "report.credential.json")] is Kind.COMMITTED
    assert kinds[(VERIFIER, ".gitignore")] is Kind.COMMITTED
    assert kinds[(ISSUER, "keys/TEST-ONLY-issuer-a.private.jwk.json")] is Kind.KEY


def test_generator_example_suite_has_one_case_per_operation_and_nonce() -> None:
    """AC-34."""
    operations: set[str] = set()
    nonces: set[str] = set()
    for manifest in GENERATOR_EXAMPLES.glob("cases/*/*/src/manifest.json"):
        for entry in load(manifest)["artifacts"]:
            sign = entry.get("sign")
            if sign is None:
                continue
            nonce = sign.get("nonce", "rfc6979")
            nonces.add("label:" if nonce.startswith("label:") else nonce)
            for operation in sign.get("operations", []):
                operations.add(operation if isinstance(operation, str) else operation["op"])
    from off_conformance.operations import CATALOGUE

    assert operations == set(CATALOGUE)
    assert nonces == {"rfc6979", "label:", "short-r", "short-s"}


def test_example_suites_pass_check(tmp_path: Path) -> None:
    """AC-34."""
    for name, source in (("valid", EXAMPLES), ("generator", GENERATOR_EXAMPLES)):
        suite = Suite.create(tmp_path / name, source)
        assert check_suite(suite.root).findings == ()
