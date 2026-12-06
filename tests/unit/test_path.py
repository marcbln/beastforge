"""SVG-style outline parsing and flattening."""

from __future__ import annotations

import math

import numpy as np
import pytest

from beastforge.geometry.path import (
    PathError,
    outline_rings,
    parse_path,
    resample_closed,
    sample_polyline,
)
from beastforge.model.recipe import Outline

SQUARE = "M 0 0 L 1 0 L 1 1 L 0 1 Z"


def _area(points: np.ndarray) -> float:
    x = points[:, 0]
    y = points[:, 1]
    return 0.5 * float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def test_lines_and_close() -> None:
    (points,) = parse_path(SQUARE)
    assert points.shape == (4, 2)
    assert math.isclose(abs(_area(points)), 1.0)


def test_implicit_lineto_after_moveto() -> None:
    (points,) = parse_path("M 0 0 1 0 1 1 0 1 Z")
    assert points.shape == (4, 2)


def test_relative_and_axis_commands() -> None:
    (points,) = parse_path("m 0 0 h 1 v 1 h -1 z")
    assert np.allclose(points, [[0, 0], [1, 0], [1, 1], [0, 1]])


def test_cubic_and_quadratic_flatten_to_steps() -> None:
    (cubic,) = parse_path("M 0 0 C 0 1 1 1 1 0", steps=8)
    assert cubic.shape == (9, 2)
    assert np.allclose(cubic[-1], [1, 0])
    (quad,) = parse_path("M 0 0 Q 0.5 1 1 0", steps=6)
    assert quad.shape == (7, 2)
    assert np.allclose(quad[-1], [1, 0])


def test_smooth_cubic_reflects_the_previous_control() -> None:
    explicit = parse_path("M 0 0 C 0 1 1 1 2 0 C 3 -1 4 -1 4 0", steps=4)[0]
    smooth = parse_path("M 0 0 C 0 1 1 1 2 0 S 4 -1 4 0", steps=4)[0]
    assert explicit.shape == smooth.shape
    assert np.allclose(explicit, smooth)


def test_arc_follows_the_circle() -> None:
    (points,) = parse_path("M 0 0 A 1 1 0 0 1 2 0", steps=16)
    assert np.allclose(points[-1], [2, 0])
    # Centre is (1, 0); every sample sits on the unit circle.
    assert np.allclose(np.linalg.norm(points - [1.0, 0.0], axis=1), 1.0, atol=1e-9)


def test_arc_with_zero_radius_is_a_line() -> None:
    (points,) = parse_path("M 0 0 A 0 0 0 0 1 1 0 L 1 1", steps=4)
    assert np.allclose(points[1], [1, 0])


def test_open_path_is_closed_implicitly() -> None:
    # The polygon is closed by wrapping to its first point, not by repeating it.
    (points,) = parse_path("M 0 0 L 1 0 L 1 1")
    assert points.shape == (3, 2)
    assert math.isclose(abs(_area(points)), 0.5)


def test_multiple_subpaths_become_separate_rings() -> None:
    source = "M 0 0 L 1 0 L 1 1 Z M 2 2 L 3 2 L 3 3 Z"
    subpaths = parse_path(source)
    assert len(subpaths) == 2
    rings = outline_rings(Outline(path=source))
    assert len(rings) == 2
    assert np.array_equal(rings[0], subpaths[0])
    assert np.array_equal(rings[1], subpaths[1])


def test_missing_coordinates_raise() -> None:
    with pytest.raises(PathError):
        parse_path("M 0 0 L 1")
    with pytest.raises(PathError):
        parse_path("L 0 0")


def test_outline_needs_exactly_one_of_points_or_path() -> None:
    with pytest.raises(PathError):
        outline_rings(Outline())
    with pytest.raises(PathError):
        outline_rings(Outline(points=[[0, 0], [1, 0], [1, 1]], path=SQUARE))


def test_outline_rings_can_be_smoothed() -> None:
    outline = Outline(points=[[0, 0], [1, 0], [1, 1], [0, 1]], samples=16)
    (points,) = outline_rings(outline)
    assert len(points) > 4


def test_resample_closed_keeps_the_authored_start_and_is_deterministic() -> None:
    angles = np.linspace(0.0, math.tau, 64, endpoint=False)
    circle = np.column_stack([np.cos(angles), np.sin(angles)])
    sampled = resample_closed(circle, 16)
    assert sampled.shape == (16, 2)
    assert np.allclose(sampled[0], [1.0, 0.0])
    assert np.array_equal(sampled, resample_closed(circle, 16))
    # Uniform arc length becomes uniform chords on a circle.
    lengths = np.linalg.norm(np.diff(np.vstack([sampled, sampled[:1]]), axis=0), axis=1)
    assert np.allclose(lengths, lengths[0], atol=1e-12)


def test_sample_polyline_hits_the_waypoints_and_exact_count() -> None:
    waypoints = np.array([[0.0, 0.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 2.0]])
    sampled = sample_polyline(waypoints, 9)
    assert sampled.shape == (9, 3)
    assert np.allclose(sampled[0], waypoints[0])
    assert np.allclose(sampled[-1], waypoints[-1])
    assert np.array_equal(sampled, sample_polyline(waypoints, 9))
    # Endpoints are clamped, so the curve never leaves the waypoint hull.
    assert sampled[:, 2].min() >= 0.0
    assert sampled[:, 2].max() <= 2.0
