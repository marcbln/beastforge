"""Object interface, sub-object and spatial-instance checks.

Everything here is pure: callers pass the built bounds and primitive names, so
the gate, ``objects adopt`` and the catalog project exactly the same shape.
"""

from __future__ import annotations

import math
from typing import Any

from beastforge.model.findings import ValidationFinding
from beastforge.model.object import Instance, ObjectInterface, ObjectRef
from beastforge.model.recipe import Recipe
from beastforge.validation.common import finding

BOUNDS_TOLERANCE = 1e-4
AXIS_TOLERANCE = 1e-6


def _finite(values: list[float]) -> bool:
    return len(values) == 3 and all(math.isfinite(float(value)) for value in values)


def _bounds_pair(
    bounds: tuple[Any, Any] | None,
) -> tuple[list[float], list[float]] | None:
    if bounds is None:
        return None
    low, high = bounds
    return [float(value) for value in low], [float(value) for value in high]


def check_object_interface(
    recipe: Recipe,
    *,
    recipe_label: str,
    bounds: tuple[Any, Any] | None = None,
    strict: bool = False,
) -> list[ValidationFinding]:
    """Check the declared ``object`` block.

    The structural checks (origin finiteness, orientation, unit, explicit bounds
    validity) run without geometry. Passing ``bounds`` additionally checks the
    computed AABB match and that the origin lies inside it.
    """
    findings: list[ValidationFinding] = []
    interface = recipe.object
    if interface is None:
        findings.append(
            finding(
                "object-interface-undeclared",
                f"Recipe {recipe.meta.name!r} declares no object interface.",
                recipe=recipe_label,
                path="object",
                expected="an object block with origin, bounds and subobjects",
                actual=None,
                remedy=f"Run `beastforge objects adopt {recipe.meta.name}` and review the block.",
                severity="error" if strict else "warning",
            )
        )
        return findings

    if not _finite(interface.origin):
        findings.append(
            finding(
                "object-origin-invalid",
                "object.origin must be three finite numbers.",
                recipe=recipe_label,
                path="object.origin",
                expected="a finite [x, y, z] in metres",
                actual=interface.origin,
                remedy="Correct object.origin.",
            )
        )
    if interface.up != "Y" or interface.forward != "-Z":
        findings.append(
            finding(
                "object-orientation-unsupported",
                "object.up must be Y and object.forward must be -Z.",
                recipe=recipe_label,
                path="object.up",
                expected={"up": "Y", "forward": "-Z"},
                actual={"up": interface.up, "forward": interface.forward},
                remedy="Use up: Y and forward: '-Z'.",
            )
        )
    if interface.unit != "m":
        findings.append(
            finding(
                "object-unit-unsupported",
                f"object.unit must be m, got {interface.unit!r}.",
                recipe=recipe_label,
                path="object.unit",
                expected="m",
                actual=interface.unit,
                remedy="Author the object in metres.",
            )
        )

    declared_bounds: tuple[list[float], list[float]] | None = None
    if interface.bounds != "auto":
        low = [float(value) for value in interface.bounds.min]
        high = [float(value) for value in interface.bounds.max]
        if not _finite(low) or not _finite(high):
            findings.append(
                finding(
                    "object-bounds-invalid",
                    "Explicit object.bounds must be finite.",
                    recipe=recipe_label,
                    path="object.bounds",
                    expected="finite min and max vectors",
                    actual={"min": low, "max": high},
                    remedy="Use finite numbers or bounds: auto.",
                )
            )
        elif any(low[index] > high[index] for index in range(3)):
            findings.append(
                finding(
                    "object-bounds-invalid",
                    "Explicit object.bounds has min above max.",
                    recipe=recipe_label,
                    path="object.bounds",
                    expected="min <= max per axis",
                    actual={"min": low, "max": high},
                    remedy="Swap or correct the bounds.",
                )
            )
        else:
            declared_bounds = (low, high)

    computed = _bounds_pair(bounds)
    if computed is not None and declared_bounds is not None:
        low, high = declared_bounds
        for axis in range(3):
            if (
                abs(low[axis] - computed[0][axis]) > BOUNDS_TOLERANCE
                or abs(high[axis] - computed[1][axis]) > BOUNDS_TOLERANCE
            ):
                findings.append(
                    finding(
                        "object-bounds-mismatch",
                        "Explicit object.bounds differs from the computed AABB.",
                        recipe=recipe_label,
                        path="object.bounds",
                        expected={"min": computed[0], "max": computed[1]},
                        actual={"min": low, "max": high},
                        remedy="Update the declaration or use bounds: auto.",
                    )
                )
                break

    reference = computed or declared_bounds
    if reference is not None and _finite(interface.origin):
        low, high = reference
        inside = all(
            low[axis] - BOUNDS_TOLERANCE
            <= float(interface.origin[axis])
            <= high[axis] + BOUNDS_TOLERANCE
            for axis in range(3)
        )
        if not inside:
            findings.append(
                finding(
                    "object-origin-outside-bounds",
                    "object.origin lies outside the object bounds.",
                    recipe=recipe_label,
                    path="object.origin",
                    expected={"min": low, "max": high},
                    actual=interface.origin,
                    remedy="Move the origin inside the bounds or fix the geometry.",
                )
            )
    return findings


