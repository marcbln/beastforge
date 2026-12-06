"""Planar helpers for closed outlines: area, containment, and nesting.

Extruded outlines may contain holes, so the silhouette is a *set* of rings.
Whether a ring is a solid island or a hole is decided by containment: a ring
nested inside an odd number of other rings is a hole. Winding is then normalised
(outer rings counter-clockwise, holes clockwise) so the same triangulation and
wall code can treat every ring uniformly.
"""

from __future__ import annotations

import numpy as np

_EPSILON = 1e-9


def signed_area(points: np.ndarray) -> float:
    """Signed shoelace area; positive for counter-clockwise rings."""
    x = points[:, 0]
    y = points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def point_in_ring(point: np.ndarray, ring: np.ndarray) -> bool:
    """Ray-cast containment; a point on the ring counts as inside."""
    x, y = float(point[0]), float(point[1])
    inside = False
    count = len(ring)
    for index in range(count):
        x1, y1 = float(ring[index, 0]), float(ring[index, 1])
        x2, y2 = float(ring[(index + 1) % count, 0]), float(ring[(index + 1) % count, 1])
        # Boundary: the point is on the segment.
        cross = (x2 - x1) * (y - y1) - (y2 - y1) * (x - x1)
        if min(x1, x2) - _EPSILON <= x <= max(x1, x2) + _EPSILON and min(
            y1, y2
        ) - _EPSILON <= y <= max(y1, y2) + _EPSILON:
            length = float(np.hypot(x2 - x1, y2 - y1))
            if length > _EPSILON and abs(cross) / length <= _EPSILON:
                return True
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                inside = not inside
    return inside


def nesting_depths(rings: list[np.ndarray]) -> list[int]:
    """Count how many other rings contain each ring.

    Depth 0 is a solid island, depth 1 a hole, depth 2 an island inside a hole,
    and so on. The first vertex works as a test point because valid rings never
    touch; the gate rejects overlapping rings.
    """
    return [
        sum(
            1
            for other in range(len(rings))
            if other != index and point_in_ring(ring[0], rings[other])
        )
        for index, ring in enumerate(rings)
    ]


def orient_rings(rings: list[np.ndarray]) -> tuple[list[np.ndarray], list[int]]:
    """Return rings wound outward (CCW islands, CW holes) plus their depths."""
    depths = nesting_depths(rings)
    oriented: list[np.ndarray] = []
    for ring, depth in zip(rings, depths, strict=True):
        counter_clockwise = signed_area(ring) > 0.0
        if counter_clockwise != (depth % 2 == 0):
            ring = ring[::-1].copy()
        oriented.append(ring)
    return oriented, depths


def match_rings(reference: list[np.ndarray], candidate: list[np.ndarray]) -> list[int]:
    """Order candidate rings to match reference rings by depth and position.

    Morph stations do not have to list their holes in the same order. Rings are
    matched within the same nesting depth by nearest centroid; ties break on the
    authored index, so the result is deterministic. Raises when the two ring
    sets do not have the same nesting shape.
    """
    reference_depths = nesting_depths(reference)
    candidate_depths = nesting_depths(candidate)
    if sorted(reference_depths) != sorted(candidate_depths):
        raise ValueError("the rings do not have matching nesting depth")
    used: set[int] = set()
    order: list[int] = []
    for reference_index, depth in enumerate(reference_depths):
        target = reference[reference_index].mean(axis=0)
        best: tuple[float, int] | None = None
        for index, candidate_depth in enumerate(candidate_depths):
            if index in used or candidate_depth != depth:
                continue
            offset = candidate[index].mean(axis=0) - target
            key = (float(np.dot(offset, offset)), index)
            if best is None or key < best:
                best = key
        if best is None:  # pragma: no cover - guarded by the depth comparison
            raise ValueError("a reference ring has no matching candidate ring")
        used.add(best[1])
        order.append(best[1])
    return order


def _proper_cross(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray) -> bool:
    def cross(p: np.ndarray, q: np.ndarray, r: np.ndarray) -> float:
        return float((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]))

    ab_c = cross(a, b, c)
    ab_d = cross(a, b, d)
    cd_a = cross(c, d, a)
    cd_b = cross(c, d, b)
    return ((ab_c > _EPSILON) != (ab_d > _EPSILON)) and (
        (cd_a > _EPSILON) != (cd_b > _EPSILON)
    )


def rings_overlap(rings: list[np.ndarray]) -> bool:
    """True when any two non-adjacent edges cross properly.

    Adjacent edges share a vertex by construction and are skipped. Touching
    (collinear or vertex-on-edge) is allowed; the area and construction checks
    still reject a silhouette that has no usable region.
    """
    segments: list[tuple[np.ndarray, np.ndarray, int]] = []
    for ring_index, ring in enumerate(rings):
        count = len(ring)
        for index in range(count):
            segments.append((ring[index], ring[(index + 1) % count], ring_index))
    for first in range(len(segments)):
        a, b, ring_a = segments[first]
        for second in range(first + 1, len(segments)):
            c, d, ring_b = segments[second]
            if ring_a == ring_b and (
                np.array_equal(a, c)
                or np.array_equal(a, d)
                or np.array_equal(b, c)
                or np.array_equal(b, d)
            ):
                continue
            if _proper_cross(a, b, c, d):
                return True
    return False


def perimeter(points: np.ndarray) -> np.ndarray:
    """Cumulative arc length around a closed ring, starting at 0."""
    closed = np.vstack([points, points[:1]])
    lengths = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    return np.concatenate([[0.0], np.cumsum(lengths)])


__all__ = [
    "match_rings",
    "nesting_depths",
    "orient_rings",
    "perimeter",
    "point_in_ring",
    "rings_overlap",
    "signed_area",
]
