"""Closed box primitives for props and simple hard-surface detail.

A box is the smallest closed solid that can describe a plank, a pipe, a crate
post, or a machine casing. It binds to exactly one bone at weight 1.0, so it
follows the rig without deforming. UVs are planar per face in metres, which
gives a texforge wood or metal texture a stable physical scale on every board.

No randomness is used, so output bytes depend only on the recipe.
"""

from __future__ import annotations

import math

import numpy as np

from beastforge.geometry.sweep import SurfaceGeometry
from beastforge.model.recipe import Box
from beastforge.rig.skeleton import BuiltSkeleton

# (normal, four unit corners wound counter-clockwise seen from outside).
# The corner order is deliberately fixed; the closure gate welds positions and
# verifies the winding, so a bad table fails validation instead of shipping.
_FACES: tuple[tuple[tuple[float, float, float], tuple[tuple[float, float, float], ...]], ...] = (
    (
        (1.0, 0.0, 0.0),
        ((1, -1, -1), (1, 1, -1), (1, 1, 1), (1, -1, 1)),
    ),
    (
        (-1.0, 0.0, 0.0),
        ((-1, -1, 1), (-1, 1, 1), (-1, 1, -1), (-1, -1, -1)),
    ),
    (
        (0.0, 1.0, 0.0),
        ((-1, 1, -1), (-1, 1, 1), (1, 1, 1), (1, 1, -1)),
    ),
    (
        (0.0, -1.0, 0.0),
        ((-1, -1, 1), (-1, -1, -1), (1, -1, -1), (1, -1, 1)),
    ),
    (
        (0.0, 0.0, 1.0),
        ((-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)),
    ),
    (
        (0.0, 0.0, -1.0),
        ((1, -1, -1), (-1, -1, -1), (-1, 1, -1), (1, 1, -1)),
    ),
)

# Planar UV axes per normal: (u-axis, v-axis) in box-local metres.
_UV_AXES: dict[tuple[float, float, float], tuple[int, int]] = {
    (1.0, 0.0, 0.0): (2, 1),
    (-1.0, 0.0, 0.0): (2, 1),
    (0.0, 1.0, 0.0): (0, 2),
    (0.0, -1.0, 0.0): (0, 2),
    (0.0, 0.0, 1.0): (0, 1),
    (0.0, 0.0, -1.0): (0, 1),
}

# One texture tile per metre. Texforge recipes are seamless, so a 1 m board
# shows roughly one tile of grain while a long crate side repeats it.
UV_METRES_PER_TILE = 1.0


def euler_xyz_degrees(rotation: list[float]) -> np.ndarray:
    """Return a column-vector rotation for degrees applied X, then Y, then Z."""
    rx, ry, rz = (math.radians(float(value)) for value in rotation)
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rot_x = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]], dtype=np.float64)
    rot_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    rot_z = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return rot_z @ rot_y @ rot_x


def build_box(box: Box, skeleton: BuiltSkeleton) -> SurfaceGeometry:
    """Build one capped, outward-wound box in the bound bone's rest space."""
    if box.bone not in skeleton.names:
        raise ValueError(f"box {box.name!r} references unknown bone {box.bone!r}")
    size = np.asarray(box.size, dtype=np.float64)
    if size.shape != (3,) or np.any(~np.isfinite(size)) or np.any(size <= 0.0):
        raise ValueError(f"box {box.name!r} needs three positive finite sizes")
    center = np.asarray(box.center, dtype=np.float64)
    rotation = euler_xyz_degrees(box.rotation)
    half = size * 0.5

    bone_world = skeleton.world_matrices[box.bone]
    bone_rot = bone_world[:3, :3]
    bone_pos = bone_world[:3, 3]
    joint = skeleton.index(box.bone)

    positions: list[np.ndarray] = []
    uvs: list[np.ndarray] = []
    indices: list[int] = []
    for normal, corners in _FACES:
        u_axis, v_axis = _UV_AXES[normal]
        base = len(positions)
        for corner in corners:
            local = np.asarray(corner, dtype=np.float64) * half
            world = bone_rot @ (rotation @ local + center) + bone_pos
            positions.append(world)
            u = (float(local[u_axis]) + 0.5) / UV_METRES_PER_TILE
            v = (float(local[v_axis]) + 0.5) / UV_METRES_PER_TILE
            uvs.append(np.array([u, v], dtype=np.float64))
        indices.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    count = len(positions)
    joints = np.zeros((count, 4), dtype=np.uint16)
    joints[:, 0] = joint
    return SurfaceGeometry(
        positions=np.asarray(positions, dtype=np.float64),
        uv=np.asarray(uvs, dtype=np.float64),
        joints=joints,
        weights=np.tile(np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64), (count, 1)),
        indices=np.asarray(indices, dtype=np.uint32).reshape(-1, 3),
    )


__all__ = ["UV_METRES_PER_TILE", "build_box", "euler_xyz_degrees"]