def subobject_detail(declared: list[str], built: list[str]) -> dict[str, Any] | None:
    """Return the mismatch detail, or ``None`` when the lists match exactly."""
    duplicates = sorted({name for name in declared if declared.count(name) > 1})
    missing = [name for name in built if name not in declared]
    extra = [name for name in declared if name not in built]
    reordered: list[str] = []
    if not duplicates and not missing and not extra and declared != built:
        reordered = list(declared)
    if not (duplicates or missing or extra or reordered):
        return None
    if duplicates:
        kind = "duplicate"
    elif missing:
        kind = "missing"
    elif extra:
        kind = "extra"
    else:
        kind = "reordered"
    return {
        "kind": kind,
        "missing": missing,
        "extra": extra,
        "duplicates": duplicates,
        "reordered": reordered,
    }


def check_subobjects(
    recipe: Recipe,
    *,
    recipe_label: str,
    built_names: list[str],
) -> list[ValidationFinding]:
    """Compare the authored ordered ``subobjects`` list with the built primitives."""
    interface = recipe.object
    if interface is None:
        return []
    detail = subobject_detail(interface.subobjects, built_names)
    if detail is None:
        return []
    return [
        finding(
            "subobject-mismatch",
            f"Declared subobjects do not match the built primitives ({detail['kind']}).",
            recipe=recipe_label,
            path="object.subobjects",
            expected=list(built_names),
            actual=detail,
            remedy="Reconcile object.subobjects with the built primitive order; bump the version.",
        )
    ]


def project_interface(
    recipe: Recipe,
    *,
    bounds_min: list[float],
    bounds_max: list[float],
    built_names: list[str],
) -> dict[str, Any] | None:
    """Return the single published interface shape, or ``None`` when undeclared."""
    interface = recipe.object
    if interface is None:
        return None
    return {
        "origin": [float(value) for value in interface.origin],
        "up": interface.up,
        "forward": interface.forward,
        "unit": interface.unit,
        "bounds": {
            "min": [float(value) for value in bounds_min],
            "max": [float(value) for value in bounds_max],
        },
        "subobjects": [
            {"id": name, "primitive": index} for index, name in enumerate(built_names)
        ],
    }


def draft_interface(
    *,
    built_names: list[str],
    origin: list[float] | None = None,
) -> dict[str, Any]:
    """Return a reviewable draft ``object`` block for ``objects adopt``."""
    return {
        "origin": [float(value) for value in (origin or [0.0, 0.0, 0.0])],
        "bounds": "auto",
        "subobjects": list(built_names),
    }


