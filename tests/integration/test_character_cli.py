"""`beastforge character` end-to-end: files, JSON shapes, and exit codes."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

import pytest

from tests.conftest import ROOT, TEXFORGE_LIBRARY, run_cli


def _workspace(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    library = tmp_path / "library"
    shutil.copytree(ROOT / "library", library)
    env = {
        **os.environ,
        "BEASTFORGE_LIBRARY": str(library),
        "BEASTFORGE_TEXFORGE_LIBRARY": str(TEXFORGE_LIBRARY),
        "BEASTFORGE_CACHE_DIR": str(tmp_path / "cache"),
        "NO_COLOR": "1",
        "PYTHONHASHSEED": "0",
    }
    return library, env


def _create(library: Path, env: dict[str, str], tmp_path: Path, *extra: str):
    return run_cli(
        [
            "character",
            "create",
            "test-fighter",
            "--base",
            "bare-knuckle-pilgrim",
            *extra,
            "--json",
        ],
        env,
        cwd=tmp_path,
    )


def test_library_flag_is_accepted_before_the_verb(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    result = run_cli(
        ["--library", str(library), "character", "bases", "--json"], env, cwd=tmp_path
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["bases"]

    between = run_cli(
        ["character", "--library", str(library), "list", "--json"], env, cwd=tmp_path
    )
    assert between.returncode == 0, between.stderr


def test_schema_and_bases_are_machine_readable(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    schema = run_cli(["character", "schema", "--json"], env, cwd=tmp_path)
    assert schema.returncode == 0, schema.stderr
    payload = json.loads(schema.stdout)
    assert len(payload["sliders"]) >= 20
    assert {base["name"] for base in payload["bases"]} >= {
        "bare-knuckle-pilgrim",
        "mountain-grappler",
    }

    bases = run_cli(["character", "bases", "--json"], env, cwd=tmp_path)
    assert bases.returncode == 0
    assert json.loads(bases.stdout)["bases"]


def test_full_lifecycle(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    created = _create(
        library,
        env,
        tmp_path,
        "--set",
        "height=1.05",
        "--set",
        "build=1.1",
        "--palette",
        "skin=#123456",
        "--option",
        "hair_style=long",
    )
    assert created.returncode == 0, created.stderr
    payload = json.loads(created.stdout)["character"]
    assert payload["overridden"]["height"] == pytest.approx(1.05)
    assert payload["name"] == "test-fighter"

    source = tmp_path / "characters" / "test-fighter.character.yaml"
    recipe = library / "characters" / "test-fighter.yaml"
    assert source.is_file() and recipe.is_file()
    assert "height" in source.read_text()

    validated = run_cli(["validate", "test-fighter", "--json"], env, tmp_path)
    assert validated.returncode == 0, validated.stdout

    listing = run_cli(["character", "list", "--json"], env, tmp_path)
    assert [entry["name"] for entry in json.loads(listing.stdout)["characters"]] == ["test-fighter"]

    fetched = run_cli(
        ["character", "get", "test-fighter", "--json"], env, tmp_path
    )
    detail = json.loads(fetched.stdout)
    assert detail["character"]["sliders"]["height"] == pytest.approx(1.05)
    assert detail["effective"]["palette"]["skin"] == "#123456"

    updated = run_cli(
        [
            "character",
            "update",
            "test-fighter",
            "--set",
            "belly=1.2",
            "--json",
        ],
        env,
        tmp_path,
    )
    assert updated.returncode == 0, updated.stderr
    assert json.loads(updated.stdout)["character"]["overridden"]["belly"] == pytest.approx(1.2)

    compiled = run_cli(
        ["character", "compile", "test-fighter", "--json"], env, tmp_path
    )
    assert compiled.returncode == 0
    assert json.loads(compiled.stdout)["recipe_sha256"]

    deleted = run_cli(
        [
            "character",
            "delete",
            "test-fighter",
            "--force",
            "--json",
        ],
        env,
        tmp_path,
    )
    assert deleted.returncode == 0
    assert not source.exists() and not recipe.exists()

    missing = run_cli(
        ["character", "get", "test-fighter", "--json"], env, tmp_path
    )
    assert missing.returncode == 4
    assert json.loads(missing.stdout)["error"]["code"] == "character-not-found"


def test_create_is_guarded(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    assert _create(library, env, tmp_path).returncode == 0
    duplicate = _create(library, env, tmp_path)
    assert duplicate.returncode == 1
    assert json.loads(duplicate.stdout)["error"]["code"] == "output-exists"

    forced = _create(library, env, tmp_path, "--force")
    assert forced.returncode == 0


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    result = _create(library, env, tmp_path, "--dry-run", "--set", "height=1.1")
    assert result.returncode == 0
    assert json.loads(result.stdout)["dry_run"] is True
    assert not (tmp_path / "characters" / "test-fighter.character.yaml").exists()
    assert not (library / "characters" / "test-fighter.yaml").exists()


def test_unknown_slider_is_exit_3(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    result = _create(library, env, tmp_path, "--set", "widht=1.1")
    assert result.returncode == 3
    payload = json.loads(result.stdout)
    assert payload["error"]["code"] == "character-unknown-slider"


def test_invalid_name_is_exit_2(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    result = run_cli(
        [
            "character",
            "create",
            "Bad Name",
            "--base",
            "bare-knuckle-pilgrim",
            "--json",
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 2
    assert json.loads(result.stdout)["error"]["code"] == "usage-error"


def test_delete_without_force_refuses_in_a_pipe(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    assert _create(library, env, tmp_path).returncode == 0
    result = run_cli(
        ["character", "delete", "test-fighter", "--json"], env, tmp_path
    )
    assert result.returncode == 2
    assert "force" in json.loads(result.stdout)["error"]["remedy"]


@pytest.mark.slow
def test_preview_renders_a_package(tmp_path: Path) -> None:
    library, env = _workspace(tmp_path)
    assert _create(library, env, tmp_path, "--set", "height=1.04").returncode == 0
    result = run_cli(
        ["character", "preview", "test-fighter", "--json"], env, tmp_path
    )
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    glb = Path(payload["glb"])
    manifest = Path(payload["manifest"])
    assert glb.is_file() and manifest.is_file()
    assert glb.read_bytes()[:4] == b"glTF"
    assert payload["stats"]["triangles"] > 0
