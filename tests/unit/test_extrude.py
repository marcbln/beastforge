"""Extruded outlines: closed topology, spline sampling, UVs, and rigid weights."""

from __future__ import annotations

import math

import numpy as np
import pytest

from beastforge.geometry.closure import ClosureReport, analyze_part
from beastforge.geometry.extrude import build_extrusion, triangulate
from beastforge.geometry.path import sample_spline
from beastforge.geometry.sweep import SurfaceGeometry
from beastforge.model.loader import load_recipe
from beastforge.model.recipe import (
    Bone,
    Meta,
    Outline,
    Recipe,
    Skeleton,
    Surface,
    Transform,
    Volume,
)
from beastforge.pipeline import prepare
from beastforge.rig.skeleton import build_skeleton
from beastforge.validation.surfaces import check_surfaces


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


def _surface(**overrides) -> Surface:
    values = {
        "name": "fin",
        "mode": "extrude",
        "kind": "extruded-solid",
        "bones": ["root"],
        "rigid_bone": "root",
        "depth": 0.08,
        "outline": Outline(
            points=[[-0.2, -0.1], [0.2, -0.1], [0.3, 0.1], [0.0, 0.2], [-0.3, 0.1]],
            plane="YZ",
        ),
    }
    values.update(overrides)
    return Surface(**values)


def test_extrusion_is_a_closed_outward_solid() -> None:
    geometry = build_extrusion(_surface(), _skeleton())
    report = analyze_part(geometry.positions, geometry.indices, "fin")
    assert report.closed, report
    assert report.boundary_edges == 0
    assert report.non_manifold_edges == 0
    assert report.inconsistent_edges == 0
    assert report.degenerate_faces == 0
    assert report.signed_volume > 0.0
    assert np.all(geometry.weights[:, 0] == 1.0)
    assert np.all(geometry.joints[:, 0] == 0)


def test_extrusion_respects_depth_and_plane() -> None:
    geometry = build_extrusion(_surface(depth=0.25), _skeleton())
    # plane YZ extrudes along X, centred on the bone.
    assert math.isclose(float(np.ptp(geometry.positions[:, 0])), 0.25, rel_tol=1e-12)
    assert float(np.ptp(geometry.positions[:, 1])) > 0.0
    assert float(np.ptp(geometry.positions[:, 2])) > 0.0


def test_spline_passes_through_its_control_points_and_closes() -> None:
    points = np.array([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]])
    sampled = sample_spline(points, 24)
    assert len(sampled) > len(points)
    for point in points:
        assert np.min(np.linalg.norm(sampled - point, axis=1)) < 1e-9
    # The loop is open-ended but wraps: the seam is a single segment, not a gap.
    assert np.linalg.norm(sampled[0] - sampled[-1]) < 1.0


def test_concave_outline_triangulates_without_degenerate_faces() -> None:
    # An L-shaped outline is concave: a fan from vertex 0 would leave the polygon.
    points = np.array(
        [[0.0, 0.0], [0.6, 0.0], [0.6, 0.2], [0.2, 0.2], [0.2, 0.6], [0.0, 0.6]]
    )
    triangles = triangulate(points)
    assert len(triangles) == len(points) - 2
    total_area = 0.0
    for a, b, c in triangles:
        ax, ay = points[a]
        bx, by = points[b]
        cx, cy = points[c]
        total_area += abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) * 0.5
    assert math.isclose(total_area, 0.20, rel_tol=1e-12)


def test_triangulate_normalises_clockwise_input() -> None:
    clockwise = np.array(
        [[0.0, 0.6], [0.2, 0.6], [0.2, 0.2], [0.6, 0.2], [0.6, 0.0], [0.0, 0.0]]
    )
    triangles = triangulate(clockwise)
    total_area = 0.0
    for a, b, c in triangles:
        ax, ay = clockwise[a]
        bx, by = clockwise[b]
        cx, cy = clockwise[c]
        total_area += abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) * 0.5
    assert math.isclose(total_area, 0.20, rel_tol=1e-12)


