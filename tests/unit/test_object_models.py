"""Object interface, instance and motion model defaults and strictness."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from beastforge.model.object import (
    Attachment,
    Instance,
    InstanceTransform,
    Motion,
    ObjectBounds,
    ObjectInterface,
    ObjectRef,
)


def test_interface_defaults() -> None:
    interface = ObjectInterface(origin=[0.0, 1.0, 0.0], subobjects=["a"])
    assert interface.up == "Y"
    assert interface.forward == "-Z"
    assert interface.unit == "m"
    assert interface.bounds == "auto"


def test_instance_defaults() -> None:
    instance = Instance(name="wheel", object="wheel@1.0.0")
    assert instance.attach.mode == "world"
    assert instance.transform.translation == [0.0, 0.0, 0.0]
    assert instance.transform.rotation == [0.0, 0.0, 0.0]
    assert instance.transform.scale == [1.0, 1.0, 1.0]
    assert instance.overrides == {}
    assert instance.motion == []


def test_motion_phase_default() -> None:
    motion = Motion(name="roll", mode="spin", axis=[1.0, 0.0, 0.0], default_rate=180.0)
    assert motion.phase == 0.0
    assert motion.amplitude is None


@pytest.mark.parametrize(
    "model, kwargs",
    [
        (ObjectInterface, {"origin": [0, 0, 0], "subobjects": [], "mystery": 1}),
        (Attachment, {"mode": "world", "mystery": 1}),
        (InstanceTransform, {"mystery": 1}),
        (Motion, {"name": "x", "mode": "spin", "axis": [1, 0, 0], "default_rate": 1, "mystery": 1}),
        (Instance, {"name": "x", "object": "y@1.0.0", "mystery": 1}),
        (ObjectBounds, {"min": [0, 0, 0], "max": [1, 1, 1], "mystery": 1}),
    ],
)
def test_extra_keys_are_rejected(model, kwargs) -> None:
    with pytest.raises(ValidationError):
        model(**kwargs)


@pytest.mark.parametrize(
    "raw, name, version",
    [
        ("wheel@1.0.0", "wheel", "1.0.0"),
        ("wooden-crate@12.3.4", "wooden-crate", "12.3.4"),
        ("a.b_c-d@0.0.1", "a.b_c-d", "0.0.1"),
    ],
)
def test_reference_parses_exactly(raw: str, name: str, version: str) -> None:
    ref = ObjectRef.parse(raw)
    assert (ref.name, ref.version, ref.raw) == (name, version, raw)


@pytest.mark.parametrize(
    "raw",
    [
        "wheel",
        "wheel@latest",
        "wheel@1.0",
        "wheel@1.0.0.0",
        "Wheel@1.0.0",
        "wheel@1.0.0@2.0.0",
        "@1.0.0",
    ],
)
def test_reference_rejects_ranges_and_latest(raw: str) -> None:
    with pytest.raises(ValueError):
        ObjectRef.parse(raw)


def test_explicit_bounds_are_accepted() -> None:
    interface = ObjectInterface(
        origin=[0.0, 0.5, 0.0],
        bounds=ObjectBounds(min=[-1.0, 0.0, -1.0], max=[1.0, 1.0, 1.0]),
        subobjects=[],
    )
    assert interface.bounds != "auto"
    assert interface.bounds.min == [-1.0, 0.0, -1.0]
