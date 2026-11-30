"""Every shipped preset validates against the published preset schema."""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "specs/003-closed-part-library/contracts/preset.schema.json"


def test_shipped_presets_across_three_families() -> None:
    paths = sorted((ROOT / "library/parts").glob("*/*.yaml"))
    assert paths
    documents = [yaml.safe_load(path.read_text(encoding="utf-8")) for path in paths]
    keys = [(document["name"], document["version"]) for document in documents]
    assert len(set(keys)) == len(keys), "duplicate preset (name, version)"
    assert {document["family"] for document in documents} == {
        "organic",
        "mechanical",
        "vehicle",
    }
    names = {document["name"] for document in documents}
    assert "vehicle-rotor" in names
    assert "organic-leg" in names
    assert "humanoid-torso" in names
    assert "humanoid-arm" in names


def test_every_shipped_preset_matches_the_schema() -> None:
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    paths = sorted((ROOT / "library/parts").glob("*/*.yaml"))
    assert paths
    for path in paths:
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        jsonschema.validate(document, schema)


def test_name_and_version_agree_with_path() -> None:
    for path in sorted((ROOT / "library/parts").glob("*/*.yaml")):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert document["name"] == path.parent.name
        assert document["version"] == path.stem