def test_cap_uvs_do_not_collapse() -> None:
    outline = Outline(
        points=[[-0.2, -0.1], [0.2, -0.1], [0.3, 0.1], [0.0, 0.2], [-0.3, 0.1]],
        plane="YZ",
        samples=16,
    )
    geometry = build_extrusion(_surface(outline=outline), _skeleton())
    uv = geometry.uv[geometry.indices]
    edge1 = uv[:, 1] - uv[:, 0]
    edge2 = uv[:, 2] - uv[:, 0]
    areas = np.abs(edge1[:, 0] * edge2[:, 1] - edge1[:, 1] * edge2[:, 0])
    assert float(areas.min()) > 1e-8


def _recipe(surface: Surface) -> Recipe:
    return Recipe(
        meta=Meta(
            name="probe",
            description="probe",
            category="other",
            tested_with="0.5.0",
            version="1.0.0",
        ),
        skeleton=Skeleton(
            root="root",
            bones=[
                Bone(
                    name="root",
                    parent=None,
                    rest=Transform(translation=[0.0, 0.0, 0.0], rotation=[0, 0, 0, 1]),
                )
            ],
        ),
        surfaces=[surface],
        volumes=[Volume(name="hit", role="hit", center=[0, 0, 0], extents=[1, 1, 1])],
    )


def _codes(surface: Surface) -> list[str]:
    return [finding.code for finding in check_surfaces(_recipe(surface), recipe_label="probe")]


def test_validation_accepts_a_valid_extrusion() -> None:
    assert _codes(_surface()) == []


def test_validation_requires_an_outline_and_depth() -> None:
    assert "surface-empty" in _codes(_surface(outline=None))
    assert "surface-empty" in _codes(_surface(depth=None))
    assert "surface-empty" in _codes(_surface(depth=0.0))


def test_validation_rejects_a_degenerate_outline() -> None:
    collinear = Outline(points=[[0.0, 0.0], [1.0, 0.0], [2.0, 0.0]])
    assert "surface-empty" in _codes(_surface(outline=collinear))


def test_validation_rejects_a_multi_bone_extrusion() -> None:
    surface = _surface(bones=["root", "root"], rigid_bone="root")
    assert "skin-rigid-multi-influence" in _codes(surface)


def test_validation_requires_the_extruded_kind() -> None:
    assert "surface-unsupported-mode" in _codes(_surface(kind="rigid-part"))


DONUT = (
    "M -1 -1 L 1 -1 L 1 1 L -1 1 Z "
    "M -0.4 -0.4 L -0.4 0.4 L 0.4 0.4 L 0.4 -0.4 Z"
)


def _analyse(geometry: SurfaceGeometry, name: str) -> ClosureReport:
    return analyze_part(geometry.positions, geometry.indices, name)


def test_hole_extrudes_to_one_closed_solid() -> None:
    surface = _surface(outline=Outline(path=DONUT, plane="XY"), depth=0.5)
    geometry = build_extrusion(surface, _skeleton())
    report = _analyse(geometry, "donut")
    assert report.closed, report
    assert report.boundary_edges == 0
    assert report.non_manifold_edges == 0
    assert report.degenerate_faces == 0
    assert math.isclose(report.signed_volume, (4.0 - 0.64) * 0.5, rel_tol=1e-12)


def test_disjoint_islands_extrude_to_one_surface() -> None:
    path = (
        "M -1 -1 L -0.2 -1 L -0.2 -0.2 L -1 -0.2 Z "
        "M 0.2 0.2 L 1 0.2 L 1 1 L 0.2 1 Z"
    )
    geometry = build_extrusion(
        _surface(outline=Outline(path=path, plane="XY"), depth=0.2), _skeleton()
    )
    report = _analyse(geometry, "islands")
    assert report.closed, report
    assert report.non_manifold_edges == 0
    assert math.isclose(report.signed_volume, 2 * 0.8 * 0.8 * 0.2, rel_tol=1e-12)


def _caps(geometry: SurfaceGeometry) -> tuple[np.ndarray, np.ndarray]:
    z = geometry.positions[:, 2]
    return (
        geometry.positions[z < z.min() + 1e-9],
        geometry.positions[z > z.max() - 1e-9],
    )


