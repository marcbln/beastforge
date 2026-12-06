"""Closed solids from a 2D outline extruded through depth or along a path.

A sweep turns a *round* cross-section into a tube, which is why a squashed
capsule can only ever read as an ellipsoid. An extrusion is the other half of
the vocabulary: author the silhouette you actually want (a winglet, a fin, a
blade, an armour plate) in a 2D plane and give it a thickness. The silhouette is
either a flat polygon, a Catmull-Rom-smoothed point list, or an SVG-style path
(see :mod:`beastforge.geometry.path`); a path may carry several subpaths, and
containment decides which ring is an island and which is a hole.

Cross-sections can morph from one silhouette to another, scale linearly, and
follow a curved axis with rotation-minimising frames. Caps are ear-clipped with
hole bridging, so concave and perforated outlines stay one closed, outward-wound
solid.

Extruded surfaces are rigid: exactly one bone at weight 1.0, like a box.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from beastforge.geometry.box import UV_METRES_PER_TILE, euler_xyz_degrees
from beastforge.geometry.outline import (
    match_rings,
    nesting_depths,
    orient_rings,
    perimeter,
    point_in_ring,
    signed_area,
)
from beastforge.geometry.path import outline_rings, resample_closed, sample_polyline
from beastforge.geometry.sweep import SurfaceGeometry
from beastforge.model.recipe import Silhouette, Surface
from beastforge.rig.skeleton import BuiltSkeleton

_EPSILON = 1e-9

# (u axis, v axis) of the outline plane. The extrusion axis is u x v, so the
# basis is always right-handed and the 2D triangulation can be reused directly.
_PLANES: dict[str, tuple[np.ndarray, np.ndarray]] = {
    "XY": (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])),
    "XZ": (np.array([1.0, 0.0, 0.0]), np.array([0.0, 0.0, 1.0])),
    "YZ": (np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])),
}


# ---------------------------------------------------------------------------
# 2D triangulation
# ---------------------------------------------------------------------------


def _cross2(a: np.ndarray, b: np.ndarray, c: np.ndarray) -> float:
    return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))


def _point_in_triangle(point: np.ndarray, a: np.ndarray, b: np.ndarray, c: np.ndarray) -> bool:
    d1 = _cross2(a, b, point)
    d2 = _cross2(b, c, point)
    d3 = _cross2(c, a, point)
    has_negative = d1 < -_EPSILON or d2 < -_EPSILON or d3 < -_EPSILON
    has_positive = d1 > _EPSILON or d2 > _EPSILON or d3 > _EPSILON
    return not (has_negative and has_positive)


def _same(a: np.ndarray, b: np.ndarray) -> bool:
    return float(np.linalg.norm(a - b)) <= _EPSILON


def _find_ear(sequence: list[int], points: np.ndarray) -> int | None:
    """Return the position of one ear in ``sequence``, or ``None``."""
    count = len(sequence)
    for position in range(count):
        previous = sequence[position - 1]
        current = sequence[position]
        following = sequence[(position + 1) % count]
        a, b, c = points[previous], points[current], points[following]
        if _cross2(a, b, c) <= _EPSILON:
            continue
        blocked = False
        for other_position, other in enumerate(sequence):
            if other_position in (position, (position + 1) % count, (position - 1) % count):
                continue
            point = points[other]
            if _same(point, a) or _same(point, b) or _same(point, c):
                continue
            if _point_in_triangle(point, a, b, c):
                blocked = True
                break
        if not blocked:
            return position
    return None


def _ear_clip(sequence: list[int], points: np.ndarray) -> list[tuple[int, int, int]]:
    """Ear-clip an index sequence; zero-width bridge vertices are removed as needed."""
    current = list(sequence)
    triangles: list[tuple[int, int, int]] = []
    guard = 0
    limit = 8 * max(1, len(current) * len(current))
    while len(current) > 3 and guard < limit:
        guard += 1
        ear = _find_ear(current, points)
        if ear is not None:
            count = len(current)
            triangles.append(
                (current[ear - 1], current[ear], current[(ear + 1) % count])
            )
            current.pop(ear)
            continue
        # No convex ear: drop a degenerate (zero-area) vertex so bridging
        # duplicates cannot deadlock the loop.
        removed = False
        count = len(current)
        for position in range(count):
            a = points[current[position - 1]]
            b = points[current[position]]
            c = points[current[(position + 1) % count]]
            if abs(_cross2(a, b, c)) <= _EPSILON:
                current.pop(position)
                removed = True
                break
        if not removed:
            raise ValueError("the outline cannot be triangulated")
    if len(current) == 3:
        a, b, c = (points[index] for index in current)
        if _cross2(a, b, c) > _EPSILON:
            triangles.append((current[0], current[1], current[2]))
    return triangles


def triangulate(points: np.ndarray) -> list[tuple[int, int, int]]:
    """Ear-clip a simple polygon, returning counter-clockwise triangles.

    The gate rejects non-simple outlines before a build reaches this point; the
    sequence fallback keeps a hand-authored bad outline from crashing a render.
    """
    points = np.asarray(points, dtype=np.float64)
    if len(points) < 3:
        return []
    sequence = list(range(len(points)))
    if signed_area(points) <= 0.0:
        sequence.reverse()
    try:
        return _ear_clip(sequence, points)
    except ValueError:  # pragma: no cover - only a non-simple outline
        return [
            (sequence[0], sequence[position], sequence[position + 1])
            for position in range(1, len(sequence) - 1)
        ]


def _segment_blocked(
    a: np.ndarray,
    b: np.ndarray,
    points: np.ndarray,
    edges: list[tuple[int, int]],
    endpoints: tuple[int, int],
) -> bool:
    """True when the bridge segment crosses an outline edge or passes a vertex."""
    for start, end in edges:
        if start in endpoints or end in endpoints:
            continue
        c, d = points[start], points[end]
        ab_c = _cross2(a, b, c)
        ab_d = _cross2(a, b, d)
        cd_a = _cross2(c, d, a)
        cd_b = _cross2(c, d, b)
        if ((ab_c > _EPSILON and ab_d < -_EPSILON) or (ab_c < -_EPSILON and ab_d > _EPSILON)) and (
            (cd_a > _EPSILON and cd_b < -_EPSILON) or (cd_a < -_EPSILON and cd_b > _EPSILON)
        ):
            return True
    for index in range(len(points)):
        if index in endpoints:
            continue
        point = points[index]
        direction = b - a
        length = float(np.linalg.norm(direction))
        if length <= _EPSILON:
            continue
        offset = abs(_cross2(a, b, point)) / length
        projection = float(np.dot(point - a, direction)) / (length * length)
        if offset <= _EPSILON and -_EPSILON <= projection <= 1.0 + _EPSILON:
            return True
    return False


def _bridge(
    points: np.ndarray,
    holes: list[list[int]],
    edges: list[tuple[int, int]],
    outer: list[int],
    sequence: list[int],
) -> None:
    """Splice each hole into ``sequence`` through the shortest visible bridge."""
    for hole in holes:
        best: tuple[float, int, int] | None = None
        for hole_index in hole:
            for outer_index in outer:
                if _segment_blocked(
                    points[hole_index],
                    points[outer_index],
                    points,
                    edges,
                    (hole_index, outer_index),
                ):
                    continue
                midpoint = 0.5 * (points[hole_index] + points[outer_index])
                if not point_in_ring(midpoint, points[np.asarray(outer, dtype=int)]):
                    continue
                blocked = False
                for other in holes:
                    if other is hole:
                        continue
                    if point_in_ring(midpoint, points[np.asarray(other, dtype=int)]):
                        blocked = True
                        break
                if blocked:
                    continue
                distance = float(
                    np.dot(
                        points[hole_index] - points[outer_index],
                        points[hole_index] - points[outer_index],
                    )
                )
                candidate = (distance, hole_index, outer_index)
                if best is None or candidate < best:
                    best = candidate
        if best is None:
            raise ValueError("an outline hole cannot be bridged to its island")
        _, hole_index, outer_index = best
        position = sequence.index(outer_index)
        start = hole.index(hole_index)
        rotated = hole[start:] + hole[:start]
        sequence[position + 1 : position + 1] = rotated + [hole_index, outer_index]


def triangulate_region(
    rings: list[np.ndarray],
) -> tuple[np.ndarray, list[tuple[int, int, int]]]:
    """Triangulate one island plus its holes.

    ``rings[0]`` is the counter-clockwise island; the rest are clockwise holes.
    Triangles index the returned concatenated points (island first, then holes
    in order).
    """
    points = np.vstack(rings) if len(rings) > 1 else np.asarray(rings[0], dtype=np.float64)
    offsets = np.cumsum([0] + [len(ring) for ring in rings[:-1]])
    outer = [int(offsets[0] + index) for index in range(len(rings[0]))]
    sequence = list(outer)
    holes = [
        [int(offset + index) for index in range(len(rings[ring_index]))]
        for ring_index, offset in enumerate(offsets[1:], start=1)
    ]
    edges: list[tuple[int, int]] = []
    for offset, ring in zip(offsets, rings, strict=True):
        for index in range(len(ring)):
            edges.append((int(offset + index), int(offset + (index + 1) % len(ring))))
    _bridge(points, holes, edges, outer, sequence)
    return points, _ear_clip(sequence, points)


@dataclass
class _Region:
    """One island and the holes that belong to it, in concatenation order."""

    ring_indices: list[int]
    triangles: list[tuple[int, int, int]]


def planar_regions(rings: list[np.ndarray]) -> list[_Region]:
    """Group rings into islands and their direct holes by containment depth."""
    depths = nesting_depths(rings)
    regions: list[_Region] = []
    for island_index, depth in enumerate(depths):
        if depth % 2 != 0:
            continue
        hole_indices = [
            hole_index
            for hole_index, hole_depth in enumerate(depths)
            if hole_depth == depth + 1
            and point_in_ring(rings[hole_index][0], rings[island_index])
        ]
        region_rings = [rings[island_index]] + [rings[hole_index] for hole_index in hole_indices]
        _, triangles = triangulate_region(region_rings)
        regions.append(
            _Region(ring_indices=[island_index, *hole_indices], triangles=triangles)
        )
    return regions


# ---------------------------------------------------------------------------
# Cross-sections and the extrusion axis
# ---------------------------------------------------------------------------


@dataclass
class _Section:
    """One station: rings wound outward, a 2D scale, and its axis position."""

    rings: list[np.ndarray]
    scale: np.ndarray
    at: float


def _station_specs(
    surface: Surface,
) -> list[tuple[Silhouette | None, list[float] | None, float | None]]:
    """Lower the shorthand and the explicit station list to one spec form."""
    if surface.stations is not None:
        if surface.outline_end is not None or surface.scale is not None:
            raise ValueError(
                f"extruded surface {surface.name!r} cannot mix stations with outline_end/scale"
            )
        return [(station.outline, station.scale, station.at) for station in surface.stations]
    start = [1.0, 1.0] if surface.scale is None else list(surface.scale.start)
    end = [1.0, 1.0] if surface.scale is None else list(surface.scale.end)
    return [
        (None, start, 0.0),
        (surface.outline_end, end, 1.0),
    ]


def _sections(surface: Surface) -> list[_Section]:
    base = surface.outline
    if base is None:
        raise ValueError(f"extruded surface {surface.name!r} has no outline")
    specs = _station_specs(surface)
    if len(specs) < 2:
        raise ValueError(f"extruded surface {surface.name!r} needs at least two sections")

    raw: list[tuple[list[np.ndarray], list[int], np.ndarray, float]] = []
    current: Silhouette = base
    previous_scale = np.array([1.0, 1.0], dtype=np.float64)
    for index, (silhouette, scale, at) in enumerate(specs):
        if silhouette is not None:
            current = silhouette
        rings, depths = orient_rings(outline_rings(current))
        selected = previous_scale if scale is None else np.asarray(scale, dtype=np.float64)
        if selected.shape != (2,):
            raise ValueError(f"extruded surface {surface.name!r} needs two scale factors")
        if np.any(~np.isfinite(selected)) or np.any(selected <= 0.0):
            raise ValueError(f"extruded surface {surface.name!r} has a non-positive scale")
        position = index / (len(specs) - 1) if at is None else float(at)
        raw.append((rings, depths, selected, position))
        previous_scale = selected

    reference_rings = raw[0][0]
    matched = [raw[0]]
    for rings, depths, station_scale, at in raw[1:]:
        try:
            order = match_rings(reference_rings, rings)
        except ValueError as exc:
            raise ValueError(
                f"extruded surface {surface.name!r} morph stations must share "
                f"the same rings and nesting: {exc}"
            ) from exc
        matched.append(
            (
                [rings[index] for index in order],
                [depths[index] for index in order],
                station_scale,
                at,
            )
        )
    for previous, current_section in zip(matched, matched[1:], strict=False):
        if current_section[3] <= previous[3]:
            raise ValueError(
                f"extruded surface {surface.name!r} station positions must increase"
            )
    for _, _, _, position in matched:
        if not 0.0 <= position <= 1.0:
            raise ValueError(
                f"extruded surface {surface.name!r} station positions must be in [0, 1]"
            )

    # Arc-length resampling is only needed when the silhouette actually changes;
    # a plain extrusion keeps its authored corners.
    morph = any(
        any(
            not np.array_equal(a, b)
            for a, b in zip(rings, reference_rings, strict=False)
        )
        for rings, _, _, _ in matched[1:]
    )
    if morph:
        counts = [
            max(len(section[0][ring_index]) for section in matched)
            for ring_index in range(len(reference_rings))
        ]
        sections = [
            _Section(
                [resample_closed(ring, counts[index]) for index, ring in enumerate(rings)],
                scale,
                at,
            )
            for rings, _, scale, at in matched
        ]
    else:
        sections = [
            _Section([ring.copy() for ring in rings], scale, at)
            for rings, _, scale, at in matched
        ]
    return sections


def _rings_at(sections: list[_Section], position: float) -> list[np.ndarray]:
    """Interpolate the scaled silhouette at a normalised axis position."""
    if position <= sections[0].at:
        return [ring * sections[0].scale for ring in sections[0].rings]
    if position >= sections[-1].at:
        return [ring * sections[-1].scale for ring in sections[-1].rings]
    for left, right in zip(sections, sections[1:], strict=False):
        if left.at <= position <= right.at:
            span = right.at - left.at
            fraction = 0.0 if span <= _EPSILON else (position - left.at) / span
            return [
                (1.0 - fraction) * (a * left.scale) + fraction * (b * right.scale)
                for a, b in zip(left.rings, right.rings, strict=True)
            ]
    return [ring * sections[-1].scale for ring in sections[-1].rings]


def _axis_centers(surface: Surface) -> np.ndarray:
    """Ring centres in the outline frame ``[u, v, w]``, metres."""
    if surface.axis is not None:
        if surface.depth is not None:
            raise ValueError(
                f"extruded surface {surface.name!r} cannot set both depth and axis"
            )
        points = np.asarray(surface.axis.points, dtype=np.float64)
        if points.ndim != 2 or points.shape[1] != 3 or len(points) < 2:
            raise ValueError(f"extruded surface {surface.name!r} has a malformed axis")
        if np.any(~np.isfinite(points)):
            raise ValueError(f"extruded surface {surface.name!r} has a non-finite axis point")
        if surface.axis.samples > 0:
            points = sample_polyline(points, int(surface.axis.samples))
        if len(points) < 2:
            raise ValueError(f"extruded surface {surface.name!r} has a degenerate axis")
    else:
        depth = surface.depth
        if depth is None or not math.isfinite(float(depth)) or float(depth) <= 0.0:
            raise ValueError(f"extruded surface {surface.name!r} needs a positive depth")
        half = float(depth) * 0.5
        points = np.array([[0.0, 0.0, -half], [0.0, 0.0, half]], dtype=np.float64)
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if np.any(lengths <= _EPSILON):
        raise ValueError(f"extruded surface {surface.name!r} has a zero-length axis segment")
    return points


def _rotation_between(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Smallest rotation taking unit vector ``source`` to unit vector ``target``."""
    cross = np.cross(source, target)
    sine = float(np.linalg.norm(cross))
    cosine = float(np.dot(source, target))
    if sine <= 1e-12:
        if cosine > 0.0:
            return np.eye(3)
        helper = np.array([1.0, 0.0, 0.0]) if abs(source[0]) < 0.9 else np.array([0.0, 1.0, 0.0])
        axis = np.cross(source, helper)
        axis /= np.linalg.norm(axis)
        angle = math.pi
    else:
        axis = cross / sine
        angle = math.atan2(sine, cosine)
    skew = np.array(
        [
            [0.0, -axis[2], axis[1]],
            [axis[2], 0.0, -axis[0]],
            [-axis[1], axis[0], 0.0],
        ],
        dtype=np.float64,
    )
    return np.eye(3) + math.sin(angle) * skew + (1.0 - math.cos(angle)) * (skew @ skew)


