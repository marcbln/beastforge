"""Biped move generators: the strike curve and the pose-track library."""

from __future__ import annotations

import math

import numpy as np

from beastforge.anim.registry import (
    build_animation,
    check_clip_params,
    normalize_clip_params,
)
from beastforge.model.recipe import (
    Bone,
    Clip,
    Meta,
    Recipe,
    Skeleton,
    Transform,
    Volume,
)
from beastforge.rig.skeleton import build_skeleton


def _bone(name: str, parent: str | None, translation: list[float]) -> Bone:
    return Bone(
        name=name,
        parent=parent,
        rest=Transform(translation=translation, rotation=[0.0, 0.0, 0.0, 1.0]),
    )


def _biped() -> Recipe:
    bones = [
        _bone("root", None, [0.0, 0.0, 0.0]),
        _bone("hips", "root", [0.0, 0.95, 0.0]),
        _bone("spine-01", "hips", [0.0, 0.18, 0.0]),
        _bone("spine-02", "spine-01", [0.0, 0.18, 0.0]),
        _bone("chest", "spine-02", [0.0, 0.16, 0.0]),
        _bone("upper-arm-l", "chest", [0.2, 0.03, 0.0]),
        _bone("forearm-l", "upper-arm-l", [0.0, -0.28, 0.0]),
        _bone("hand-l", "forearm-l", [0.0, -0.25, 0.0]),
        _bone("thigh-r", "hips", [-0.1, -0.03, 0.0]),
        _bone("shin-r", "thigh-r", [0.0, -0.43, 0.0]),
        _bone("foot-r", "shin-r", [0.0, -0.40, 0.0]),
    ]
    return Recipe(
        meta=Meta(
            name="test-biped",
            description="a biped used by the move-generator unit tests",
            category="fighter",
            tested_with="0.2.0",
            version="1.0.0",
        ),
        skeleton=Skeleton(root="root", bones=bones),
        volumes=[Volume(name="hull", role="hit", center=[0, 1.0, 0], extents=[0.3, 0.3, 0.2])],
    )


def _angle(delta) -> float:
    """Rotation magnitude in degrees for a Delta quaternion ``[x, y, z, w]``."""
    w = float(np.clip(abs(delta.rotation[3]), -1.0, 1.0))
    return math.degrees(2.0 * math.acos(w))


def _evaluate(clip: Clip, recipe: Recipe, t: float):
    skeleton = build_skeleton(recipe.skeleton)
    params = normalize_clip_params(clip)
    functions = build_animation(recipe, skeleton, clip, params, 1.0, clip.loop)
    return {name: function(t) for name, function in functions.items()}


def test_strike_drives_the_named_limb_and_chambers_before_extending() -> None:
    recipe = _biped()
    clip = Clip(
        name="attack",
        generator="strike",
        ticks=24,
        params={
            "side": "left",
            "kind": "punch",
            "windup": 0.15,
            "strike": 0.10,
            "recovery": 0.15,
            "reach": 1.0,
            "twist": 0.3,
        },
    )
    chamber = _evaluate(clip, recipe, 0.0)
    contact = _evaluate(clip, recipe, 0.25)
    assert {"upper-arm-l", "forearm-l", "hand-l", "spine-02", "chest", "root"} <= set(chamber)
    # The shoulder opens up and the elbow straightens into the blow.
    assert _angle(contact["upper-arm-l"]) > _angle(chamber["upper-arm-l"])
    assert _angle(contact["forearm-l"]) < _angle(chamber["forearm-l"])
    # The torso twists and the root lunges forward (-Z) only on the way in.
    assert abs(float(contact["chest"].rotation[1])) > 0.0
    assert float(chamber["root"].translation[2]) == 0.0
    assert float(contact["root"].translation[2]) < 0.0


def test_strike_kick_uses_the_leg_chain() -> None:
    recipe = _biped()
    clip = Clip(
        name="attack",
        generator="strike",
        ticks=24,
        params={"side": "right", "kind": "kick", "windup": 0.15, "strike": 0.10},
    )
    contact = _evaluate(clip, recipe, 0.25)
    assert {"thigh-r", "shin-r", "foot-r"} <= set(contact)
    assert "forearm-l" not in contact


def test_strike_rejects_an_unknown_side_or_kind() -> None:
    clip = Clip(name="attack", generator="strike", params={"side": "up", "kind": "headbutt"})
    codes = {finding.code for finding in check_clip_params(clip, recipe_label="t")}
    assert "clip-strike-invalid" in codes


def test_pose_track_interpolates_between_keys() -> None:
    recipe = _biped()
    clip = Clip(
        name="stance",
        generator="pose-track",
        duration=1.0,
        loop=False,
        params={
            "poses": {
                "rest": {"chest": [0, 0, 0]},
                "bent": {"chest": [90, 0, 0], "root": {"loc": [0, 0, -0.2]}},
            },
            "keys": [{"at": 0.0, "pose": "rest"}, {"at": 1.0, "pose": "bent"}],
        },
    )
    halfway = _evaluate(clip, recipe, 0.5)
    assert math.isclose(_angle(halfway["chest"]), 45.0, abs_tol=0.5)
    assert math.isclose(float(halfway["root"].translation[2]), -0.1, abs_tol=1e-6)


def test_pose_track_validation_names_the_offending_bone_and_pose() -> None:
    clip = Clip(
        name="stance",
        generator="pose-track",
        duration=1.0,
        params={
            "poses": {"guard": {"spine-99": [10, 0, 0]}},
            "keys": [{"at": 0.0, "pose": "guard"}, {"at": 1.0, "pose": "missing"}],
        },
    )
    findings = check_clip_params(clip, recipe_label="t", bone_names={"chest"})
    codes = {finding.code for finding in findings}
    assert "clip-pose-bone-missing" in codes
    assert "clip-pose-missing" in codes