def test_morph_reaches_both_silhouettes() -> None:
    start = Outline(points=[[-0.5, -0.2], [0.5, -0.2], [0.5, 0.2], [-0.5, 0.2]], plane="XY")
    end = Outline(points=[[-0.15, -0.1], [0.15, -0.1], [0.15, 0.1], [-0.15, 0.1]], plane="XY")
    geometry = build_extrusion(_surface(outline=start, outline_end=end, depth=0.4), _skeleton())
    first, last = _caps(geometry)
    assert math.isclose(float(np.ptp(first[:, 0])), 1.0, rel_tol=1e-9)
    assert math.isclose(float(np.ptp(first[:, 1])), 0.4, rel_tol=1e-9)
    assert math.isclose(float(np.ptp(last[:, 0])), 0.3, rel_tol=1e-9)
    assert math.isclose(float(np.ptp(last[:, 1])), 0.2, rel_tol=1e-9)


def test_scale_profile_resizes_the_end_section() -> None:
    outline = Outline(points=[[-0.5, -0.2], [0.5, -0.2], [0.5, 0.2], [-0.5, 0.2]], plane="XY")
    geometry = build_extrusion(
        _surface(outline=outline, depth=0.4, scale={"start": [1.0, 1.0], "end": [0.5, 0.25]}),
        _skeleton(),
    )
    first, last = _caps(geometry)
    assert math.isclose(float(np.ptp(first[:, 0])), 1.0, rel_tol=1e-9)
    assert math.isclose(float(np.ptp(last[:, 0])), 0.5, rel_tol=1e-9)
    assert math.isclose(float(np.ptp(last[:, 1])), 0.1, rel_tol=1e-9)


def test_curved_axis_moves_and_aligns_the_sections() -> None:
    outline = Outline(points=[[-0.1, -0.1], [0.1, -0.1], [0.1, 0.1], [-0.1, 0.1]], plane="XY")
    axis = {"points": [[0.0, 0.0, 0.0], [0.3, 0.0, 0.3]], "samples": 0}
    geometry = build_extrusion(_surface(outline=outline, depth=None, axis=axis), _skeleton())
    # One subpath, four columns plus a seam duplicate per ring.
    start = geometry.positions[:4].mean(axis=0)
    end = geometry.positions[5:9].mean(axis=0)
    assert np.allclose(start, [0.0, 0.0, 0.0], atol=1e-12)
    assert np.allclose(end, [0.3, 0.0, 0.3], atol=1e-12)
    tangent = np.array([1.0, 0.0, 1.0]) / math.sqrt(2.0)
    assert abs(float(np.dot(geometry.positions[1] - geometry.positions[0], tangent))) < 1e-12
    assert _analyse(geometry, "curved").closed


def test_axis_fold_is_rejected_by_the_gate_and_the_builder() -> None:
    outline = Outline(points=[[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]], plane="XY")
    axis = {"points": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.2], [0.2, 0.0, 0.2]], "samples": 0}
    surface = _surface(outline=outline, depth=None, axis=axis)
    assert "surface-self-intersection" in _codes(surface)
    with pytest.raises(ValueError, match="self-intersects"):
        build_extrusion(surface, _skeleton())


def test_u_shaped_thin_axis_is_not_a_fold() -> None:
    # Opposite-facing sections far apart are legal for a thin wire-like section.
    outline = Outline(
        points=[[-0.02, -0.02], [0.02, -0.02], [0.02, 0.02], [-0.02, 0.02]],
        plane="XY",
    )
    axis = {
        "points": [[0.0, 0.0, 0.0], [0.5, 0.0, 0.0], [0.5, 0.0, 0.5], [0.0, 0.0, 0.5]],
        "samples": 0,
    }
    surface = _surface(outline=outline, depth=None, axis=axis)
    assert _codes(surface) == []
    assert _analyse(build_extrusion(surface, _skeleton()), "u-shape").closed


def test_gentle_curved_axis_passes_the_fold_gate() -> None:
    outline = Outline(points=[[-0.1, -0.1], [0.1, -0.1], [0.1, 0.1], [-0.1, 0.1]], plane="XY")
    axis = {"points": [[0.0, 0.0, 0.0], [0.02, 0.0, 0.3], [0.05, 0.0, 0.6]], "samples": 8}
    surface = _surface(outline=outline, depth=None, axis=axis)
    assert _codes(surface) == []
    assert _analyse(build_extrusion(surface, _skeleton()), "gentle").closed


