"""``beastforge objects`` discovery, show and package behavior."""

from __future__ import annotations

import json
from pathlib import Path

from tests.conftest import run_cli


def test_objects_list_filters(env) -> None:
    result = run_cli(["objects", "list", "--category", "prop", "--json"], env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["objects"]
    assert all(item["category"] == "prop" for item in payload["objects"])

    tagged = run_cli(["objects", "list", "--tag", "crate", "--json"], env)
    assert tagged.returncode == 0
    names = {item["name"] for item in json.loads(tagged.stdout)["objects"]}
    assert "wooden-crate" in names


def test_objects_show_and_missing(env) -> None:
    result = run_cli(["objects", "show", "cart", "--json"], env)
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)["object"]
    assert payload["name"] == "cart"
    assert payload["origin"] == [0.0, 0.25, 0.0]
    assert len(payload["instances"]) == 5
    assert payload["versions"] == ["1.0.0"]

    missing = run_cli(["objects", "show", "nope"], env)
    assert missing.returncode == 4

    missing_version = run_cli(["objects", "show", "cart@9.9.9"], env)
    assert missing_version.returncode == 4


def test_objects_package_dry_run_and_refusal(env, tmp_path: Path) -> None:
    output = tmp_path / "packages"
    dry = run_cli(
        ["objects", "package", "wooden-crate@1.1.0", "-o", str(output), "--dry-run", "--json"],
        env,
    )
    assert dry.returncode == 0, dry.stderr
    payload = json.loads(dry.stdout)["package"]
    assert payload["dry_run"] is True
    assert not output.exists()

    first = run_cli(
        ["objects", "package", "wooden-crate@1.1.0", "-o", str(output), "--json"], env
    )
    assert first.returncode == 0, first.stderr
    assert (output / "wooden-crate/1.1.0/wooden-crate-1.1.0.zip").is_file()

    second = run_cli(["objects", "package", "wooden-crate@1.1.0", "-o", str(output)], env)
    assert second.returncode == 3


def test_objects_package_unknown_exits_4(env, tmp_path: Path) -> None:
    result = run_cli(
        ["objects", "package", "nope@1.0.0", "-o", str(tmp_path / "packages")], env
    )
    assert result.returncode == 4
