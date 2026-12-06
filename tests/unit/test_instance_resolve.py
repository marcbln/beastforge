"""Spatial instance resolution: pins, attach, overrides, cycles and depth."""

from __future__ import annotations

from pathlib import Path

from beastforge.model.recipe import Recipe
from beastforge.objects.registry import ObjectRegistry
from beastforge.objects.resolve import resolve_instances
from beastforge.parts.registry import PresetRegistry
from beastforge.rig.skeleton import build_skeleton
from tests.fixtures.objects import (
    base_document,
    parent_document,
    wheel_document,
    write_object_library,
)


def _wheel() -> dict:
    document = wheel_document()
    document["params"] = [
        {
            "name": "tyre-radius",
            "type": "float",
            "default": 0.3,
            "min": 0.15,
            "max": 0.6,
            "unit": "m",
            "description": "Wheel radius.",
        },
        {
            "name": "spokes",
            "type": "int",
            "default": 4,
            "min": 2,
            "max": 12,
            "unit": "count",
            "description": "Spoke count.",
        },
    ]
    return document


def _resolve(
    tmp_path: Path,
    parent: dict,
    objects: dict[tuple[str, str], dict],
    *,
    parent_name="parent",
):
    library = write_object_library(tmp_path, objects)
    registry = ObjectRegistry.from_library_root(library)
    presets = PresetRegistry.from_library_root(library)
    recipe = Recipe.model_validate(parent)
    skeleton = build_skeleton(recipe.skeleton)
    return resolve_instances(
        recipe,
        object_registry=registry,
        preset_registry=presets,
        parent_skeleton=skeleton,
        recipe_label="parent.yaml",
        tool_version="0.6.0",
    )


def _objects(*documents: dict) -> dict[tuple[str, str], dict]:
    return {(doc["meta"]["name"], doc["meta"]["version"]): doc for doc in documents}


def _codes(findings) -> list[str]:
    return [finding.code for finding in findings]


def test_exact_pin_resolves_and_builds(tmp_path: Path) -> None:
    parent = parent_document([{"name": "wheel", "object": "wheel@1.0.0"}])
    resolution = _resolve(tmp_path, parent, _objects(_wheel()))
    assert resolution.findings == []
    assert len(resolution.instances) == 1
    node = resolution.instances[0]
    assert node.path == "wheel"
    assert node.object.name == "wheel"
    assert node.built is not None
    assert node.subobjects[0].id == "wheel/tyre"


def test_attach_modes_and_transform(tmp_path: Path) -> None:
    parent = parent_document(
        [
            {"name": "world", "object": "wheel@1.0.0", "attach": {"mode": "world"}},
            {
                "name": "socket",
                "object": "wheel@1.0.0",
                "attach": {"mode": "socket", "socket": "mount"},
            },
            {"name": "bone", "object": "wheel@1.0.0", "attach": {"mode": "bone", "bone": "root"}},
        ]
    )
    resolution = _resolve(tmp_path, parent, _objects(_wheel()))
    assert resolution.findings == []
    assert len(resolution.instances) == 3
    # The socket sits at [0, 0.5, 0], so its world bounds are shifted up.
    world = resolution.instances[0]
    socket = resolution.instances[1]
    assert socket.bounds_min[1] > world.bounds_min[1]


def test_declared_overrides_and_errors(tmp_path: Path) -> None:
    parent = parent_document(
        [
            {
                "name": "wheel",
                "object": "wheel@1.0.0",
                "overrides": {"tyre-radius": 0.34, "spokes": 8},
            }
        ]
    )
    resolution = _resolve(tmp_path, parent, _objects(_wheel()))
    assert resolution.findings == []

    bad = parent_document(
        [
            {
                "name": "wheel",
                "object": "wheel@1.0.0",
                "overrides": {"tyre-radiuss": 0.34},
            }
        ]
    )
    resolution = _resolve(tmp_path, bad, _objects(_wheel()))
    assert "instance-override-unknown" in _codes(resolution.findings)
    assert resolution.findings[0].suggestion == "tyre-radius"

    wrong_type = parent_document(
        [{"name": "wheel", "object": "wheel@1.0.0", "overrides": {"spokes": "eight"}}]
    )
    assert "instance-override-type" in _codes(
        _resolve(tmp_path, wrong_type, _objects(_wheel())).findings
    )

    out_of_range = parent_document(
        [{"name": "wheel", "object": "wheel@1.0.0", "overrides": {"spokes": 999}}]
    )
    assert "instance-override-range" in _codes(
        _resolve(tmp_path, out_of_range, _objects(_wheel())).findings
    )


