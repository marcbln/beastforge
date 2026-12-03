"""Box primitive checks for props and hard-surface detail."""

from __future__ import annotations

import math

from beastforge.model.findings import ValidationFinding
from beastforge.model.recipe import Recipe
from beastforge.validation.common import check_identifier, duplicates, finding


def check_boxes(recipe: Recipe, *, recipe_label: str) -> list[ValidationFinding]:
    """Check names, bone bindings, sizes, rotations, and material references."""
    findings: list[ValidationFinding] = []
    bone_names = {bone.name for bone in recipe.skeleton.bones}
    material_names = {material.name for material in recipe.materials}
    declared = [surface.name for surface in recipe.surfaces]
    declared.extend(part.name for part in recipe.parts)
    declared.extend(box.name for box in recipe.boxes)
    for duplicate in duplicates(declared):
        # The surface and part checkers already report their own entries; only
        # report a duplicate once, from the box side when a box is involved.
        if any(box.name == duplicate for box in recipe.boxes):
            findings.append(
                finding(
                    "box-duplicate-name",
                    f"Box name {duplicate!r} is declared more than once.",
                    recipe=recipe_label,
                    path=f"boxes[{duplicate}]",
                    expected="unique surface, part, and box names",
                    actual=duplicate,
                    remedy="Rename one of the duplicate parts.",
                )
            )

    for box in recipe.boxes:
        path = f"boxes[{box.name}]"
        identifier = check_identifier(box.name, recipe=recipe_label, path=path)
        if identifier is not None:
            findings.append(identifier)
        if box.bone not in bone_names:
            findings.append(
                finding(
                    "box-bone-missing",
                    f"Box {box.name!r} references missing bone {box.bone!r}.",
                    recipe=recipe_label,
                    path=f"{path}.bone",
                    expected="an existing bone name",
                    actual=box.bone,
                    remedy="Add the bone to the skeleton or correct the name.",
                )
            )
        if len(box.size) != 3 or any(
            not math.isfinite(float(value)) or float(value) <= 0.0 for value in box.size
        ):
            findings.append(
                finding(
                    "box-size-invalid",
                    f"Box {box.name!r} size must be three positive finite metres.",
                    recipe=recipe_label,
                    path=f"{path}.size",
                    expected="[x, y, z] with every value > 0",
                    actual=box.size,
                    remedy="Use a size such as [0.8, 0.24, 0.035].",
                )
            )
        if len(box.center) != 3 or any(
            not math.isfinite(float(value)) for value in box.center
        ):
            findings.append(
                finding(
                    "box-center-invalid",
                    f"Box {box.name!r} center must be three finite metres.",
                    recipe=recipe_label,
                    path=f"{path}.center",
                    expected="[x, y, z] finite",
                    actual=box.center,
                    remedy="Use a finite bone-local offset.",
                )
            )
        if len(box.rotation) != 3 or any(
            not math.isfinite(float(value)) for value in box.rotation
        ):
            findings.append(
                finding(
                    "box-rotation-invalid",
                    f"Box {box.name!r} rotation must be three finite degrees.",
                    recipe=recipe_label,
                    path=f"{path}.rotation",
                    expected="[x, y, z] in degrees",
                    actual=box.rotation,
                    remedy="Use finite angles such as [0, 0, 45].",
                )
            )
        if box.material is not None and box.material not in material_names:
            findings.append(
                finding(
                    "box-material-unresolved",
                    f"Box {box.name!r} material {box.material!r} is not declared.",
                    recipe=recipe_label,
                    path=f"{path}.material",
                    expected="a material declared in materials[]",
                    actual=box.material,
                    remedy="Declare the material or fix the box reference.",
                )
            )
    return findings


__all__ = ["check_boxes"]
