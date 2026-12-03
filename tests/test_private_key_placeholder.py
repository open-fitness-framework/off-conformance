"""The ``@key:<name>.d`` placeholder (PROJ-14, design section C): a private scalar that exists
only in git-ignored copies of shared fixtures, so the trust-policy case with a private key
member never commits key material."""

import json
from pathlib import Path
from typing import Any

import pytest

from helpers import EXAMPLES, copy_sources
from off_conformance.generator import generate_suite
from off_conformance.keys import b64url, derive_key
from off_conformance.placeholders import Placeholder, interpret, is_private_key_placeholder
from off_conformance.suite_check import check_suite

CASE = "cases/core-validator/validator-profile-unknown-member-001"
PRIVATE_POLICY = {
    "key": {"kty": "EC", "crv": "P-256", "x": "@key:issuer-a.x", "d": "@key:issuer-a.d"}
}


def _write(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


@pytest.fixture
def suite(tmp_path: Path) -> Path:
    root = tmp_path / "suite"
    copy_sources(EXAMPLES, root)
    return root


def _add_entry(suite: Path, entry: dict[str, Any]) -> None:
    path = suite / CASE / "src" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["artifacts"].append(entry)
    _write(path, manifest)


def test_interpret_accepts_the_private_scalar() -> None:
    assert interpret("@key:issuer-a.d", "/d") == Placeholder("key", "issuer-a", "d", "/d")
    assert is_private_key_placeholder("@key:issuer-a.d")
    assert not is_private_key_placeholder("@key:issuer-a.x")
    assert not is_private_key_placeholder("@key:Issuer.d")
    assert not is_private_key_placeholder("abc")
    assert not is_private_key_placeholder(1)


def test_fixture_copy_gets_the_private_scalar_and_check_passes(suite: Path) -> None:
    """In a shared fixture the placeholder resolves to the key's scalar; the copy is
    git-ignored and the fixture itself is no private key, so ``check`` is clean."""
    _write(suite / "fixtures" / "policies" / "private.json", PRIVATE_POLICY)
    _add_entry(
        suite,
        {"source": "fixtures:policies/private.json", "output": "private.json", "index": False},
    )
    assert generate_suite(suite).errors == ()
    copy = json.loads((suite / CASE / "private.json").read_text(encoding="utf-8"))
    key = derive_key("issuer-a")
    assert copy["key"]["d"] == b64url(key.d.to_bytes(32, "big"))
    assert copy["key"]["x"] == key.x_b64
    assert "/private.json" in (suite / CASE / ".gitignore").read_text(encoding="utf-8")
    assert check_suite(suite).findings == ()


def test_case_source_with_the_private_scalar_is_an_error(suite: Path) -> None:
    """A committed output must never carry the scalar: a case source is rejected."""
    _write(suite / CASE / "src" / "private.json", PRIVATE_POLICY)
    _add_entry(suite, {"source": "private.json", "output": "private.json", "index": False})
    (error,) = generate_suite(suite).errors
    assert error.rule == "placeholder-invalid"
    assert error.pointer == "/key/d"
    assert "only in a shared fixture" in error.message
    assert not (suite / CASE / "private.json").exists()


def test_signed_fixture_with_the_private_scalar_is_an_error(suite: Path) -> None:
    _write(suite / "fixtures" / "policies" / "private.json", PRIVATE_POLICY)
    _add_entry(
        suite,
        {
            "source": "fixtures:policies/private.json",
            "output": "private.jwt",
            "index": False,
            "sign": {"key": "issuer-a", "kid": "https://issuer-a.example#key-1"},
        },
    )
    errors = generate_suite(suite).errors
    assert [error.rule for error in errors] == ["placeholder-invalid"]


def test_check_still_finds_a_literal_private_member(suite: Path) -> None:
    """Only the placeholder is exempt; a literal ``d`` in a fixture stays a finding."""
    literal = {"key": {**PRIVATE_POLICY["key"], "d": "c29tZXRoaW5n"}}
    _write(suite / "fixtures" / "policies" / "private.json", literal)
    assert generate_suite(suite).errors == ()
    rules = [finding.rule for finding in check_suite(suite).findings]
    assert rules == ["committed-private-jwk"]
