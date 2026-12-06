"""Planar outline helpers: area sign, containment, nesting, and crossings."""

from __future__ import annotations

import numpy as np
import pytest

from beastforge.geometry.outline import (
    match_rings,
    nesting_depths,
    orient_rings,
    perimeter,
    point_in_ring,
    rings_overlap,
    signed_area,
)

OUTER = np.array([[-1.0, -1.0], [1.0, -1.0], [1.0, 1.0], [-1.0, 1.0]])
HOLE = np.array([[-0.4, -0.4], [-0.4, 0.4], [0.4, 0.4], [0.4, -0.4]])
ISLAND = np.array([[-0.1, -0.1], [0.1, -0.1], [0.1, 0.1], [-0.1, 0.1]])


def test_signed_area_is_positive_counter_clockwise() -> None:
    assert signed_area(OUTER) > 0.0
    assert signed_area(HOLE) < 0.0
    assert abs(signed_area(HOLE)) > abs(signed_area(ISLAND))


def test_containment_counts_the_boundary_as_inside() -> None:
    assert point_in_ring(np.array([0.0, 0.0]), OUTER)
    assert not point_in_ring(np.array([2.0, 0.0]), OUTER)
    assert point_in_ring(np.array([1.0, 0.0]), OUTER)


def test_nesting_depth_distinguishes_island_hole_and_island_in_hole() -> None:
    assert nesting_depths([OUTER, HOLE, ISLAND]) == [0, 1, 2]


def test_orient_rings_normalises_winding_by_depth() -> None:
    rings, depths = orient_rings([OUTER, HOLE, ISLAND])
    assert depths == [0, 1, 2]
    assert signed_area(rings[0]) > 0.0
    assert signed_area(rings[1]) < 0.0
    assert signed_area(rings[2]) > 0.0


def test_nested_rings_do_not_count_as_crossing() -> None:
    assert not rings_overlap([OUTER, HOLE, ISLAND])


def test_crossing_rings_are_detected() -> None:
    shifted = OUTER.copy()
    shifted[:, 0] += 0.5
    assert rings_overlap([OUTER, shifted])


def test_self_intersecting_ring_is_detected() -> None:
    bowtie = np.array([[0.0, 0.0], [1.0, 1.0], [1.0, 0.0], [0.0, 1.0]])
    assert rings_overlap([bowtie])


def test_match_rings_follows_depth_and_position_not_order() -> None:
    left = np.array([[-0.8, -0.3], [-0.4, -0.3], [-0.4, 0.3], [-0.8, 0.3]])
    right = left + np.array([1.2, 0.0])
    reference = [OUTER, left, right]
    candidate = [right, OUTER, left]
    assert match_rings(reference, candidate) == [1, 2, 0]


def test_match_rings_rejects_a_different_nesting_shape() -> None:
    with pytest.raises(ValueError):
        match_rings([OUTER], [OUTER, HOLE])


def test_perimeter_wraps_back_to_the_start() -> None:
    lengths = perimeter(OUTER)
    assert lengths[0] == 0.0
    assert np.isclose(lengths[-1], 8.0, atol=1e-12)