def _frames(
    centers: np.ndarray,
    u_axis: np.ndarray,
    v_axis: np.ndarray,
    normal: np.ndarray,
) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Rotation-minimising frames along the axis, starting from the outline plane."""
    count = len(centers)
    tangents = np.zeros_like(centers)
    for index in range(count):
        if index == 0:
            direction = centers[1] - centers[0]
        elif index == count - 1:
            direction = centers[-1] - centers[-2]
        else:
            direction = centers[index + 1] - centers[index - 1]
        tangents[index] = direction / np.linalg.norm(direction)
    rotation = _rotation_between(normal, tangents[0])
    u = rotation @ u_axis
    v = rotation @ v_axis
    n = rotation @ normal
    frames = [(u, v, n)]
    for index in range(1, count):
        rotation = _rotation_between(tangents[index - 1], tangents[index])
        u = rotation @ u
        v = rotation @ v
        n = rotation @ n
        frames.append((u, v, n))
    return frames


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------


@dataclass
class _Resolved:
    """Everything the builder and the fold check need, before bone placement."""

    sections: list[_Section]
    centers: np.ndarray
    frames: list[tuple[np.ndarray, np.ndarray, np.ndarray]]
    cumulative: np.ndarray
    rings: list[list[np.ndarray]]


def _resolve(surface: Surface) -> _Resolved:
    """Resolve sections, axis centres, frames, and every cross-section."""
    outline = surface.outline
    if outline is None:
        raise ValueError(f"extruded surface {surface.name!r} has no outline")
    sections = _sections(surface)
    axis = _axis_centers(surface)
    u_axis, v_axis = _PLANES[outline.plane]
    normal = np.cross(u_axis, v_axis)
    centers = axis[:, :1] * u_axis + axis[:, 1:2] * v_axis + axis[:, 2:3] * normal
    frames = _frames(centers, u_axis, v_axis, normal)

    lengths = np.linalg.norm(np.diff(centers, axis=0), axis=1)
    cumulative = np.concatenate([[0.0], np.cumsum(lengths)])
    total = float(cumulative[-1])
    if total <= _EPSILON:
        raise ValueError(f"extruded surface {surface.name!r} has a zero-length axis")
    parameters = cumulative / total

    rings = [_rings_at(sections, float(parameter)) for parameter in parameters]
    counts = [len(ring) for ring in rings[0]]
    if counts != [len(ring) for ring in rings[-1]] or any(
        [len(ring) for ring in section] != counts for section in rings
    ):
        raise ValueError(f"extruded surface {surface.name!r} has inconsistent ring counts")
    return _Resolved(
        sections=sections,
        centers=centers,
        frames=frames,
        cumulative=cumulative,
        rings=rings,
    )


def _point_in_region(point: np.ndarray, rings: list[np.ndarray]) -> bool:
    """Parity containment: islands subtract holes, an island in a hole is solid."""
    return sum(1 for ring in rings if point_in_ring(point, ring)) % 2 == 1


def _line_parameter(
    origin: np.ndarray, direction: np.ndarray, a: np.ndarray, b: np.ndarray
) -> float | None:
    """Line ``origin + t * direction`` against segment ``a -> b``; return t."""
    edge = b - a
    denominator = float(direction[0] * edge[1] - direction[1] * edge[0])
    if abs(denominator) <= _EPSILON:
        return None
    offset = a - origin
    along_edge = (offset[0] * direction[1] - offset[1] * direction[0]) / denominator
    if not -_EPSILON <= along_edge <= 1.0 + _EPSILON:
        return None
    return (offset[0] * edge[1] - offset[1] * edge[0]) / denominator


def _line_material_intervals(
    origin: np.ndarray, direction: np.ndarray, rings: list[np.ndarray]
) -> list[tuple[float, float]]:
    """Parameter intervals where a 2D line passes through solid material."""
    if float(np.linalg.norm(direction)) <= _EPSILON:
        return []
    parameters: list[float] = []
    for ring in rings:
        for index in range(len(ring)):
            value = _line_parameter(
                origin, direction, ring[index], ring[(index + 1) % len(ring)]
            )
            if value is not None:
                parameters.append(value)
    parameters.sort()
    intervals: list[tuple[float, float]] = []
    for first, second in zip(parameters, parameters[1:], strict=False):
        if second - first <= _EPSILON:
            continue
        midpoint = origin + direction * (0.5 * (first + second))
        if _point_in_region(midpoint, rings):
            if intervals and first <= intervals[-1][1] + _EPSILON:
                intervals[-1] = (intervals[-1][0], second)
            else:
                intervals.append((first, second))
    return intervals


def _plane_intersection(
    first: tuple[np.ndarray, np.ndarray],
    second: tuple[np.ndarray, np.ndarray],
) -> tuple[np.ndarray, np.ndarray] | None:
    """Point and direction of the intersection of two planes, if not parallel."""
    normal_a, point_a = first
    normal_b, point_b = second
    cross = np.cross(normal_a, normal_b)
    if float(np.linalg.norm(cross)) <= _EPSILON:
        return None
    offset_a = float(np.dot(normal_a, point_a))
    offset_b = float(np.dot(normal_b, point_b))
    cosine = float(np.dot(normal_a, normal_b))
    determinant = 1.0 - cosine * cosine
    if abs(determinant) <= _EPSILON:
        return None
    alpha = (offset_a - cosine * offset_b) / determinant
    beta = (offset_b - cosine * offset_a) / determinant
    return alpha * normal_a + beta * normal_b, cross / np.linalg.norm(cross)


def _fold_in_resolved(resolved: _Resolved) -> str | None:
    """Detect a cross-section that folds through an earlier one.

    Two cross-section planes that meet inside the filled footprint mean the
    sections overlap; a U-shaped axis with thin sections still passes because
    its planes meet outside both footprints.
    """
    normals = [frame[2] for frame in resolved.frames]
    radii = [
        max((float(np.linalg.norm(ring, axis=1).max()) for ring in section), default=0.0)
        for section in resolved.rings
    ]
    count = len(normals)
    for first in range(count):
        for second in range(first + 1, count):
            # A ring can only meet the other plane's intersection line if its
            # bounding sphere reaches that plane.
            first_distance = abs(
                float(np.dot(normals[second], resolved.centers[first] - resolved.centers[second]))
            )
            second_distance = abs(
                float(np.dot(normals[first], resolved.centers[second] - resolved.centers[first]))
            )
            if (
                first_distance > radii[first] + _EPSILON
                or second_distance > radii[second] + _EPSILON
            ):
                continue
            planes = _plane_intersection(
                (normals[first], resolved.centers[first]),
                (normals[second], resolved.centers[second]),
            )
            if planes is None:
                continue
            origin, direction = planes
            spans: list[list[tuple[float, float]]] = []
            for row in (first, second):
                u, v, _ = resolved.frames[row]
                local_origin = np.array(
                    [
                        float(np.dot(origin - resolved.centers[row], u)),
                        float(np.dot(origin - resolved.centers[row], v)),
                    ]
                )
                local_direction = np.array(
                    [float(np.dot(direction, u)), float(np.dot(direction, v))]
                )
                spans.append(
                    _line_material_intervals(
                        local_origin, local_direction, resolved.rings[row]
                    )
                )
            if any(
                max(first_start, second_start) < min(first_end, second_end) - _EPSILON
                for first_start, first_end in spans[0]
                for second_start, second_end in spans[1]
            ):
                return (
                    f"cross-sections {first} and {second} overlap "
                    "(the axis bends too tightly)"
                )
    return None


def find_axis_fold(surface: Surface) -> str | None:
    """Return a description of a folding extrusion axis, or ``None``."""
    return _fold_in_resolved(_resolve(surface))


def build_extrusion(surface: Surface, skeleton: BuiltSkeleton) -> SurfaceGeometry:
    """Build one closed solid from the surface's outline, stations, and axis."""
    bone = surface.rigid_bone or surface.bones[0]
    if bone not in skeleton.names:
        raise ValueError(f"extruded surface {surface.name!r} references unknown bone {bone!r}")

    resolved = _resolve(surface)
    fold = _fold_in_resolved(resolved)
    if fold is not None:
        raise ValueError(f"extruded surface {surface.name!r} self-intersects: {fold}")
    centers = resolved.centers
    frames = resolved.frames
    cumulative = resolved.cumulative
    rings_2d = resolved.rings
    counts = [len(ring) for ring in rings_2d[0]]

    world = skeleton.world_matrices[bone]
    bone_rotation = world[:3, :3]
    bone_position = world[:3, 3]
    rotation = euler_xyz_degrees(surface.rotation)
    center = np.asarray(surface.center, dtype=np.float64)

    def to_world(local: np.ndarray) -> np.ndarray:
        return bone_rotation @ (rotation @ (local + center)) + bone_position

    positions: list[np.ndarray] = []
    uvs: list[np.ndarray] = []
    indices: list[np.ndarray] = []

    # Side walls: one strip per subpath, with a duplicated seam column at V = 1.
    ring_perimeters = [
        [perimeter(ring) for ring in section] for section in rings_2d
    ]
    for ring_index, count in enumerate(counts):
        strip = len(positions)
        for row, (section, frame) in enumerate(zip(rings_2d, frames, strict=True)):
            u, v, _ = frame
            ring = section[ring_index]
            for column in range(count + 1):
                index = column % count
                local = (
                    centers[row]
                    + u * float(ring[index, 0])
                    + v * float(ring[index, 1])
                )
                positions.append(to_world(local))
                uvs.append(
                    np.array(
                        [
                            ring_perimeters[row][ring_index][index] / UV_METRES_PER_TILE,
                            cumulative[row] / UV_METRES_PER_TILE,
                        ],
                        dtype=np.float64,
                    )
                )
        for row in range(len(rings_2d) - 1):
            back = strip + row * (count + 1)
            front = back + count + 1
            for column in range(count):
                indices.append(
                    np.array(
                        [back + column, back + column + 1, front + column + 1],
                        dtype=np.uint32,
                    )
                )
                indices.append(
                    np.array(
                        [back + column, front + column + 1, front + column],
                        dtype=np.uint32,
                    )
                )

    # Caps get their own vertices so the rim stays a hard edge. Holes are
    # bridged into the island before ear clipping.
    for cap_row, flip in ((0, True), (len(rings_2d) - 1, False)):
        section = rings_2d[cap_row]
        u, v, _ = frames[cap_row]
        for region in planar_regions(section):
            base = len(positions)
            for ring_index in region.ring_indices:
                for point in section[ring_index]:
                    local = centers[cap_row] + u * float(point[0]) + v * float(point[1])
                    positions.append(to_world(local))
                    uvs.append(
                        np.array(
                            [
                                float(point[0]) / UV_METRES_PER_TILE,
                                float(point[1]) / UV_METRES_PER_TILE,
                            ],
                            dtype=np.float64,
                        )
                    )
            for a, b, c in region.triangles:
                order = (a, c, b) if flip else (a, b, c)
                indices.append(np.array([base + index for index in order], dtype=np.uint32))

    if not indices:
        raise ValueError(f"extruded surface {surface.name!r} produced no faces")
    joint = skeleton.index(bone)
    vertex_count = len(positions)
    joints = np.zeros((vertex_count, 4), dtype=np.uint16)
    joints[:, 0] = joint
    return SurfaceGeometry(
        positions=np.asarray(positions, dtype=np.float64),
        uv=np.asarray(uvs, dtype=np.float64),
        joints=joints,
        weights=np.tile(np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64), (vertex_count, 1)),
        indices=np.asarray(indices, dtype=np.uint32).reshape(-1, 3),
    )


__all__ = [
    "build_extrusion",
    "find_axis_fold",
    "planar_regions",
    "triangulate",
    "triangulate_region",
]
