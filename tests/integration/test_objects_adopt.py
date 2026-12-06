"""``objects adopt`` drafts a reviewable block and never touches geometry."""

from __future__ import annotations

from pathlib import Path

import yaml

from tests.conftest import run_cli
from tests.fixtures.objects import base_document


def _library(tmp_path: Path) -> Path:
    library = tmp_path / "library"
    document = base_document("legacy", boxes=[
        {"name": "body", "bone": "root", "center": [0.0, 0.5, 0.0], "size": [1.0, 1.0, 1.0]}
    ])
    document.pop("object")
    path = library / "props" / "legacy.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return library


def test_dry_run_prints_without_writing(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    source = library / "props/legacy.yaml"
    before = source.read_text()
    result = run_cli(
        ["objects", "adopt", "legacy", "--dry-run", "--library", str(library)], env
    )
    assert result.returncode == 0, result.stderr
    assert "object:" in result.stdout
    assert "drafted by beastforge objects adopt" in result.stdout
    assert source.read_text() == before


def test_adopt_inserts_after_meta_and_before_skeleton(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    source = library / "props/legacy.yaml"
    result = run_cli(["objects", "adopt", "legacy", "--library", str(library)], env)
    assert result.returncode == 0, result.stderr
    text = source.read_text()
    assert "# drafted by beastforge objects adopt; review before committing" in text
    assert text.index("object:") < text.index("skeleton:")
    document = yaml.safe_load(text)
    assert document["object"]["subobjects"] == ["body"]
    assert document["boxes"][0]["name"] == "body"


def test_already_declared_is_refused_without_force(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    source = library / "props/legacy.yaml"
    first = run_cli(["objects", "adopt", "legacy", "--library", str(library)], env)
    assert first.returncode == 0
    before = source.read_text()
    second = run_cli(["objects", "adopt", "legacy", "--library", str(library)], env)
    assert second.returncode == 3
    assert source.read_text() == before

    forced = run_cli(["objects", "adopt", "legacy", "--force", "--library", str(library)], env)
    assert forced.returncode == 0
    assert source.read_text().count("object:") == 1


def test_unknown_object_exits_4(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    result = run_cli(["objects", "adopt", "nope", "--library", str(library)], env)
    assert result.returncode == 4
