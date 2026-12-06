"""Motion-channel evaluation on global time and its edge findings."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from beastforge.anim.motion import angle
from beastforge.model.recipe import Recipe
from beastforge.objects.registry import ObjectRegistry
from beastforge.objects.resolve import resolve_instances
from beastforge.parts.registry import PresetRegistry
from beastforge.rig.skeleton import build_skeleton
from tests.fixtures.objects import parent_document, wheel_document, write_object_library

VECTORS = json.loads(
    (Path(__file__).resolve().parents[1] / "fixtures/motion_vectors.json").read_text()
)["vectors"]


@pytest.mark.parametrize("vector", VECTORS, ids=[item["name"] for item in VECTORS])
def test_shared_vectors(vector: dict) -> None:
    assert angle(vector["channel"], vector["t"]) == pytest.approx(vector["expected"], abs=1e-9)


def test_global_time_starts_at_zero() -> None:
    assert angle({"kind": "spin", "defaultRate": 180.0, "phase": 0.0}, 0.0) == 0.0
    assert (
        angle({"kind": "oscillate", "defaultRate": 0.5, "amplitude": 12.0, "phase": 90.0}, 0.0)
        == 12.0
    )


@pytest.mark.parametrize(
    "channel",
    [
        {"kind": "spin", "defaultRate": 180.0, "phase": 0.0},
        {"kind": "oscillate", "defaultRate": 0.5, "amplitude": 12.0, "phase": 0.0},
    ],
)
def test_no_loop_snap(channel: dict) -> None:
    previous = angle(channel, 0.0)
    for step in range(1, 1001):
        value = angle(channel, step / 100.0)
        assert abs(value - previous) < 20.0  # a smooth step, never a wrap
        previous = value


def _codes(tmp_path: Path, motion: dict) -> list[str]:
    wheel = wheel_document()
    parent = parent_document([{"name": "wheel", "object": "wheel@1.0.0", "motion": [motion]}])
    library = write_object_library(tmp_path, {("wheel", "1.0.0"): wheel})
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


@pytest.mark.parametrize(
    "motion, expected",
    [
        (
            {"name": "x", "mode": "spin", "axis": [1, 1, 0], "default_rate": 180.0},
            "instance-motion-axis-invalid",
        ),
        (
            {"name": "x", "mode": "spin", "axis": [1, 0, 0], "default_rate": 0.0},
            "instance-motion-rate-invalid",
        ),
        (
            {
                "name": "x",
                "mode": "spin",
                "axis": [1, 0, 0],
                "default_rate": 180.0,
                "amplitude": 5.0,
            },
            "instance-motion-amplitude-invalid",
        ),
        (
            {"name": "x", "mode": "oscillate", "axis": [1, 0, 0], "default_rate": 0.5},
            "instance-motion-amplitude-invalid",
        ),
        (
            {
                "name": "x",
                "mode": "oscillate",
                "axis": [1, 0, 0],
                "default_rate": 0.5,
                "amplitude": 5.0,
                "phase": math.inf,
            },
            "instance-motion-phase-invalid",
        ),
    ],
)
def test_motion_edge_findings(tmp_path: Path, motion: dict, expected: str) -> None:
    assert expected in _codes(tmp_path, motion)
