"""PROJ-13: the release script (scripts/release.py): guards, set-version, immutability, archive
and notes (AC-1, AC-8, AC-14, AC-16, AC-17, EC-1, EC-2)."""

import json
import runpy
import sys
from pathlib import Path

import pytest

from off_conformance.coverage import coverage_report, read_links
from off_conformance.release import cli, notes
from off_conformance.release.immutability import Comparison
from off_conformance.release.version import VersionError
from release_support import REQUIRES_GIT_CHECKOUT, ROOT, GitRepo, project_repo, suite_repo


def _run(capsys: pytest.CaptureFixture[str], repo: Path, *args: str) -> tuple[int, str, str]:
    capsys.readouterr()
    code = cli.main(["--repo", str(repo), *args])
    captured = capsys.readouterr()
    return code, captured.out, captured.err


@pytest.fixture
def repo(tmp_path: Path) -> GitRepo:
    """A repository at 0.3.0.dev1 on main, tagged 0.3.0.dev1, with a feature branch."""
    made = project_repo(tmp_path / "repo")
    made.commit("release")
    made.tag("0.3.0.dev1")
    made.git("update-ref", "refs/remotes/origin/main", "HEAD")
    made.git("checkout", "--quiet", "-b", "feature")
    made.write("feature.txt", "x\n")
    made.commit("feature")
    made.tag("0.3.0.dev9")
    made.tag("v0.3.0.dev1")
    made.git("checkout", "--quiet", "main")
    return made


def test_guard_passes_for_a_tag_on_main(capsys: pytest.CaptureFixture[str], repo: GitRepo) -> None:
    """AC-8: a tag of the scheme, on main, equal to pyproject.toml, with its section passes."""
    code, out, err = _run(
        capsys, repo.path, "guard", "--version", "0.3.0.dev1", "--tag", "0.3.0.dev1"
    )
    assert (code, err) == (0, "")
    assert "0.3.0.dev1 may be released from 0.3.0.dev1" in out


def test_guard_dry_run_skips_the_main_check(
    capsys: pytest.CaptureFixture[str], repo: GitRepo
) -> None:
    """AC-16: a dry run has no tag; the main-branch check is skipped with a message."""
    code, out, _err = _run(capsys, repo.path, "guard", "--version", "0.3.0.dev1")
    assert code == 0
    assert "check 'tag commit is on main' is skipped" in out


@pytest.mark.parametrize(
    ("tag", "wanted", "message"),
    [
        ("v0.3.0.dev1", "v0.3.0.dev1", "tag format: 'v0.3.0.dev1' is not a version of the scheme"),
        ("0.3.0.dev9", "0.3.0.dev9", "which is not reachable from origin/main"),
        ("0.3.0.dev9", "0.3.0.dev9", "pyproject.toml carries '0.3.0.dev1', not '0.3.0.dev9'"),
        ("0.3.0.dev9", "0.3.0.dev9", "CHANGELOG.md has no section '## [0.3.0.dev9]"),
        ("0.3.0.dev1", "0.3.0.dev2", "the tag '0.3.0.dev1' is not the version '0.3.0.dev2'"),
    ],
    ids=["format", "not-on-main", "version-mismatch", "no-changelog-section", "tag-not-version"],
)
def test_guard_fails_before_building(
    capsys: pytest.CaptureFixture[str], repo: GitRepo, tag: str, wanted: str, message: str
) -> None:
    """AC-8, EC-1, EC-2: wrong format, a tag off main, a version mismatch or a missing
    CHANGELOG.md section fail with a clear message."""
    code, _out, err = _run(capsys, repo.path, "guard", "--version", wanted, "--tag", tag)
    assert code == 1
    assert message in err


def test_guard_old_tag_form(capsys: pytest.CaptureFixture[str], repo: GitRepo) -> None:
    """EC-1: a tag 0.3-draft.1 fails the format check."""
    repo.tag("0.3-draft.1")
    code, _out, err = _run(
        capsys, repo.path, "guard", "--version", "0.3-draft.1", "--tag", "0.3-draft.1"
    )
    assert code == 1
    assert "tag format: '0.3-draft.1' is not a version of the scheme" in err


