"""The committed catalog conforms to the 006 catalog schema."""

from __future__ import annotations

import json
import re

import jsonschema

from beastforge.objects.catalog import load_catalog
from tests.conftest import ROOT

SCHEMA = ROOT / "specs/006-composable-object-library/contracts/catalog.schema.json"
CATALOG = ROOT / "library/catalog.json"
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def _key(version: str) -> tuple[int, int, int]:
    return tuple(int(part) for part in version.split("."))  # type: ignore[return-value]


def test_catalog_matches_schema() -> None:
    payload = load_catalog(CATALOG)
    jsonschema.validate(payload, json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert payload["schemaVersion"] == "1.0"
    assert payload["generatedBy"] == "beastforge"


def test_objects_and_warnings_are_sorted() -> None:
    payload = load_catalog(CATALOG)
    keys = [(entry["name"], _key(entry["version"])) for entry in payload["objects"]]
    assert keys == sorted(keys)
    warnings = [(item["path"], item["message"]) for item in payload["warnings"]]
    assert warnings == sorted(warnings)


def test_canonical_json_has_no_negative_zero() -> None:
    text = CATALOG.read_text(encoding="utf-8")
    assert text.endswith("\n")
    import re

    assert re.search(r"-0\.0(?![\d.])", text) is None


def test_supersession_is_derived_from_the_version_set() -> None:
    payload = load_catalog(CATALOG)
    grouped: dict[str, list[dict]] = {}
    for entry in payload["objects"]:
        grouped.setdefault(entry["name"], []).append(entry)
    for versions in grouped.values():
        versions.sort(key=lambda item: _key(item["version"]))
        for index, entry in enumerate(versions):
            if index == len(versions) - 1:
                assert entry["status"] == "active"
                assert entry["supersededBy"] is None
            else:
                assert entry["status"] == "superseded"
                assert entry["supersededBy"] == versions[index + 1]["version"]


def test_every_catalogued_entry_declares_its_interface() -> None:
    payload = load_catalog(CATALOG)
    for entry in payload["objects"]:
        assert entry["origin"]
        assert entry["up"] == "Y"
        assert entry["forward"] == "-Z"
        assert entry["unit"] == "m"
        assert SEMVER.match(entry["version"])
