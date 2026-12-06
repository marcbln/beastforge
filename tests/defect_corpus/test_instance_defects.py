"""Composition defect corpus: one stable code per failure, no partial output."""

from __future__ import annotations

from pathlib import Path

import pytest

from beastforge.model.recipe import Recipe
from beastforge.objects.registry import ObjectRegistry
from beastforge.objects.resolve import resolve_instances
from beastforge.parts.registry import PresetRegistry
from beastforge.render import render
from beastforge.rig.skeleton import build_skeleton
from beastforge.validation.gate import ValidationFailed
from tests.fixtures.objects import (
    base_document,
    parent_document,
    wheel_document,
    write_object_library,
)


def _objects(*documents: dict) -> dict[tuple[str, str], dict]:
    return {(doc["meta"]["name"], doc["meta"]["version"]): doc for doc in documents}


def _codes(tmp_path: Path, parent: dict, objects: dict) -> list[str]:
    library = write_object_library(tmp_path, objects)
    registry = ObjectRegistry.from_library_root(library)
    presets = PresetRegistry.from_library_root(library)
    recipe = Recipe.model_validate(parent)
    resolution = resolve_instances(
        recipe,
        object_registry=registry,
        preset_registry=presets,
        parent_skeleton=build_skeleton(recipe.skeleton),
        recipe_label="parent.yaml",
        tool_version="0.6.0",
    )
    return [finding.code for finding in resolution.findings]


def _parent(**instance) -> dict:
    return parent_document([{"name": "child", "object": "wheel@1.0.0", **instance}])


@pytest.mark.parametrize(
    "parent, expected",
    [
        (_parent(object="wheel"), "instance-reference-invalid"),
        (_parent(object="hoverboard@1.0.0"), "instance-object-missing"),
        (_parent(object="wheel@9.9.9"), "instance-version-missing"),
        (_parent(attach={"mode": "world", "socket": "mount"}), "instance-attach-invalid"),
        (_parent(attach={"mode": "socket", "socket": "nope"}), "instance-attach-missing"),
        (_parent(overrides={"nope": 1}), "instance-override-unknown"),
        (_parent(overrides={"spokes": "eight"}), "instance-override-type"),
        (_parent(overrides={"spokes": 999}), "instance-override-range"),
        (
            parent_document(
                [
                    {"name": "child", "object": "wheel@1.0.0"},
                    {"name": "child", "object": "wheel@1.0.0"},
                ]
            ),
            "instance-duplicate-name",
        ),
    ],
)
def test_instance_defects(tmp_path: Path, parent: dict, expected: str) -> None:
    wheel = wheel_document()
    wheel["params"] = [
        {"name": "spokes", "type": "int", "default": 4, "min": 2, "max": 12,
         "unit": "count", "description": "Spokes."}
    ]
    assert expected in _codes(tmp_path, parent, _objects(wheel))


def test_cycle_and_depth(tmp_path: Path) -> None:
    loop = base_document("loop", instances=[{"name": "self", "object": "loop@1.0.0"}])
    assert "instance-cycle" in _codes(tmp_path, loop, _objects(loop))

    chain = {
        "a": base_document("a", instances=[{"name": "b", "object": "b@1.0.0"}]),
        "b": base_document("b", instances=[{"name": "c", "object": "c@1.0.0"}]),
        "c": base_document("c", instances=[{"name": "d", "object": "d@1.0.0"}]),
        "d": base_document("d", instances=[{"name": "e", "object": "e@1.0.0"}]),
        "e": base_document("e", instances=[{"name": "f", "object": "f@1.0.0"}]),
        "f": base_document("f"),
    }
    assert "instance-depth-exceeded" in _codes(tmp_path, chain["a"], _objects(*chain.values()))


def test_undeclared_target(tmp_path: Path) -> None:
    wheel = wheel_document()
    wheel.pop("object")
    assert "instance-object-undeclared" in _codes(tmp_path, _parent(), _objects(wheel))


def test_render_writes_nothing_on_a_missing_version(settings, tmp_path) -> None:
    source = Path("library/objects/cart/1.0.0.yaml").read_text(encoding="utf-8")
    broken = tmp_path / "cart-broken.yaml"
    broken.write_text(source.replace("wheel@1.0.0", "wheel@9.9.9", 1), encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(ValidationFailed) as exc:
        render(str(broken), settings=settings, out_dir=str(out), force=True)
    assert exc.value.code == "instance-version-missing"
    assert not (out / "cart.glb").exists()
