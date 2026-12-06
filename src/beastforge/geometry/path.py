"""A small SVG-style 2D path parser for extruded outlines.

Extrusion needs a closed, filled region (an outer ring plus optional holes),
not a full SVG renderer. This module parses the path commands that describe a
silhouette — moveto, lines, cubic and quadratic curves, elliptical arcs, and
close — and flattens them deterministically into polygons. Everything is in
metres, like the rest of the geometry layer.

Supported: ``M``, ``L``, ``H``, ``V``, ``C``, ``S``, ``Q``, ``T``, ``A``, ``Z``
in both absolute and relative form. Numbers must be separated by whitespace or
a comma; arc flags may not be glued together (``a1 1 0 0 1 2 2``, not
``a1 1 0 011 1``). Curves are flattened with a fixed number of steps so the
output bytes never depend on floating-point tolerance.
"""

from __future__ import annotations

import math
import re

import numpy as np

from beastforge.model.recipe import Silhouette

_TOKEN_RE = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
_EPSILON = 1e-9

COMMANDS = frozenset("MmLlHhVvCcSsQqTtAaZz")


class PathError(ValueError):
    """A path string that cannot describe one closed outline."""


def dedupe(points: np.ndarray) -> np.ndarray:
    """Drop consecutive duplicates and an explicitly repeated closing point."""
    points = np.asarray(points, dtype=np.float64)
    if len(points) == 0:
        return points
    kept = [points[0]]
    for point in points[1:]:
        if float(np.linalg.norm(point - kept[-1])) > _EPSILON:
            kept.append(point)
    if len(kept) > 2 and float(np.linalg.norm(kept[0] - kept[-1])) <= _EPSILON:
        kept.pop()
    return np.asarray(kept, dtype=np.float64)


def sample_spline(points: np.ndarray, samples: int) -> np.ndarray:
    """Resample a closed outline as a centripetal Catmull-Rom spline."""
    if samples <= 0 or len(points) < 3:
        return points
    count = len(points)
    per_segment = max(2, int(round(max(samples, count) / count)))
    result: list[np.ndarray] = []
    for index in range(count):
        p0 = points[(index - 1) % count]
        p1 = points[index]
        p2 = points[(index + 1) % count]
        p3 = points[(index + 2) % count]

        def distance(a: np.ndarray, b: np.ndarray) -> float:
            return max(float(np.linalg.norm(b - a)) ** 0.5, _EPSILON)

        t0 = 0.0
        t1 = t0 + distance(p0, p1)
        t2 = t1 + distance(p1, p2)
        for step in range(per_segment):
            t = t1 + (t2 - t1) * step / per_segment
            result.append(_centripetal_point(p0, p1, p2, p3, t))
    return dedupe(np.asarray(result, dtype=np.float64))


