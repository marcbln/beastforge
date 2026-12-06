"""Surface declaration checks (FR-015/016/019/020)."""

from __future__ import annotations

import math

import numpy as np

from beastforge.geometry.extrude import find_axis_fold
from beastforge.geometry.outline import (
    match_rings,
    orient_rings,
    rings_overlap,
    signed_area,
)
from beastforge.geometry.path import PathError, outline_rings
from beastforge.model.findings import ValidationFinding
from beastforge.model.parts import ResolvedPart
from beastforge.model.recipe import RadiusProfile, Recipe, Silhouette, Surface
from beastforge.validation.common import check_identifier, duplicates, finding

_KINDS = {"limb-tube", "torso-shell", "rigid-part", "swept-solid", "shell", "extruded-solid"}
_MODES = {"sweep", "extrude"}
_MIN_OUTLINE_AREA = 1e-9


def _check_silhouette(
    silhouette: Silhouette,
    *,
    surface_name: str,
    recipe_label: str,
    path: str,
    findings: list,
) -> list[np.ndarray] | None:
    """Validate one silhouette; return its outward-wound rings when usable."""
    malformed = silhouette.points is not None and any(
        len(point) != 2 for point in silhouette.points
    )
    if malformed:
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface_name!r} has a malformed outline point.",
                recipe=recipe_label,
                path=f"{path}.points",
                expected="2D [x, y] pairs",
                actual=silhouette.points,
                remedy="Write each outline point as [x, y] in metres.",
            )
        )
        return None
    if silhouette.samples < 0:
        findings.append(
            finding(
                "recipe-param-range",
                f"Extruded surface {surface_name!r} has negative outline samples.",
                recipe=recipe_label,
                path=f"{path}.samples",
                expected=">= 0 (0 keeps points as drawn and flattens curves at 12 steps)",
                actual=silhouette.samples,
                remedy="Use 0 for the default or a positive count.",
            )
        )
        return None
    try:
        rings = outline_rings(silhouette)
    except (PathError, ValueError) as exc:
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface_name!r} has an invalid outline: {exc}",
                recipe=recipe_label,
                path=path,
                expected="closed 2D rings with real area",
                actual=str(exc),
                remedy=(
                    "Fix outline.points/outline.path; a path takes SVG-style "
                    "M/L/H/V/C/S/Q/T/A/Z commands and any number of closed subpaths."
                ),
            )
        )
        return None
    if any(np.any(~np.isfinite(ring)) for ring in rings):
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface_name!r} has a non-finite outline point.",
                recipe=recipe_label,
                path=path,
                expected="finite coordinates",
                actual="NaN or infinity",
                remedy="Remove NaN/inf from the outline.",
            )
        )
        return None
    for ring in rings:
        distinct = len({(round(float(x), 9), round(float(y), 9)) for x, y in ring})
        if distinct < 3 or abs(signed_area(ring)) <= _MIN_OUTLINE_AREA:
            findings.append(
                finding(
                    "surface-empty",
                    f"Extruded surface {surface_name!r} has a degenerate ring.",
                    recipe=recipe_label,
                    path=path,
                    expected="at least three distinct, non-collinear points per ring",
                    actual=len(ring),
                    remedy="Give every subpath a real 2D area.",
                )
            )
            return None
    if rings_overlap(rings):
        findings.append(
            finding(
                "surface-self-intersection",
                f"Extruded surface {surface_name!r} has crossing outline rings.",
                recipe=recipe_label,
                path=path,
                expected="rings that nest without touching or crossing",
                actual="crossing edges",
                remedy="Keep holes strictly inside their island and islands disjoint.",
            )
        )
        return None
    oriented, _depths = orient_rings(rings)
    # Outward winding already encodes the sign: islands are CCW (+), holes CW (-).
    region_area = sum(signed_area(ring) for ring in oriented)
    if region_area <= _MIN_OUTLINE_AREA:
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface_name!r} has holes that consume its area.",
                recipe=recipe_label,
                path=path,
                expected="an island larger than all of its holes",
                actual=region_area,
                remedy="Shrink the holes or enlarge the island.",
            )
        )
        return None
    return oriented


