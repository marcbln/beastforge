"""Spatial children never contribute clips or events to the parent manifest."""

from __future__ import annotations

from pathlib import Path

from beastforge.export.manifest import build_manifest, manifest_json
from beastforge.model.recipe import Recipe
from beastforge.objects.registry import ObjectRegistry
from beastforge.objects.resolve import resolve_instances
from beastforge.parts.registry import PresetRegistry
from beastforge.pipeline import prepare
from beastforge.rig.skeleton import build_skeleton
from tests.fixtures.objects import base_document, parent_document, write_object_library


def _animated_child() -> dict:
    document = base_document("child")
    document["clips"] = [
        {"name": "idle", "generator": "baseline", "duration": 1.0, "loop": True,
         "events": [{"name": "pulse", "time": 0.5}]}
    ]
    return document


def test_child_clips_are_not_merged(tmp_path: Path) -> None:
    child = _animated_child()
    parent = parent_document([{"name": "child", "object": "child@1.0.0"}])
    library = write_object_library(tmp_path, {("child", "1.0.0"): child})
    registry = ObjectRegistry.from_library_root(library)
    presets = PresetRegistry.from_library_root(library)
    recipe = Recipe.model_validate(parent)
    skeleton = build_skeleton(recipe.skeleton)
    resolution = resolve_instances(
        recipe,
        object_registry=registry,
        preset_registry=presets,
        parent_skeleton=skeleton,
        recipe_label="parent.yaml",
        tool_version="0.6.0",
    )
    assert resolution.findings == []
    child_built = resolution.instances[0].built
    assert child_built.clips  # the child itself has a clip

    built = prepare(
        recipe,
        document=parent,
        recipe_path="parent.yaml",
        tool_version="0.6.0",
        object_documents=registry.documents_for(recipe.instances),
        resolved_instances=resolution.instances,
    )
    manifest = build_manifest(
        recipe=recipe,
        recipe_path="parent.yaml",
        recipe_sha256=built.recipe_sha256,
        resolved_params=built.resolved_params,
        skeleton=built.skeleton,
        mesh=built.mesh,
        baked_clips=built.clips,
        textures=[],
        tool_version="0.6.0",
        texforge_version="0.0.0",
        instances=resolution.instances,
    )
    payload = manifest_json(manifest)
    assert payload["clips"] == []
    assert payload["events"] == []
    assert "idle" not in {clip["name"] for clip in payload["clips"]}
