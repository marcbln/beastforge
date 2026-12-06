"""Catalog drift defects and unsupported schema majors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from beastforge.config import Settings
from beastforge.objects.catalog import (
    CatalogVersionError,
    build_catalog,
    catalog_json,
    load_catalog,
    verify_catalog,
)
from tests.conftest import ROOT, TEXFORGE_LIBRARY
from tests.fixtures.objects import base_document, write_object_library


def _settings(library: Path) -> Settings:
    return Settings(library=str(library), texforge_library=str(TEXFORGE_LIBRARY))


def _library(tmp_path: Path) -> Path:
    (tmp_path / "LICENSE").write_text((ROOT / "LICENSE").read_text(), encoding="utf-8")
    library = write_object_library(
        tmp_path, {("wooden-crate", "1.0.0"): base_document("wooden-crate")}
    )
    catalog = build_catalog(_settings(library))
    (library / "catalog.json").write_text(catalog_json(catalog), encoding="utf-8")
    return library


def test_clean_catalog_verifies(tmp_path: Path) -> None:
    library = _library(tmp_path)
    findings, checked = verify_catalog(_settings(library))
    assert findings == []
    assert checked == 1


def test_edited_geometry_is_a_fingerprint_mismatch(tmp_path: Path) -> None:
    library = _library(tmp_path)
    source = library / "objects/wooden-crate/1.0.0.yaml"
    import yaml

    document = yaml.safe_load(source.read_text())
    document["boxes"][0]["size"] = [1.2, 1.0, 1.0]
    source.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    findings, _checked = verify_catalog(_settings(library))
    codes = [finding.code for finding in findings]
    assert codes and set(codes) == {"catalog-fingerprint-mismatch"}


def test_missing_and_extra_entries(tmp_path: Path) -> None:
    library = _library(tmp_path)
    (library / "objects/wooden-crate/1.0.0.yaml").unlink()
    findings, _checked = verify_catalog(_settings(library))
    assert "catalog-entry-extra" in [finding.code for finding in findings]


def test_unsupported_catalog_major(tmp_path: Path) -> None:
    library = _library(tmp_path)
    path = library / "catalog.json"
    payload = load_catalog(path)
    payload["schemaVersion"] = "2.0"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(CatalogVersionError):
        load_catalog(path)