def default_interface(recipe: Recipe) -> ObjectInterface:
    """Return the declared interface or the identity defaults."""
    if recipe.object is not None:
        return recipe.object
    return ObjectInterface(origin=[0.0, 0.0, 0.0], subobjects=[])


# -- spatial instances ---------------------------------------------------
def check_attachment(
    instance: Instance,
    *,
    recipe: Recipe,
    recipe_label: str,
) -> list[ValidationFinding]:
    """Validate an attachment mode/value pair and its target."""
    findings: list[ValidationFinding] = []
    attach = instance.attach
    path = f"instances[{instance.name}].attach"
    if attach.mode == "world":
        if attach.socket is not None or attach.bone is not None:
            findings.append(
                finding(
                    "instance-attach-invalid",
                    f"Instance {instance.name!r} uses world attachment with a target.",
                    recipe=recipe_label,
                    path=path,
                    expected="no socket or bone for world attachment",
                    actual={"socket": attach.socket, "bone": attach.bone},
                    remedy="Remove socket/bone or choose a matching mode.",
                )
            )
    elif attach.mode == "socket":
        if attach.socket is None or attach.bone is not None:
            findings.append(
                finding(
                    "instance-attach-invalid",
                    f"Instance {instance.name!r} uses socket attachment without "
                    "exactly one socket.",
                    recipe=recipe_label,
                    path=path,
                    expected="socket set, bone unset",
                    actual={"socket": attach.socket, "bone": attach.bone},
                    remedy="Set socket and remove bone.",
                )
            )
        elif attach.socket not in {socket.name for socket in recipe.sockets}:
            findings.append(
                finding(
                    "instance-attach-missing",
                    f"Instance {instance.name!r} targets missing socket {attach.socket!r}.",
                    recipe=recipe_label,
                    path=f"{path}.socket",
                    expected=sorted(socket.name for socket in recipe.sockets),
                    actual=attach.socket,
                    remedy="Add the socket or fix the name.",
                )
            )
    elif attach.mode == "bone":
        if attach.bone is None or attach.socket is not None:
            findings.append(
                finding(
                    "instance-attach-invalid",
                    f"Instance {instance.name!r} uses bone attachment without exactly one bone.",
                    recipe=recipe_label,
                    path=path,
                    expected="bone set, socket unset",
                    actual={"socket": attach.socket, "bone": attach.bone},
                    remedy="Set bone and remove socket.",
                )
            )
        elif attach.bone not in {bone.name for bone in recipe.skeleton.bones}:
            findings.append(
                finding(
                    "instance-attach-missing",
                    f"Instance {instance.name!r} targets missing bone {attach.bone!r}.",
                    recipe=recipe_label,
                    path=f"{path}.bone",
                    expected=[bone.name for bone in recipe.skeleton.bones],
                    actual=attach.bone,
                    remedy="Add the bone or fix the name.",
                )
            )
    return findings


def parse_reference(
    instance: Instance, *, recipe_label: str
) -> tuple[ObjectRef | None, list[ValidationFinding]]:
    """Parse ``instances[].object`` into an exact pin."""
    try:
        return ObjectRef.parse(instance.object), []
    except ValueError as exc:
        return None, [
            finding(
                "instance-reference-invalid",
                f"Instance {instance.name!r} has an invalid object reference.",
                recipe=recipe_label,
                path=f"instances[{instance.name}].object",
                expected="name@MAJOR.MINOR.PATCH",
                actual=instance.object,
                remedy=str(exc),
            )
        ]


__all__ = [
    "AXIS_TOLERANCE",
    "BOUNDS_TOLERANCE",
    "check_attachment",
    "check_object_interface",
    "check_subobjects",
    "default_interface",
    "draft_interface",
    "parse_reference",
    "project_interface",
    "subobject_detail",
]
