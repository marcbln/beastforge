"""Semantic material palette: role -> texture-aware colour patches.

Recolouring a material means writing the colour parameters that its texforge
texture actually declares. A texture with no colour knob (for example granite)
is left alone and reported as a warning, never patched with an unknown key that
would make texforge fail later.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from beastforge.model.findings import ValidationFinding
from beastforge.validation.common import finding

Slot = Literal["base", "light", "dark", "darker"]

COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

#: Texture name -> the colour parameters it declares.
TEXTURE_PALETTE: dict[str, dict[Slot, str]] = {
    "clouds": {"base": "sky-color", "light": "cloud-color", "dark": "shadow-color"},
    "skin-face": {"base": "skin-color", "dark": "shadow-color"},
    "hair": {"base": "root-color", "light": "tip-color", "darker": "root-color"},
    "eye-iris": {"base": "iris-color"},
    "denim": {"base": "indigo", "light": "highlight"},
    "leather": {"base": "base-color", "dark": "crease-color"},
    "marble-veined": {"base": "body-color", "dark": "vein-color"},
}

#: Material name -> palette role. Longer, more specific names win.
ROLE_ALIASES: dict[str, str] = {
    "skin": "skin",
    "body": "skin",
    "face": "face",
    "head": "face",
    "hair": "hair",
    "brow": "hair",
    "beard": "hair",
    "eye": "eye",
    "iris": "eye",
    "lip": "lip",
    "mouth": "lip",
    "cloth": "cloth",
    "wrap": "cloth",
    "fabric": "cloth",
    "trouser": "cloth",
    "sash": "cloth",
    "boot": "leather",
    "belt": "leather",
    "leather": "leather",
    "horn": "horn",
    "bone": "horn",
    "marble": "horn",
}


def role_for_material(material_name: str) -> str | None:
    """Map a material name to a palette role, or ``None`` when unmapped."""
    lowered = material_name.strip().lower()
    if lowered in ROLE_ALIASES:
        return ROLE_ALIASES[lowered]
    for token in re.split(r"[^a-z0-9]+", lowered):
        if token and token in ROLE_ALIASES:
            return ROLE_ALIASES[token]
    return None


def _clamp_channel(value: float) -> int:
    return max(0, min(255, int(round(value))))


def _parse_hex(value: str) -> tuple[int, int, int] | None:
    if not COLOR_RE.match(value):
        return None
    return int(value[1:3], 16), int(value[3:5], 16), int(value[5:7], 16)


def _to_hex(rgb: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{_clamp_channel(channel):02x}" for channel in rgb)


def mix(color: str, other: str, amount: float) -> str:
    """Mix ``color`` toward ``other`` by ``amount`` (0..1) in sRGB space."""
    left = _parse_hex(color)
    right = _parse_hex(other)
    if left is None or right is None:
        return color
    amount = max(0.0, min(1.0, amount))
    return _to_hex(
        (
            left[0] + (right[0] - left[0]) * amount,
            left[1] + (right[1] - left[1]) * amount,
            left[2] + (right[2] - left[2]) * amount,
        )
    )


def lighten(color: str, amount: float = 0.2) -> str:
    """Return a lighter shade of ``color``."""
    return mix(color, "#ffffff", amount)


def darken(color: str, amount: float = 0.25) -> str:
    """Return a darker shade of ``color``."""
    return mix(color, "#000000", amount)


def slot_color(value: str, slot: Slot) -> str:
    """Derive one texture slot from the role's chosen base colour."""
    if slot == "base":
        return value
    if slot == "light":
        return lighten(value, 0.2)
    if slot == "dark":
        return darken(value, 0.22)
    return darken(value, 0.35)


def current_color(material: dict[str, Any]) -> str | None:
    """Read the material's current base colour for the schema/UI."""
    texture = str(material.get("texture", ""))
    slots = TEXTURE_PALETTE.get(texture)
    if not slots:
        return None
    params = material.get("params") or {}
    key = slots.get("base")
    if key and isinstance(params.get(key), str):
        return str(params[key])
    return None


def palette_roles_for_materials(materials: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return the roles a base recipe can recolour, with their current colour.

    The result is UI/agent-facing: one entry per role, first material wins. Roles
    whose textures carry no colour knob are omitted so the editor cannot offer a
    slider that does nothing.
    """
    seen: dict[str, dict[str, Any]] = {}
    for material in materials:
        texture = str(material.get("texture", ""))
        if texture not in TEXTURE_PALETTE:
            continue
        role = role_for_material(str(material.get("name", "")))
        if role is None or role in seen:
            continue
        seen[role] = {
            "id": role,
            "material": material.get("name"),
            "texture": texture,
            "current": current_color(material),
        }
    return [seen[key] for key in sorted(seen)]


def apply_palette(
    document: dict[str, Any],
    palette: dict[str, str],
    *,
    recipe_label: str,
) -> list[ValidationFinding]:
    """Patch every material whose role matches a palette key.

    Returns warnings for roles that exist but cannot be expressed by their
    texture, and for palette keys that match no material at all.
    """
    findings: list[ValidationFinding] = []
    if not palette:
        return findings

    for role, value in sorted(palette.items()):
        if _parse_hex(value) is None:
            findings.append(
                finding(
                    "character-palette-invalid",
                    f"Palette role {role!r} has value {value!r}, which is not a #rrggbb colour.",
                    recipe=recipe_label,
                    path=f"palette.{role}",
                    expected="#rrggbb",
                    actual=value,
                    remedy="Use a six-digit hex colour such as #8d5a3b.",
                )
            )

    valid = {role: value for role, value in palette.items() if _parse_hex(value) is not None}
    matched: set[str] = set()
    for material in document.get("materials", []):
        material_role = role_for_material(str(material.get("name", "")))
        if material_role is None or material_role not in valid:
            continue
        texture = str(material.get("texture", ""))
        slots = TEXTURE_PALETTE.get(texture)
        if slots is None:
            findings.append(
                finding(
                    "character-palette-unsupported",
                    f"Material {material.get('name')!r} uses texture {texture!r}, "
                    f"which has no colour parameters; role {material_role!r} was left "
                    "unchanged.",
                    recipe=recipe_label,
                    path=f"palette.{material_role}",
                    expected="a texture with a colour parameter",
                    actual=texture,
                    remedy="Choose another base recipe or edit the material by hand.",
                    severity="warning",
                )
            )
            matched.add(material_role)
            continue
        params = dict(material.get("params") or {})
        for slot, key in slots.items():
            params[key] = slot_color(valid[material_role], slot)
        material["params"] = params
        matched.add(material_role)

    for role in sorted(set(valid) - matched):
        findings.append(
            finding(
                "character-palette-unknown",
                f"Palette role {role!r} matches no material in the base recipe.",
                recipe=recipe_label,
                path=f"palette.{role}",
                expected="a role present in the base recipe",
                actual=role,
                remedy="Inspect `beastforge character schema` for the roles this base supports.",
                severity="warning",
            )
        )
    return findings


__all__ = [
    "COLOR_RE",
    "ROLE_ALIASES",
    "TEXTURE_PALETTE",
    "apply_palette",
    "current_color",
    "darken",
    "lighten",
    "mix",
    "palette_roles_for_materials",
    "role_for_material",
    "slot_color",
]
