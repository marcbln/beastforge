"""Manifest 1.3 additive fields and 1.0-1.2 compatibility."""

from __future__ import annotations

import json

import jsonschema

from beastforge.export.manifest import manifest_json
from beastforge.model.manifest import read_manifest_compatible
from beastforge.render import render
from tests.conftest import ROOT

SCHEMA = ROOT / "specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json"


def _schema() -> dict:
    return json.loads(SCHEMA.read_text(encoding="utf-8"))


def test_composed_manifest_is_1_3(settings, tmp_path) -> None:
    outcome = render("cart", settings=settings, out_dir=str(tmp_path / "cart"), force=True)
    assert outcome.manifest is not None
    payload = manifest_json(outcome.manifest)
    jsonschema.validate(payload, _schema())
    assert payload["schemaVersion"] == "1.3"

    interface = payload["object"]
    assert interface["origin"] == [0.0, 0.25, 0.0]
    assert interface["up"] == "Y"
    assert interface["forward"] == "-Z"
    assert interface["unit"] == "m"
    assert interface["subobjects"]
    assert all("primitive" in item for item in interface["subobjects"])

    instances = payload["instances"]
    assert [item["path"] for item in instances] == [
        "wheel-front-left",
        "wheel-front-right",
        "wheel-rear-left",
        "wheel-rear-right",
        "crate",
    ]
    wheel = instances[0]
    assert wheel["object"] == "wheel"
    assert wheel["version"] == "1.0.0"
    assert len(wheel["fingerprint"]) == 64
    assert wheel["attach"]["mode"] == "socket"
    assert wheel["subobjects"][0]["id"].startswith("wheel-front-left/")
    assert wheel["motion"][0]["address"] == "wheel-front-left/roll"

    channels = payload["motionChannels"]
    assert len(channels) == 4
    assert all(channel["timebase"] == "global" for channel in channels)
    assert all(channel["mode"] == "rotation" for channel in channels)
    assert "range" not in channels[0]  # spin is unbounded


def test_legacy_manifest_omits_1_3_fields(settings, tmp_path) -> None:
    outcome = render(
        "ridge-stalker", settings=settings, out_dir=str(tmp_path / "legacy"), force=True
    )
    assert outcome.manifest is not None
    payload = manifest_json(outcome.manifest)
    assert payload["schemaVersion"] == "1.3"
    assert "object" not in payload
    assert "instances" not in payload
    assert "motionChannels" not in payload


def test_older_minor_payloads_still_read(settings, tmp_path) -> None:
    outcome = render(
        "ridge-stalker", settings=settings, out_dir=str(tmp_path / "legacy"), force=True
    )
    assert outcome.manifest is not None
    payload = manifest_json(outcome.manifest)
    for version in ("1.0", "1.1", "1.2"):
        candidate = json.loads(json.dumps(payload))
        candidate["schemaVersion"] = version
        compatible = read_manifest_compatible(candidate)
        assert compatible["schemaVersion"] == version
