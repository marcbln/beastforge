"""Medium profiles, the derived manifest environment, and the swim generator."""

from __future__ import annotations

import numpy as np

from beastforge.anim.registry import REGISTRY, normalize_clip_params
from beastforge.export.manifest import build_manifest, manifest_json
from beastforge.model.loader import load_recipe
from beastforge.model.medium import MEDIUMS, PROFILES, profile_for
from beastforge.parts.registry import PresetRegistry
from beastforge.parts.resolve import resolve_parts
from beastforge.pipeline import prepare
from beastforge.validation.clips import check_clips
from tests.conftest import ROOT


def _built(relative: str):
    path = ROOT / relative
    recipe, document = load_recipe(path, recipe_label=relative)
    registry = PresetRegistry(ROOT / "library/parts", cwd=ROOT)
    resolution = resolve_parts(recipe, registry, recipe_label=relative)
    assert not resolution.findings, [f.message for f in resolution.findings]
    built = prepare(
        recipe,
        document=document,
        recipe_path=relative,
        tool_version="0.3.0",
        resolved_parts=resolution.parts,
    )
    return recipe, built, resolution


def test_every_medium_has_a_profile() -> None:
    assert tuple(PROFILES) == MEDIUMS
    assert PROFILES["land"].gravity == (0.0, -9.81, 0.0)
    assert PROFILES["space"].gravity == (0.0, 0.0, 0.0)
    assert PROFILES["water"].locomotion == "swim"
    assert PROFILES["space"].locomotion == "hover"
    # every profile is closed-table: no medium falls back silently
    assert all(profile_for(medium).medium == medium for medium in MEDIUMS)


def test_water_creature_publishes_a_buoyant_environment() -> None:
    recipe, built, resolution = _built("library/quadruped/reef-courser.yaml")
    assert recipe.meta.medium == "water"
    manifest = build_manifest(
        recipe=recipe,
        recipe_path="library/quadruped/reef-courser.yaml",
        recipe_sha256=built.recipe_sha256,
        resolved_params=built.resolved_params,
        skeleton=built.skeleton,
        mesh=built.mesh,
        baked_clips=built.clips,
        textures=[],
        tool_version="0.3.0",
        texforge_version="0.0.0",
        parts=resolution.parts,
    )
    payload = manifest_json(manifest)
    assert payload["schemaVersion"] == "1.2"
    assert payload["environment"] == {
        "medium": "water",
        "gravity": [0.0, -2.0, 0.0],
        "drag": 2.4,
        "locomotion": "swim",
    }


def test_swim_generator_moves_the_body() -> None:
    recipe, built, _resolution = _built("library/quadruped/reef-courser.yaml")
    clip = next(item for item in recipe.clips if item.name == "locomotion")
    params = normalize_clip_params(clip)
    spec = REGISTRY["swim"]
    functions = spec.factory(recipe, built.skeleton, params, 1.6, True)
    assert functions
    moved = 0
    for evaluate in functions.values():
        first = evaluate(0.0)
        later = evaluate(0.4)
        if not np.allclose(first.translation, later.translation) or not np.allclose(
            first.rotation, later.rotation
        ):
            moved += 1
    assert moved >= 4


def test_land_creature_with_hover_locomotion_warns() -> None:
    recipe, _built_creature, _resolution = _built("library/fighters/mountain-grappler.yaml")
    recipe.meta.medium = "land"
    for clip in recipe.clips:
        if clip.name == "locomotion":
            clip.generator = "hover-bob"
    findings = check_clips(recipe, recipe_label="mountain-grappler")
    mismatch = [item for item in findings if item.code == "clip-medium-locomotion-mismatch"]
    assert mismatch and mismatch[0].severity == "warning"
