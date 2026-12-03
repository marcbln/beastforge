"""Closed box primitives: topology, volume, UVs, and rigid weights."""

from __future__ import annotations

import math

import numpy as np

from beastforge.geometry.box import build_box, euler_xyz_degrees
from beastforge.geometry.closure import analyze_part
from beastforge.model.recipe import Bone, Box, Skeleton, Transform
from beastforge.rig.skeleton import build_skeleton


def _skeleton() -> object:
    return build_skeleton(
        Skeleton(
            root="root",
            bones=[
                Bone(
                    name="root",
                    parent=None,
                    rest=Transform(translation=[0.0, 0.0, 0.0], rotation=[0, 0, 0, 1]),
                )
            ],
            chains=[],
        )
    )


def test_box_is_a_closed_outward_solid() -> None:
    geometry = build_box(
        Box(name="plank", bone="root", center=[0.2, 0.5, -0.1], size=[0.8, 0.24, 0.035]),
        _skeleton(),
    )
    assert geometry.positions.shape == (24, 3)
    assert geometry.indices.shape == (12, 3)
    report = analyze_part(geometry.positions, geometry.indices, "plank")
    assert report.closed, report
    assert report.boundary_edges == 0
    assert report.non_manifold_edges == 0
    assert report.inconsistent_edges == 0
    assert report.degenerate_faces == 0
    assert math.isclose(report.signed_volume, 0.8 * 0.24 * 0.035, rel_tol=1e-12)
    assert np.all(geometry.weights[:, 0] == 1.0)
    assert np.all(geometry.joints[:, 0] == 0)


def test_box_rotation_is_x_then_y_then_z() -> None:
    rotation = euler_xyz_degrees([0.0, 0.0, 90.0])
    point = rotation @ np.array([1.0, 0.0, 0.0])
    assert np.allclose(point, [0.0, 1.0, 0.0], atol=1e-12)
    tilt = euler_xyz_degrees([90.0, 0.0, 0.0]) @ np.array([0.0, 1.0, 0.0])
    assert np.allclose(tilt, [0.0, 0.0, 1.0], atol=1e-12)


def test_box_uvs_use_metre_scale() -> None:
    geometry = build_box(
        Box(name="long-plank", bone="root", size=[2.0, 0.2, 0.04]),
        _skeleton(),
    )
    u = geometry.uv[:, 0]
    v = geometry.uv[:, 1]
    assert np.isclose(u.max() - u.min(), 2.0)
    assert np.isclose(v.max() - v.min(), 0.2)