def test_stations_morph_through_three_sections() -> None:
    surface = _surface(
        outline=Outline(points=[[-0.5, -0.2], [0.5, -0.2], [0.5, 0.2], [-0.5, 0.2]], plane="XY"),
        depth=None,
        stations=[
            {"at": 0.0, "scale": [1.0, 1.0]},
            {
                "at": 0.4,
                "outline": {"points": [[-0.3, -0.3], [0.3, -0.3], [0.3, 0.3], [-0.3, 0.3]]},
                "scale": [1.2, 0.8],
            },
            {
                "at": 1.0,
                "outline": {"points": [[-0.1, -0.05], [0.1, -0.05], [0.1, 0.05], [-0.1, 0.05]]},
                "scale": [0.5, 0.5],
            },
        ],
        axis={"points": [[0.0, 0.0, -0.2], [0.0, 0.0, 0.3], [0.1, 0.0, 0.8]], "samples": 12},
    )
    geometry = build_extrusion(surface, _skeleton())
    report = _analyse(geometry, "stations")
    assert report.closed, report
    assert report.degenerate_faces == 0


def test_morph_matches_reordered_holes_by_position() -> None:
    outer = "M -1 -1 L 1 -1 L 1 1 L -1 1 Z"
    left = "M -0.6 -0.4 L -0.2 -0.4 L -0.2 0.0 L -0.6 0.0 Z"
    right = "M 0.2 0.2 L 0.6 0.2 L 0.6 0.6 L 0.2 0.6 Z"
    left_end = "M -0.55 -0.35 L -0.25 -0.35 L -0.25 0.0 L -0.55 0.0 Z"
    right_end = "M 0.25 0.25 L 0.55 0.25 L 0.55 0.55 L 0.25 0.55 Z"
    start = Outline(path=f"{outer} {left} {right}", plane="XY")
    # The end silhouette lists the right hole before the left one.
    end = Outline(path=f"{outer} {right_end} {left_end}", plane="XY")
    surface = _surface(outline=start, outline_end=end, depth=0.2)
    assert _codes(surface) == []
    geometry = build_extrusion(surface, _skeleton())
    report = _analyse(geometry, "reordered-holes")
    assert report.closed, report
    assert report.non_manifold_edges == 0


def test_morph_resamples_unmatched_ring_counts() -> None:
    start = Outline(path=DONUT, plane="XY")
    end = Outline(
        path=(
            "M -0.9 -0.4 L -0.3 -0.9 L 0.3 -0.9 L 0.9 -0.4 L 0.9 0.4 "
            "L 0.3 0.9 L -0.3 0.9 L -0.9 0.4 Z "
            "M -0.2 -0.2 L 0.0 -0.3 L 0.2 -0.2 L 0.3 0.0 "
            "L 0.2 0.2 L 0.0 0.3 L -0.2 0.2 L -0.3 0.0 Z"
        ),
        plane="XY",
    )
    geometry = build_extrusion(_surface(outline=start, outline_end=end, depth=0.3), _skeleton())
    report = _analyse(geometry, "resampled-morph")
    assert report.closed, report
    assert report.non_manifold_edges == 0
    assert report.degenerate_faces == 0


def test_hole_morph_is_deterministic() -> None:
    start = Outline(path=DONUT, plane="XY")
    end = Outline(
        path=(
            "M -0.6 -0.5 L 0.6 -0.5 L 0.6 0.5 L -0.6 0.5 Z "
            "M -0.15 -0.1 L -0.15 0.1 L 0.15 0.1 L 0.15 -0.1 Z"
        ),
        plane="XY",
    )
    surface = _surface(
        outline=start,
        outline_end=end,
        depth=None,
        axis={"points": [[0.0, 0.0, 0.0], [0.01, 0.0, 0.3], [0.025, 0.0, 0.6]], "samples": 10},
    )
    first = build_extrusion(surface, _skeleton())
    second = build_extrusion(surface, _skeleton())
    assert np.array_equal(first.positions, second.positions)
    assert np.array_equal(first.indices, second.indices)
    assert _analyse(first, "hole-morph").closed