def _check_axis(surface: Surface, *, recipe_label: str, path: str, findings: list) -> None:
    axis = surface.axis
    if axis is None:
        return
    if axis.samples < 0:
        findings.append(
            finding(
                "recipe-param-range",
                f"Extruded surface {surface.name!r} has negative axis samples.",
                recipe=recipe_label,
                path=f"{path}.axis.samples",
                expected=">= 0 (0 keeps the waypoints)",
                actual=axis.samples,
                remedy="Use 0 for the waypoints or a positive cross-section count.",
            )
        )
    points = np.asarray(axis.points, dtype=np.float64)
    if points.ndim != 2 or points.shape[1] != 3 or np.any(~np.isfinite(points)):
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface.name!r} has a malformed axis point.",
                recipe=recipe_label,
                path=f"{path}.axis.points",
                expected="[u, v, w] triplets in metres",
                actual=axis.points,
                remedy="Write each axis point as [u, v, w].",
            )
        )
        return
    if len(points) < 2:
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface.name!r} needs at least two axis points.",
                recipe=recipe_label,
                path=f"{path}.axis.points",
                expected=">= 2 points",
                actual=len(points),
                remedy="Give the extrusion axis a start and an end.",
            )
        )
        return
    lengths = np.linalg.norm(np.diff(points, axis=0), axis=1)
    if float(lengths.sum()) <= _MIN_OUTLINE_AREA or np.any(lengths <= 1e-9):
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface.name!r} has a zero-length axis segment.",
                recipe=recipe_label,
                path=f"{path}.axis.points",
                expected="consecutive points spaced apart",
                actual=str(points.tolist()),
                remedy="Remove repeated waypoints and give the axis a real length.",
            )
        )