def test_guard_without_changelog(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """AC-8: a commit without CHANGELOG.md fails the section check."""
    made = project_repo(tmp_path / "repo")
    made.remove("CHANGELOG.md")
    made.commit("no changelog")
    code, _out, err = _run(capsys, made.path, "guard", "--version", "0.3.0.dev1")
    assert code == 1
    assert "CHANGELOG.md has no section" in err


def test_set_version(capsys: pytest.CaptureFixture[str], repo: GitRepo) -> None:
    """AC-1: set-version writes the version or fails with a clear message."""
    code, out, _err = _run(capsys, repo.path, "set-version", "0.3.0.dev2")
    assert code == 0
    assert "version 0.3.0.dev2 set (pyproject.toml, uv.lock changed)" in out
    code, out, _err = _run(capsys, repo.path, "set-version", "0.3.0.dev2")
    assert "(already set)" in out
    code, _out, err = _run(capsys, repo.path, "set-version", "0.3.0.dev5")
    assert code == 1
    assert "set-version: CHANGELOG.md has no section for 0.3.0.dev5" in err


def test_immutability_first_release_is_skipped(
    capsys: pytest.CaptureFixture[str], repo: GitRepo
) -> None:
    """AC-14: without a previous release tag the check is skipped with a message."""
    code, out, _err = _run(capsys, repo.path, "immutability")
    assert code == 0
    assert "no release tag lower than 0.3.0.dev1: first release, the check is skipped" in out


def _case(status: str = "active", expected: str = "fit") -> bytes:
    document = {"id": "evaluator-a-001", "status": status, "expected": {"outcome": expected}}
    if status == "withdrawn":
        document["withdrawnReason"] = "Wrong."
    return json.dumps(document).encode()


def test_immutability_against_the_previous_tag(
    capsys: pytest.CaptureFixture[str], repo: GitRepo
) -> None:
    """AC-13, AC-14: the previous release is the highest lower tag; a change fails, naming case
    and member; an allowed transition passes."""
    case = "cases/core-evaluator/evaluator-a-001/case.json"
    repo.write(case, _case())
    repo.commit("case")
    repo.tag("0.3.0.dev2")
    repo.write(case, _case("withdrawn"))
    repo.commit("withdraw")
    code, out, _err = _run(capsys, repo.path, "immutability", "--version", "0.3.0.dev3")
    assert code == 0
    assert "every case of 0.3.0.dev2 is unchanged (0 new, 1 status transition(s))" in out
    repo.write(case, _case(expected="unfit"))
    repo.commit("edit")
    code, _out, err = _run(capsys, repo.path, "immutability", "--version", "0.3.0.dev3")
    assert code == 1
    assert "immutability: evaluator-a-001: case.json: expected: changed" in err
    assert "1 difference(s) to 0.3.0.dev2" in err


def test_errors_are_reported_with_exit_1(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A path that is not a git repository is a clear error."""
    code, _out, err = _run(capsys, tmp_path, "immutability")
    assert code == 1
    assert err.startswith("release.py: immutability: git rev-parse --show-toplevel")


def test_archive_command(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """AC-4, AC-5: archive builds both archives (twice) and writes SHA256SUMS."""
    made = suite_repo(tmp_path / "repo")
    out = tmp_path / "dist"
    code, stdout, err = _run(capsys, made.path, "archive", "--out", str(out), "--twice")
    assert (code, err) == (0, "")
    assert "two builds are byte-identical" in stdout
    sums = (out / "SHA256SUMS").read_text(encoding="utf-8")
    assert "off-conformance-0.3.0.dev1.tar.gz" in sums
    assert "off-conformance-0.3.0.dev1.zip" in sums
    code, _stdout, _err = _run(capsys, made.path, "archive", "--out", str(tmp_path / "d2"))
    assert code == 0
    assert (tmp_path / "d2" / "SHA256SUMS").read_text(encoding="utf-8") == sums


def test_script_runs_main(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """scripts/release.py is a thin wrapper around off_conformance.release.cli.main."""
    monkeypatch.setattr(sys, "argv", ["release.py", "--repo", str(tmp_path), "immutability"])
    with pytest.raises(SystemExit) as raised:
        runpy.run_path(str(ROOT / "scripts" / "release.py"), run_name="__main__")
    assert raised.value.code == 1


@REQUIRES_GIT_CHECKOUT
def test_notes_of_the_suite(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    """AC-17: CHANGELOG.md section, then specification version, vendored commit, protocol
    version, cases per class and status, disputed cases with issues, gate value, changes."""
    target = tmp_path / "notes.md"
    code, _out, err = _run(capsys, ROOT, "notes", "--version", "0.3.0.dev1", "--out", str(target))
    assert (code, err) == (0, "")
    text = target.read_text(encoding="utf-8")
    assert text.startswith("The first release of the suite")
    assert "- Specification version: OFF 0.3-draft" in text
    assert f"`{notes.vendored_commit(ROOT)}`" in text
    assert len(notes.vendored_commit(ROOT)) == 40
    assert "- Adapter protocol version: 1" in text
    assert "- Coverage gate: `--fail-under 100`" in text
    assert f"reached {coverage_report(ROOT).gate.text} %" in text
    links = read_links(ROOT)
    total = len(links)
    assert "| **all** |" in text and f"| {total} |" in text
    for link in links:
        if link.status == "disputed":
            assert f"- `{link.id}`: {link.issue}" in text
    assert "First release: there is no previous release to compare with." in text


@REQUIRES_GIT_CHECKOUT
def test_notes_to_stdout_and_changes(capsys: pytest.CaptureFixture[str]) -> None:
    """AC-17: the changes since the previous release: added, withdrawn, status changed."""
    code, out, _err = _run(capsys, ROOT, "notes")
    assert code == 0
    assert "## Summary" in out
    comparison = Comparison(
        (), ("a-001", "b-001"), (("c-001", "active", "withdrawn"), ("d-001", "disputed", "active"))
    )
    text = notes.summary(ROOT, comparison, "0.3.0.dev1")
    assert "Compared with 0.3.0.dev1:" in text
    assert "- Added (2): `a-001`, `b-001`" in text
    assert "- Withdrawn (1): `c-001`" in text
    assert "- Status changed (1): `d-001` (disputed → active)" in text
    empty = notes.summary(ROOT, Comparison((), ()), "0.3.0.dev1")
    assert "- Added (0): none" in empty
    assert "- Withdrawn (0): none" in empty
    assert "- Status changed (0): none" in empty


def test_notes_need_the_changelog_section(tmp_path: Path) -> None:
    """Release notes without the version's CHANGELOG.md section are an error."""
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
    with pytest.raises(VersionError, match=r"no section for 0\.3\.0\.dev1"):
        notes.release_notes(tmp_path, "0.3.0.dev1", None, None)


def test_gate_threshold_and_vendored_commit_fallbacks(tmp_path: Path) -> None:
    """Missing or unusual configuration gives "not set" / "unknown" instead of failing."""
    assert notes.gate_threshold(tmp_path) == "not set"
    (tmp_path / ".factory").mkdir()
    setup = tmp_path / ".factory" / "setup.json"
    setup.write_text('{"checks": {"coverage": "off-conformance coverage"}}', encoding="utf-8")
    assert notes.gate_threshold(tmp_path) == "not set"
    setup.write_text('{"checks": {"coverage": "x --fail-under 87.5"}}', encoding="utf-8")
    assert notes.gate_threshold(tmp_path) == "87.5"
    vendor = tmp_path / "vendor" / "off-specification"
    vendor.mkdir(parents=True)
    (vendor / "SOURCE.md").write_text("no commit\n", encoding="utf-8")
    assert notes.vendored_commit(tmp_path) == "unknown"
