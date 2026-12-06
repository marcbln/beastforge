"""Composed objects validate, render, and publish separate node subtrees."""

from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

from beastforge.render import render
from beastforge.validation.gate import ValidationFailed


def _glb_json(path: Path) -> dict:
    data = path.read_bytes()
    length, _kind = struct.unpack("<II", data[12:20])
    return json.loads(data[20 : 20 + length])


def test_cart_renders_five_instances(settings, tmp_path) -> None:
    out = tmp_path / "cart"
    outcome = render("cart", settings=settings, out_dir=str(out), force=True)
    assert outcome.manifest is not None
    payload = json.loads(outcome.manifest_text)
    assert payload["schemaVersion"] == "1.3"
    assert [item["path"] for item in payload["instances"]] == [
        "wheel-front-left",
        "wheel-front-right",
        "wheel-rear-left",
        "wheel-rear-right",
        "crate",
    ]

    document = _glb_json(out / "cart.glb")
    names = [node.get("name", "") for node in document["nodes"]]
    assert len(document["skins"]) == 6  # parent + five instances
    assert len(document["meshes"]) == 6
    assert sorted(name for name in names if name.startswith("wheel-front-left")) == [
        "wheel-front-left/root",
        "wheel-front-left/socket-axle-front-left",
        "wheel-front-left/wheel-mesh",
    ]
    # No child clip leaks into the parent.
    assert document.get("animations", []) == []


def test_missing_version_writes_nothing(settings, tmp_path) -> None:
    source = (Path("library/objects/cart/1.0.0.yaml")).read_text(encoding="utf-8")
    broken = tmp_path / "cart-broken.yaml"
    broken.write_text(source.replace("wheel@1.0.0", "wheel@9.9.9", 1), encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(ValidationFailed) as exc:
        render(str(broken), settings=settings, out_dir=str(out), force=True)
    assert exc.value.code == "instance-version-missing"
    assert not (out / "cart.glb").exists()
    assert not (out / "cart.manifest.json").exists()


def test_motion_examples_publish_channels(settings, tmp_path) -> None:
    turret = render("gun-turret", settings=settings, out_dir=str(tmp_path / "turret"), force=True)
    assert turret.manifest is not None
    turret_payload = json.loads(turret.manifest_text)
    addresses = [channel["address"] for channel in turret_payload["motionChannels"]]
    assert addresses == ["dome/yaw", "dome/barrel/pitch"]
    kinds = {channel["address"]: channel["kind"] for channel in turret_payload["motionChannels"]}
    assert kinds["dome/yaw"] == "yaw"
    assert kinds["dome/barrel/pitch"] == "oscillate"

    drone = render("mech-drone", settings=settings, out_dir=str(tmp_path / "drone"), force=True)
    assert drone.manifest is not None
    drone_payload = json.loads(drone.manifest_text)
    phases = [channel["phase"] for channel in drone_payload["motionChannels"]]
    assert phases == [0.0, 90.0, 180.0, 270.0]
    assert len({channel["defaultRate"] for channel in drone_payload["motionChannels"]}) == 1


def test_two_placements_differ_only_by_phase(settings, tmp_path) -> None:
    outcome = render("mech-drone", settings=settings, out_dir=str(tmp_path / "drone"), force=True)
    assert outcome.manifest is not None
    payload = json.loads(outcome.manifest_text)
    channels = payload["motionChannels"]
    assert {channel["kind"] for channel in channels} == {"spin"}
    assert {tuple(channel["axis"]) for channel in channels} == {(0.0, 1.0, 0.0)}
    assert len({channel["defaultRate"] for channel in channels}) == 1
    assert len({channel["phase"] for channel in channels}) == 4
