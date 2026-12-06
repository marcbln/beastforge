"""Motion channels are a global-time control surface with no GLB track."""

from __future__ import annotations

import json
import struct

from beastforge.render import render


def _glb(path) -> dict:
    data = path.read_bytes()
    length, _kind = struct.unpack("<II", data[12:20])
    return json.loads(data[20 : 20 + length])


def test_cart_channels_are_published(settings, tmp_path) -> None:
    out = tmp_path / "cart"
    outcome = render("cart", settings=settings, out_dir=str(out), force=True)
    assert outcome.manifest is not None
    payload = json.loads(outcome.manifest_text)
    channels = payload["motionChannels"]
    assert channels
    addresses = [channel["address"] for channel in channels]
    assert len(addresses) == len(set(addresses))
    for channel in channels:
        assert channel["timebase"] == "global"
        assert channel["mode"] == "rotation"
        assert channel["units"] == "deg"
        assert channel["default"] == 0.0
        assert channel["kind"] == "spin"
        assert channel["unbounded"] is True
        assert "range" not in channel
        assert channel["node"].endswith("/root")

    document = _glb(out / "cart.glb")
    targets = {
        channel["target"]["node"]
        for animation in document.get("animations", [])
        for channel in animation["channels"]
    }
    nodes = {index: node.get("name") for index, node in enumerate(document["nodes"])}
    for channel in channels:
        assert channel["node"] not in {nodes.get(target) for target in targets}


def test_bounded_modes_publish_ranges(settings, tmp_path) -> None:
    turret = render("gun-turret", settings=settings, out_dir=str(tmp_path / "turret"), force=True)
    assert turret.manifest is not None
    payload = json.loads(turret.manifest_text)
    channels = {channel["address"]: channel for channel in payload["motionChannels"]}
    yaw = channels["dome/yaw"]
    assert yaw["unbounded"] is False
    assert yaw["range"] == {"min": -180.0, "max": 180.0}
    pitch = channels["dome/barrel/pitch"]
    assert pitch["unbounded"] is False
    assert pitch["range"] == {"min": -12.0, "max": 12.0}