def _check_outline(surface: Surface, *, recipe_label: str, path: str, findings: list) -> None:
    """Validate the outline, morph stations, axis, and depth of an extrusion."""
    outline = surface.outline
    base_rings: list[np.ndarray] | None = None
    if outline is None:
        findings.append(
            finding(
                "surface-empty",
                f"Extruded surface {surface.name!r} has no outline.",
                recipe=recipe_label,
                path=f"{path}.outline",
                expected="a closed 2D outline",
                actual=None,
                remedy="Add outline.points or outline.path; rings are closed implicitly.",
            )
        )
    else:
        base_rings = _check_silhouette(
            outline,
            surface_name=surface.name,
            recipe_label=recipe_label,
            path=f"{path}.outline",
            findings=findings,
        )

    if surface.stations is not None:
        if surface.outline_end is not None or surface.scale is not None:
            findings.append(
                finding(
                    "surface-empty",
                    f"Extruded surface {surface.name!r} mixes stations with outline_end/scale.",
                    recipe=recipe_label,
                    path=path,
                    expected="either stations or outline_end + scale",
                    actual="both forms",
                    remedy=(
                        "Use stations for three or more sections, or "
                        "outline_end + scale for two."
                    ),
                )
            )
        count = len(surface.stations)
        resolved: list[float | None] = []
        for index, station in enumerate(surface.stations):
            if station.at is None:
                resolved.append(index / (count - 1))
                continue
            value = float(station.at)
            if not math.isfinite(value) or not 0.0 <= value <= 1.0:
                findings.append(
                    finding(
                        "recipe-param-range",
                        f"Extruded surface {surface.name!r} has a station outside [0, 1].",
                        recipe=recipe_label,
                        path=f"{path}.stations[{index}].at",
                        expected="0 <= at <= 1",
                        actual=station.at,
                        remedy="Place stations along the axis from 0 to 1.",
                    )
                )
                resolved.append(None)
            else:
                resolved.append(value)
        previous_at: float | None = None
        for index, position in enumerate(resolved):
            if position is None:
                continue
            if previous_at is not None and position <= previous_at:
                findings.append(
                    finding(
                        "recipe-param-range",
                        f"Extruded surface {surface.name!r} has out-of-order stations.",
                        recipe=recipe_label,
                        path=f"{path}.stations[{index}].at",
                        expected="strictly increasing positions after defaults",
                        actual=position,
                        remedy="Order stations from start (0) to end (1).",
                    )
                )
            previous_at = position
        for index, station in enumerate(surface.stations):
            station_path = f"{path}.stations[{index}]"
            if station.scale is not None and (
                len(station.scale) != 2
                or any(
                    not math.isfinite(float(value)) or float(value) <= 0.0
                    for value in station.scale
                )
            ):
                findings.append(
                    finding(
                        "recipe-param-range",
                        f"Extruded surface {surface.name!r} has an invalid station scale.",
                        recipe=recipe_label,
                        path=f"{station_path}.scale",
                        expected="two positive scale factors",
                        actual=station.scale,
                        remedy="Use [su, sv] with both values > 0.",
                    )
                )
            if station.outline is not None and base_rings is not None:
                rings = _check_silhouette(
                    station.outline,
                    surface_name=surface.name,
                    recipe_label=recipe_label,
                    path=f"{station_path}.outline",
                    findings=findings,
                )
                if rings is not None and base_rings is not None:
                    try:
                        match_rings(base_rings, rings)
                    except ValueError:
                        findings.append(
                            finding(
                                "surface-empty",
                                f"Extruded surface {surface.name!r} morphs unmatched rings.",
                                recipe=recipe_label,
                                path=f"{station_path}.outline",
                                expected="the same islands and holes at every station",
                                actual=f"{len(rings)} rings",
                                remedy="Give every station the same outer ring and holes.",
                            )
                        )
    elif surface.outline_end is not None:
        end_rings = _check_silhouette(
            surface.outline_end,
            surface_name=surface.name,
            recipe_label=recipe_label,
            path=f"{path}.outline_end",
            findings=findings,
        )
        if end_rings is not None and base_rings is not None:
            try:
                match_rings(base_rings, end_rings)
            except ValueError:
                findings.append(
                    finding(
                        "surface-empty",
                        f"Extruded surface {surface.name!r} morphs unmatched rings.",
                        recipe=recipe_label,
                        path=f"{path}.outline_end",
                        expected="the same islands and holes in the end silhouette",
                        actual=f"{len(end_rings)} rings",
                        remedy="Give the end silhouette the same outer ring and holes.",
                    )
                )

    if surface.scale is not None:
        for name, scale in (("start", surface.scale.start), ("end", surface.scale.end)):
            if len(scale) != 2 or any(
                not math.isfinite(float(value)) or float(value) <= 0.0 for value in scale
            ):
                findings.append(
                    finding(
                        "recipe-param-range",
                        f"Extruded surface {surface.name!r} has an invalid {name} scale.",
                        recipe=recipe_label,
                        path=f"{path}.scale.{name}",
                        expected="two positive scale factors",
                        actual=scale,
                        remedy="Use [su, sv] with both values > 0.",
                    )
                )

    if surface.axis is not None:
        if surface.depth is not None:
            findings.append(
                finding(
                    "surface-empty",
                    f"Extruded surface {surface.name!r} sets both depth and axis.",
                    recipe=recipe_label,
                    path=path,
                    expected="exactly one of depth or axis",
                    actual="both",
                    remedy="Keep depth for a straight extrusion, or axis for a curved one.",
                )
            )
        _check_axis(surface, recipe_label=recipe_label, path=path, findings=findings)
    else:
        depth = surface.depth
        if depth is None or not math.isfinite(float(depth)) or float(depth) <= 0.0:
            findings.append(
                finding(
                    "surface-empty",
                    f"Extruded surface {surface.name!r} needs a positive depth or an axis.",
                    recipe=recipe_label,
                    path=f"{path}.depth",
                    expected="depth > 0 in metres, or axis.points",
                    actual=depth,
                    remedy="Set depth to the solid's thickness, or give it an axis path.",
                )
            )

    try:
        fold = find_axis_fold(surface)
    except ValueError:
        fold = None
    if fold is not None:
        findings.append(
            finding(
                "surface-self-intersection",
                f"Extruded surface {surface.name!r} folds through itself: {fold}.",
                recipe=recipe_label,
                path=f"{path}.axis" if surface.axis is not None else f"{path}.depth",
                expected="cross-sections that meet without overlapping",
                actual=fold,
                remedy=(
                    "Reduce the axis curvature or the section size, or add more "
                    "axis samples so the bend is distributed."
                ),
            )
        )