def _centripetal_point(
    p0: np.ndarray,
    p1: np.ndarray,
    p2: np.ndarray,
    p3: np.ndarray,
    t: float,
) -> np.ndarray:
    """One point on the centripetal Catmull-Rom segment p1 -> p2."""

    def distance(a: np.ndarray, b: np.ndarray) -> float:
        return max(float(np.linalg.norm(b - a)) ** 0.5, _EPSILON)

    t0 = 0.0
    t1 = t0 + distance(p0, p1)
    t2 = t1 + distance(p1, p2)
    t3 = t2 + distance(p2, p3)
    a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
    a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
    a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
    b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
    b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
    return (t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2


def _cubic(
    p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, steps: int
) -> list[np.ndarray]:
    result = []
    for step in range(1, steps + 1):
        t = step / steps
        u = 1.0 - t
        result.append(u * u * u * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t * t * t * p3)
    return result


def _quadratic(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, steps: int) -> list[np.ndarray]:
    result = []
    for step in range(1, steps + 1):
        t = step / steps
        u = 1.0 - t
        result.append(u * u * p0 + 2 * u * t * p1 + t * t * p2)
    return result


def _arc(
    p0: np.ndarray,
    rx: float,
    ry: float,
    rotation: float,
    large_arc: bool,
    sweep: bool,
    p1: np.ndarray,
    steps: int,
) -> list[np.ndarray]:
    """Flatten an SVG elliptical arc (spec F.6.5 endpoint parameterization)."""
    if float(np.linalg.norm(p1 - p0)) <= _EPSILON:
        return []
    rx, ry = abs(rx), abs(ry)
    if rx <= _EPSILON or ry <= _EPSILON:
        return [p1]
    phi = math.radians(rotation)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    delta = (p0 - p1) * 0.5
    x1 = cos_phi * delta[0] + sin_phi * delta[1]
    y1 = -sin_phi * delta[0] + cos_phi * delta[1]
    scale = (x1 * x1) / (rx * rx) + (y1 * y1) / (ry * ry)
    if scale > 1.0:
        factor = math.sqrt(scale)
        rx *= factor
        ry *= factor
    numerator = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    denominator = rx * rx * y1 * y1 + ry * ry * x1 * x1
    if denominator <= _EPSILON:
        return [p1]
    sign = -1.0 if large_arc == sweep else 1.0
    coefficient = sign * math.sqrt(max(0.0, numerator / denominator))
    cx1 = coefficient * rx * y1 / ry
    cy1 = -coefficient * ry * x1 / rx
    cx = cos_phi * cx1 - sin_phi * cy1 + (p0[0] + p1[0]) * 0.5
    cy = sin_phi * cx1 + cos_phi * cy1 + (p0[1] + p1[1]) * 0.5

    def angle(ux: float, uy: float, vx: float, vy: float) -> float:
        dot = ux * vx + uy * vy
        cross = ux * vy - uy * vx
        return math.atan2(cross, dot)

    ux = (x1 - cx1) / rx
    uy = (y1 - cy1) / ry
    vx = (-x1 - cx1) / rx
    vy = (-y1 - cy1) / ry
    start = angle(1.0, 0.0, ux, uy)
    delta_angle = angle(ux, uy, vx, vy)
    if not sweep and delta_angle > 0.0:
        delta_angle -= math.tau
    elif sweep and delta_angle < 0.0:
        delta_angle += math.tau

    result = []
    for step in range(1, steps + 1):
        theta = start + delta_angle * step / steps
        cos_theta, sin_theta = math.cos(theta), math.sin(theta)
        result.append(
            np.array(
                [
                    cx + cos_phi * rx * cos_theta - sin_phi * ry * sin_theta,
                    cy + sin_phi * rx * cos_theta + cos_phi * ry * sin_theta,
                ],
                dtype=np.float64,
            )
        )
    return result


class _Reader:
    """Token cursor plus the current point and subpath state."""

    def __init__(self, data: str) -> None:
        self.tokens = _TOKEN_RE.findall(data)
        if not self.tokens:
            raise PathError("the path is empty")
        self.index = 0
        self.current = np.zeros(2, dtype=np.float64)
        self.start = np.zeros(2, dtype=np.float64)
        self.points: list[np.ndarray] = []
        self.subpaths: list[np.ndarray] = []
        self.cubic_control: np.ndarray | None = None
        self.quadratic_control: np.ndarray | None = None

    def done(self) -> bool:
        return self.index >= len(self.tokens)

    def peek(self) -> str:
        return self.tokens[self.index]

    def command(self) -> str:
        token = self.tokens[self.index]
        self.index += 1
        return token

    def numbers(self, count: int) -> list[float]:
        values: list[float] = []
        for _ in range(count):
            if self.done() or self.peek() in COMMANDS:
                raise PathError("a path command is missing its coordinates")
            values.append(float(self.tokens[self.index]))
            self.index += 1
        return values

    def flush_subpath(self) -> None:
        if not self.points:
            return
        if float(np.linalg.norm(self.points[-1] - self.start)) > _EPSILON:
            self.points.append(self.start.copy())
        self.subpaths.append(np.asarray(self.points, dtype=np.float64))
        self.points = []


def parse_path(data: str, *, steps: int = 12) -> list[np.ndarray]:
    """Parse an SVG path into closed subpath polygons (metres)."""
    reader = _Reader(data)
    steps = max(2, int(steps))
    command: str | None = None
    while not reader.done():
        token = reader.peek()
        if token in COMMANDS:
            command = reader.command()
        elif command is None:
            raise PathError(f"unexpected coordinate {token!r}; a path must start with a command")
        if command is None:  # pragma: no cover - guarded above
            raise PathError("missing path command")
        lower = command.lower()
        relative = command.islower()

        if lower == "z":
            reader.flush_subpath()
            reader.current = reader.start.copy()
            reader.cubic_control = None
            reader.quadratic_control = None
            command = None
            continue

        if lower == "m":
            x, y = reader.numbers(2)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                target += reader.current
            reader.flush_subpath()
            reader.start = target.copy()
            reader.current = target.copy()
            reader.points = [target.copy()]
            # Subsequent coordinate pairs are implicit linetos.
            command = "l" if relative else "L"
            reader.cubic_control = None
            reader.quadratic_control = None
            continue

        if lower == "l":
            x, y = reader.numbers(2)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                target += reader.current
            reader.points.append(target)
            reader.current = target
            reader.cubic_control = None
            reader.quadratic_control = None
        elif lower == "h":
            (x,) = reader.numbers(1)
            target = np.array([reader.current[0] + x if relative else x, reader.current[1]])
            reader.points.append(target)
            reader.current = target
            reader.cubic_control = None
            reader.quadratic_control = None
        elif lower == "v":
            (y,) = reader.numbers(1)
            target = np.array([reader.current[0], reader.current[1] + y if relative else y])
            reader.points.append(target)
            reader.current = target
            reader.cubic_control = None
            reader.quadratic_control = None
        elif lower == "c":
            x1, y1, x2, y2, x, y = reader.numbers(6)
            control1 = np.array([x1, y1], dtype=np.float64)
            control2 = np.array([x2, y2], dtype=np.float64)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                control1 += reader.current
                control2 += reader.current
                target += reader.current
            reader.points.extend(_cubic(reader.current, control1, control2, target, steps))
            reader.current = target
            reader.cubic_control = control2
            reader.quadratic_control = None
        elif lower == "s":
            x2, y2, x, y = reader.numbers(4)
            control2 = np.array([x2, y2], dtype=np.float64)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                control2 += reader.current
                target += reader.current
            control1 = (
                2.0 * reader.current - reader.cubic_control
                if reader.cubic_control is not None
                else reader.current
            )
            reader.points.extend(_cubic(reader.current, control1, control2, target, steps))
            reader.current = target
            reader.cubic_control = control2
            reader.quadratic_control = None
        elif lower == "q":
            x1, y1, x, y = reader.numbers(4)
            control = np.array([x1, y1], dtype=np.float64)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                control += reader.current
                target += reader.current
            reader.points.extend(_quadratic(reader.current, control, target, steps))
            reader.current = target
            reader.quadratic_control = control
            reader.cubic_control = None
        elif lower == "t":
            x, y = reader.numbers(2)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                target += reader.current
            control = (
                2.0 * reader.current - reader.quadratic_control
                if reader.quadratic_control is not None
                else reader.current
            )
            reader.points.extend(_quadratic(reader.current, control, target, steps))
            reader.current = target
            reader.quadratic_control = control
            reader.cubic_control = None
        elif lower == "a":
            rx, ry, rotation, large_arc, sweep, x, y = reader.numbers(7)
            target = np.array([x, y], dtype=np.float64)
            if relative:
                target += reader.current
            reader.points.extend(
                _arc(
                    reader.current,
                    rx,
                    ry,
                    rotation,
                    bool(large_arc),
                    bool(sweep),
                    target,
                    steps,
                )
            )
            reader.current = target
            reader.cubic_control = None
            reader.quadratic_control = None
        else:  # pragma: no cover - the token regex only admits known commands
            raise PathError(f"unsupported path command {command!r}")

    reader.flush_subpath()
    subpaths = [dedupe(subpath) for subpath in reader.subpaths]
    subpaths = [subpath for subpath in subpaths if len(subpath) >= 3]
    if not subpaths:
        raise PathError("the path has no closed subpath with three distinct points")
    return subpaths


def resample_closed(points: np.ndarray, count: int) -> np.ndarray:
    """Resample a closed polygon to ``count`` points evenly by arc length.

    The authored first point stays the first sample, so two silhouettes that
    start at the same place morph without sliding along the seam. The result is
    deterministic: no tolerance-dependent point count or position.
    """
    points = dedupe(np.asarray(points, dtype=np.float64))
    count = int(count)
    if len(points) < 3 or count <= 0:
        return points.copy()
    closed = np.vstack([points, points[:1]])
    lengths = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    total = float(lengths.sum())
    if total <= _EPSILON:
        return points.copy()
    cumulative = np.concatenate([[0.0], np.cumsum(lengths)])
    result: list[np.ndarray] = []
    segment = 0
    for index in range(count):
        distance = total * index / count
        while segment < len(lengths) - 1 and cumulative[segment + 1] < distance:
            segment += 1
        span = float(cumulative[segment + 1] - cumulative[segment])
        fraction = 0.0 if span <= _EPSILON else (distance - cumulative[segment]) / span
        start, end = closed[segment], closed[segment + 1]
        result.append(start + (end - start) * fraction)
    return np.asarray(result, dtype=np.float64)


def _catmull_rom(
    p0: np.ndarray,
    p1: np.ndarray,
    p2: np.ndarray,
    p3: np.ndarray,
    t: float,
) -> np.ndarray:
    """One point on the uniform Catmull-Rom segment p1 -> p2."""
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        2.0 * p1
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def sample_polyline(points: np.ndarray, samples: int) -> np.ndarray:
    """Resample an open 3D polyline as a Catmull-Rom path.

    ``samples`` is the exact output point count (at least the number of
    waypoints). Endpoints are clamped. Consecutive duplicate waypoints are
    dropped first so a repeated point cannot create a zero tangent.
    """
    array = np.asarray(points, dtype=np.float64)
    if len(array) < 2:
        return array.copy()
    kept = [array[0]]
    for point in array[1:]:
        if float(np.linalg.norm(point - kept[-1])) > _EPSILON:
            kept.append(point)
    waypoints = np.asarray(kept, dtype=np.float64)
    if len(waypoints) < 2:
        return waypoints
    samples = int(samples)
    if samples <= len(waypoints):
        return waypoints.copy()
    segments = len(waypoints) - 1
    base, extra = divmod(samples - 1, segments)
    result: list[np.ndarray] = [waypoints[0]]
    for index in range(segments):
        steps = base + (1 if index < extra else 0)
        p0 = waypoints[index - 1] if index > 0 else waypoints[0]
        p1 = waypoints[index]
        p2 = waypoints[index + 1]
        p3 = waypoints[index + 2] if index + 2 < len(waypoints) else waypoints[-1]
        for step in range(1, steps + 1):
            result.append(_catmull_rom(p0, p1, p2, p3, step / steps))
    return np.asarray(result, dtype=np.float64)


def outline_rings(outline: Silhouette) -> list[np.ndarray]:
    """Return every closed ring described by ``outline``.

    ``outline.points`` is one polygon with optional Catmull-Rom resampling;
    ``outline.path`` is an SVG path whose curves are flattened and may contain
    several subpaths (an outer ring plus holes). Exactly one of the two must be
    set. Rings are returned in authored order; containment is resolved later.
    """
    if outline.points is not None and outline.path is not None:
        raise PathError("an outline cannot set both points and path")
    if outline.path is not None:
        steps = max(2, int(outline.samples) or 12)
        return [dedupe(subpath) for subpath in parse_path(outline.path, steps=steps)]
    if outline.points is None:
        raise PathError("an outline needs points or a path")
    points = dedupe(np.asarray(outline.points, dtype=np.float64))
    if outline.samples > 0:
        points = sample_spline(points, int(outline.samples))
    return [points]


__all__ = [
    "COMMANDS",
    "PathError",
    "dedupe",
    "outline_rings",
    "parse_path",
    "resample_closed",
    "sample_polyline",
    "sample_spline",
]
