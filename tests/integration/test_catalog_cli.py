"""``beastforge catalog`` build/verify behavior and exit codes."""

from __future__ import annotations

import json

from tests.conftest import run_cli


def test_catalog_build_check_is_clean(env) -> None:
    result = run_cli(["catalog", "build", "--check", "--json"], env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["findings"] == []
    assert payload["objects"] >= 1


def test_catalog_verify_is_clean(env) -> None:
    result = run_cli(["catalog", "verify", "--json"], env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["checked"] >= 1


def test_catalog_verify_unknown_object_exits_4(env) -> None:
    result = run_cli(["catalog", "verify", "nope@1.0.0"], env)
    assert result.returncode == 4


def test_catalog_build_check_writes_nothing(env, repo_root) -> None:
    catalog = repo_root / "library/catalog.json"
    before = catalog.read_bytes()
    result = run_cli(["catalog", "build", "--check"], env)
    assert result.returncode == 0
    assert catalog.read_bytes() == before
