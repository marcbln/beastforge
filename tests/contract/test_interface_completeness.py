"""Every catalogued object answers the same interface questions (SC-002)."""

from __future__ import annotations

from beastforge.objects.catalog import load_catalog
from beastforge.objects.registry import ObjectRegistry
from tests.conftest import ROOT


def test_every_catalogued_entry_declares_the_full_interface() -> None:
    payload = load_catalog(ROOT / "library/catalog.json")
    registry = ObjectRegistry.from_library_root(ROOT / "library")
    assert payload["objects"]
    for entry in payload["objects"]:
        document = registry.get(entry["name"], entry["version"])
        assert document is not None
        assert document.declared is True

        bounds = entry["bounds"]
        origin = entry["origin"]
        for axis in range(3):
            assert bounds["min"][axis] - 1e-4 <= origin[axis] <= bounds["max"][axis] + 1e-4
        assert entry["up"] == "Y"
        assert entry["forward"] == "-Z"
        assert entry["unit"] == "m"
        assert "subobjects" in entry
        assert "sockets" in entry