def test_validation_accepts_a_hole_and_a_morph() -> None:
    start = Outline(path=DONUT, plane="XY")
    end = Outline(
        path=(
            "M -0.6 -0.5 L 0.6 -0.5 L 0.6 0.5 L -0.6 0.5 Z "
            "M -0.15 -0.1 L -0.15 0.1 L 0.15 0.1 L 0.15 -0.1 Z"
        ),
        plane="XY",
    )
    assert _codes(_surface(outline=start)) == []
    assert _codes(_surface(outline=start, outline_end=end)) == []


def test_validation_rejects_unmatched_morph_rings() -> None:
    start = Outline(points=[[-0.5, -0.2], [0.5, -0.2], [0.5, 0.2], [-0.5, 0.2]], plane="XY")
    end = Outline(path=DONUT, plane="XY")
    assert "surface-empty" in _codes(_surface(outline=start, outline_end=end))


def test_validation_rejects_depth_and_axis_together() -> None:
    axis = {"points": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.2]], "samples": 0}
    assert "surface-empty" in _codes(_surface(axis=axis))


def test_validation_rejects_a_degenerate_axis() -> None:
    axis = {"points": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]], "samples": 0}
    assert "surface-empty" in _codes(_surface(depth=None, axis=axis))
    negative = {"points": [[0.0, 0.0, 0.0], [0.0, 0.0, 0.2]], "samples": -1}
    assert "recipe-param-range" in _codes(_surface(depth=None, axis=negative))


def test_validation_rejects_non_positive_scale() -> None:
    assert "recipe-param-range" in _codes(_surface(scale={"start": [0.0, 1.0], "end": [1.0, 1.0]}))


def test_validation_rejects_mixed_stations_and_shorthand() -> None:
    surface = _surface(
        outline_end=Outline(points=[[0.0, 0.0], [0.2, 0.0], [0.0, 0.2]], plane="XY"),
        stations=[
            {"at": 0.0, "scale": [1.0, 1.0]},
            {"at": 1.0, "scale": [0.5, 0.5]},
        ],
    )
    assert "surface-empty" in _codes(surface)


def test_validation_rejects_out_of_order_stations() -> None:
    surface = _surface(
        stations=[
            {"at": 0.6, "scale": [1.0, 1.0]},
            {"at": 0.2, "scale": [0.5, 0.5]},
        ]
    )
    assert "recipe-param-range" in _codes(surface)


def test_validation_rejects_mixed_explicit_and_default_station_order() -> None:
    surface = _surface(
        stations=[
            {"at": 0.8, "scale": [1.0, 1.0]},
            {"scale": [0.8, 0.8]},
            {"scale": [0.5, 0.5]},
        ]
    )
    assert "recipe-param-range" in _codes(surface)


def test_validation_rejects_crossing_rings() -> None:
    crossing = Outline(
        path=(
            "M -1 -1 L 1 -1 L 1 1 L -1 1 Z "
            "M 0.5 -1.5 L 1.5 -1.5 L 1.5 -0.5 L 0.5 -0.5 Z"
        ),
        plane="XY",
    )
    assert "surface-self-intersection" in _codes(_surface(outline=crossing))


def test_shipped_extrusions_are_closed_solids(repo_root) -> None:
    recipe, document = load_recipe(repo_root / "library/other/siege-gunship.yaml")
    built = prepare(
        recipe,
        document=document,
        recipe_path="siege-gunship",
        tool_version="0.5.0",
    )
    names = {surface.name for surface in recipe.surfaces if surface.mode == "extrude"}
    assert {"left-winglet", "right-winglet"} <= names
    for surface_range in built.mesh.surfaces:
        if surface_range.name not in names:
            continue
        start = surface_range.vertex_offset
        stop = start + surface_range.vertex_count
        indices = built.mesh.indices[
            surface_range.index_offset : surface_range.index_offset + surface_range.index_count
        ]
        report = analyze_part(
            built.mesh.positions[start:stop], indices - start, surface_range.name
        )
        assert report.closed, surface_range.name
        assert report.signed_volume > 0.0, surface_range.name