def check_surfaces(
    recipe: Recipe,
    *,
    recipe_label: str,
    parts: list[ResolvedPart] | None = None,
) -> list[ValidationFinding]:
    """Check modes, bone references, rigid bindings, and construction limits."""
    findings: list[ValidationFinding] = []
    bone_names = {bone.name for bone in recipe.skeleton.bones}
    by_name = {bone.name: bone for bone in recipe.skeleton.bones}
    seen: set[str] = set()
    entries: list[tuple[str, Surface]] = [
        (f"surfaces[{surface.name}]", surface) for surface in recipe.surfaces
    ]
    entries.extend((f"parts[{part.name}]", part.surface) for part in parts or [])
    for path, surface in entries:
        if surface.name in seen:
            findings.append(
                finding(
                    "duplicate-name",
                    f"Surface name {surface.name!r} is declared more than once.",
                    recipe=recipe_label,
                    path=path,
                    expected="unique surface names",
                    actual=surface.name,
                    remedy="Rename one of the duplicate surfaces.",
                )
            )
        seen.add(surface.name)
        identifier = check_identifier(surface.name, recipe=recipe_label, path=path)
        if identifier is not None:
            findings.append(identifier)

        if surface.mode not in _MODES:
            findings.append(
                finding(
                    "surface-unsupported-mode",
                    f"Surface {surface.name!r} requests unsupported mode {surface.mode!r}.",
                    recipe=recipe_label,
                    path=f"{path}.mode",
                    expected="one of: extrude, sweep",
                    actual=surface.mode,
                    remedy="Use mode: sweep for a tube or mode: extrude for a shaped solid.",
                )
            )
        if surface.kind not in _KINDS:
            findings.append(
                finding(
                    "surface-unsupported-mode",
                    f"Surface {surface.name!r} has unknown kind {surface.kind!r}.",
                    recipe=recipe_label,
                    path=f"{path}.kind",
                    expected="one of: " + ", ".join(sorted(_KINDS)),
                    actual=surface.kind,
                    remedy=(
                        "Use swept-solid, shell, rigid-part, extruded-solid, or an "
                        "accepted alias (limb-tube, torso-shell)."
                    ),
                )
            )
        elif surface.mode == "extrude" and surface.kind != "extruded-solid":
            findings.append(
                finding(
                    "surface-unsupported-mode",
                    f"Surface {surface.name!r} extrudes with kind {surface.kind!r}.",
                    recipe=recipe_label,
                    path=f"{path}.kind",
                    expected="extruded-solid",
                    actual=surface.kind,
                    remedy="Set kind: extruded-solid for an extruded outline.",
                )
            )
        elif surface.mode == "sweep" and surface.kind == "extruded-solid":
            findings.append(
                finding(
                    "surface-unsupported-mode",
                    f"Surface {surface.name!r} is swept with kind 'extruded-solid'.",
                    recipe=recipe_label,
                    path=f"{path}.kind",
                    expected="swept-solid, shell, rigid-part, or an alias",
                    actual=surface.kind,
                    remedy="Set mode: extrude, or use a swept kind.",
                )
            )
        if not surface.bones:
            findings.append(
                finding(
                    "surface-empty",
                    f"Surface {surface.name!r} binds to no bones.",
                    recipe=recipe_label,
                    path=f"{path}.bones",
                    expected="at least one bone",
                    actual=[],
                    remedy="List the ordered bones the surface is built from.",
                )
            )
        for index, bone in enumerate(surface.bones):
            if bone not in bone_names:
                findings.append(
                    finding(
                        "surface-bone-missing",
                        f"Surface {surface.name!r} references missing bone {bone!r}.",
                        recipe=recipe_label,
                        path=f"{path}.bones[{index}]",
                        expected="an existing bone name",
                        actual=bone,
                        remedy="Add the bone to the skeleton or correct the name.",
                    )
                )
        for index in range(1, len(surface.bones)):
            previous = surface.bones[index - 1]
            current = surface.bones[index]
            if previous in by_name and current in by_name and by_name[current].parent != previous:
                findings.append(
                    finding(
                        "chain-invalid",
                        f"Surface {surface.name!r} bone list is not contiguous at {current!r}.",
                        recipe=recipe_label,
                        path=f"{path}.bones[{index}]",
                        expected=f"parent {previous!r}",
                        actual=by_name[current].parent,
                        remedy="Order surface bones parent-to-child without gaps.",
                    )
                )
        if surface.mode == "extrude":
            _check_outline(surface, recipe_label=recipe_label, path=path, findings=findings)
            rigid = surface.rigid_bone or (surface.bones[0] if surface.bones else None)
            if len(surface.bones) != 1 or rigid != surface.bones[0]:
                findings.append(
                    finding(
                        "skin-rigid-multi-influence",
                        f"Extruded surface {surface.name!r} must bind to exactly one bone.",
                        recipe=recipe_label,
                        path=path,
                        expected="one bone, optionally repeated as rigid_bone",
                        actual=surface.bones,
                        remedy="List only the bone the extruded solid follows.",
                    )
                )
            if rigid is not None and rigid not in bone_names:
                findings.append(
                    finding(
                        "surface-bone-missing",
                        f"Extruded surface {surface.name!r} references missing bone {rigid!r}.",
                        recipe=recipe_label,
                        path=f"{path}.rigid_bone",
                        expected="an existing bone name",
                        actual=rigid,
                        remedy="Add the bone to the skeleton or correct the name.",
                    )
                )
        if surface.mode != "sweep":
            continue
        base_radius = surface.radius
        if base_radius is None:
            findings.append(
                finding(
                    "surface-empty",
                    f"Surface {surface.name!r} has no radius profile.",
                    recipe=recipe_label,
                    path=f"{path}.radius",
                    expected="a {start, end} profile or a list of radii",
                    actual=None,
                    remedy="Add radius, or use mode: extrude with an outline.",
                )
            )
        elif isinstance(base_radius, RadiusProfile):
            if base_radius.start <= 0.0 or base_radius.end <= 0.0:
                findings.append(
                    finding(
                        "surface-empty",
                        f"Surface {surface.name!r} has a non-positive radius.",
                        recipe=recipe_label,
                        path=f"{path}.radius",
                        expected="start and end > 0",
                        actual={"start": base_radius.start, "end": base_radius.end},
                        remedy="Use positive radii.",
                    )
                )
        elif any(float(value) <= 0.0 for value in base_radius):
            findings.append(
                finding(
                    "surface-empty",
                    f"Surface {surface.name!r} has a non-positive radius entry.",
                    recipe=recipe_label,
                    path=f"{path}.radius",
                    expected="all radii > 0",
                    actual=list(base_radius),
                    remedy="Use positive radii.",
                )
            )
        if surface.rings < 2:
            findings.append(
                finding(
                    "surface-empty",
                    f"Surface {surface.name!r} needs at least 2 rings.",
                    recipe=recipe_label,
                    path=f"{path}.rings",
                    expected=">= 2",
                    actual=surface.rings,
                    remedy="Raise rings to at least 2.",
                )
            )
        if surface.segments < 3:
            findings.append(
                finding(
                    "surface-empty",
                    f"Surface {surface.name!r} needs at least 3 radial segments.",
                    recipe=recipe_label,
                    path=f"{path}.segments",
                    expected=">= 3",
                    actual=surface.segments,
                    remedy="Raise segments to at least 3.",
                )
            )
        if not (0.0 < surface.blend <= 0.35):
            findings.append(
                finding(
                    "recipe-param-range",
                    f"Surface {surface.name!r} blend must be in (0, 0.35].",
                    recipe=recipe_label,
                    path=f"{path}.blend",
                    expected="0 < blend <= 0.35",
                    actual=surface.blend,
                    remedy="Use a blend fraction such as 0.25.",
                )
            )
    for duplicate in duplicates([surface.name for _path, surface in entries]):
        if duplicate:  # already reported per-surface; this keeps ordering stable
            continue
    return findings