def test_duplicate_names_and_bad_references(tmp_path: Path) -> None:
    duplicate = parent_document(
        [
            {"name": "wheel", "object": "wheel@1.0.0"},
            {"name": "wheel", "object": "wheel@1.0.0"},
        ]
    )
    assert "instance-duplicate-name" in _codes(
        _resolve(tmp_path, duplicate, _objects(_wheel())).findings
    )

    bad_reference = parent_document([{"name": "wheel", "object": "wheel"}])
    assert "instance-reference-invalid" in _codes(
        _resolve(tmp_path, bad_reference, _objects(_wheel())).findings
    )

    missing = parent_document([{"name": "wheel", "object": "hoverboard@1.0.0"}])
    assert "instance-object-missing" in _codes(
        _resolve(tmp_path, missing, _objects(_wheel())).findings
    )

    missing_version = parent_document([{"name": "wheel", "object": "wheel@9.9.9"}])
    findings = _resolve(tmp_path, missing_version, _objects(_wheel())).findings
    assert "instance-version-missing" in _codes(findings)
    assert findings[0].expected == ["1.0.0"]


def test_undeclared_target_and_interface_mismatch(tmp_path: Path) -> None:
    undeclared = _wheel()
    undeclared.pop("object")
    parent = parent_document([{"name": "wheel", "object": "wheel@1.0.0"}])
    assert "instance-object-undeclared" in _codes(
        _resolve(tmp_path, parent, _objects(undeclared)).findings
    )

    mismatched = _wheel()
    mismatched["object"]["up"] = "Z"
    assert "instance-interface-mismatch" in _codes(
        _resolve(tmp_path, parent, _objects(mismatched)).findings
    )


def test_duplicate_motion_names(tmp_path: Path) -> None:
    parent = parent_document(
        [
            {
                "name": "wheel",
                "object": "wheel@1.0.0",
                "motion": [
                    {"name": "roll", "mode": "spin", "axis": [1, 0, 0], "default_rate": 180.0},
                    {"name": "roll", "mode": "spin", "axis": [1, 0, 0], "default_rate": 180.0},
                ],
            }
        ]
    )
    assert "instance-motion-duplicate" in _codes(
        _resolve(tmp_path, parent, _objects(_wheel())).findings
    )


def test_cycle_is_detected(tmp_path: Path) -> None:
    loop = base_document("loop", instances=[{"name": "self", "object": "loop@1.0.0"}])
    resolution = _resolve(tmp_path, loop, _objects(loop), parent_name="loop")
    assert "instance-cycle" in _codes(resolution.findings)


def test_depth_cap_is_enforced(tmp_path: Path) -> None:
    documents = {
        "a": base_document("a", instances=[{"name": "b", "object": "b@1.0.0"}]),
        "b": base_document("b", instances=[{"name": "c", "object": "c@1.0.0"}]),
        "c": base_document("c", instances=[{"name": "d", "object": "d@1.0.0"}]),
        "d": base_document("d", instances=[{"name": "e", "object": "e@1.0.0"}]),
        "e": base_document("e", instances=[{"name": "f", "object": "f@1.0.0"}]),
        "f": base_document("f"),
    }
    resolution = _resolve(tmp_path, documents["a"], _objects(*documents.values()), parent_name="a")
    assert "instance-depth-exceeded" in _codes(resolution.findings)


def test_attach_errors(tmp_path: Path) -> None:
    invalid = parent_document(
        [{"name": "wheel", "object": "wheel@1.0.0", "attach": {"mode": "world", "socket": "mount"}}]
    )
    assert "instance-attach-invalid" in _codes(
        _resolve(tmp_path, invalid, _objects(_wheel())).findings
    )
    missing = parent_document(
        [{"name": "wheel", "object": "wheel@1.0.0", "attach": {"mode": "socket", "socket": "nope"}}]
    )
    assert "instance-attach-missing" in _codes(
        _resolve(tmp_path, missing, _objects(_wheel())).findings
    )
