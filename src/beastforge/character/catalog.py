"""The closed character-slider catalog.

One source of truth shared by the CLI (``--set``), the studio UI (slider groups),
and the MCP tools (``character_schema``). Every slider is a *multiplier* whose
neutral value is ``1.0``, so a character with no overrides compiles to the base
recipe unchanged. ``hair_length`` is the one normalised 0..1 control because it
has no meaningful "neutral" multiplier.

Adding a slider is an additive catalog change: give it an id, a group, a range,
and a neutral default, then teach :mod:`beastforge.character.compile` how to
apply it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Slider:
    """One semantic, closed-range control in the character document."""

    id: str
    group: str
    label: str
    minimum: float
    maximum: float
    default: float
    step: float
    unit: str
    description: str

    def to_json(self) -> dict[str, Any]:
        """Return the published schema shape (``min``/``max``, not ``minimum``)."""
        return {
            "id": self.id,
            "group": self.group,
            "label": self.label,
            "min": self.minimum,
            "max": self.maximum,
            "default": self.default,
            "step": self.step,
            "unit": self.unit,
            "description": self.description,
        }


@dataclass(frozen=True)
class Option:
    """One enum control whose value selects a named projection branch."""

    id: str
    label: str
    default: str
    values: tuple[str, ...]
    description: str

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "default": self.default,
            "values": list(self.values),
            "description": self.description,
        }


@dataclass(frozen=True)
class PaletteRole:
    """One semantic material role a character may recolour."""

    id: str
    label: str
    description: str

    def to_json(self) -> dict[str, Any]:
        return {"id": self.id, "label": self.label, "description": self.description}


GROUP_ORDER: tuple[str, ...] = ("proportions", "build", "face", "hair")

GROUP_LABELS: dict[str, str] = {
    "proportions": "Proportions",
    "build": "Build",
    "face": "Face",
    "hair": "Hair",
}

SLIDERS: tuple[Slider, ...] = (
    # -- proportions ------------------------------------------------------
    Slider(
        "height", "proportions", "Height", 0.85, 1.15, 1.0, 0.01, "ratio",
        "Body height, feet planted. Head proportions are controlled by head_size.",
    ),
    Slider(
        "arm_length", "proportions", "Arm length", 0.85, 1.20, 1.0, 0.01, "ratio",
        "Upper-arm and forearm length, measured from the shoulder.",
    ),
    Slider(
        "leg_length", "proportions", "Leg length", 0.85, 1.20, 1.0, 0.01, "ratio",
        "Thigh and shin length, measured from the hip.",
    ),
    Slider(
        "neck_length", "proportions", "Neck length", 0.80, 1.30, 1.0, 0.01, "ratio",
        "Length of the neck column between the chest and the skull.",
    ),
    Slider(
        "head_size", "proportions", "Head size", 0.80, 1.25, 1.0, 0.01, "ratio",
        "Skull volume plus every facial feature's radius and spacing.",
    ),
    Slider(
        "shoulders", "proportions", "Shoulder width", 0.75, 1.35, 1.0, 0.01, "ratio",
        "Distance between the shoulder joints.",
    ),
    Slider(
        "hips", "proportions", "Hip width", 0.75, 1.35, 1.0, 0.01, "ratio",
        "Distance between the hip joints.",
    ),
    Slider(
        "hand_size", "proportions", "Hand size", 0.70, 1.50, 1.0, 0.01, "ratio",
        "Fist mass at the wrist.",
    ),
    Slider(
        "foot_size", "proportions", "Foot size", 0.70, 1.50, 1.0, 0.01, "ratio",
        "Foot length and width at the ankle.",
    ),
    # -- build ------------------------------------------------------------
    Slider(
        "build", "build", "Build", 0.75, 1.30, 1.0, 0.01, "ratio",
        "Limb and neck thickness. One control for lean through heavy.",
    ),
    Slider(
        "chest", "build", "Chest width", 0.75, 1.35, 1.0, 0.01, "ratio",
        "Torso width across the chest.",
    ),
    Slider(
        "belly", "build", "Belly", 0.75, 1.35, 1.0, 0.01, "ratio",
        "Torso depth through the stomach.",
    ),
    # -- face -------------------------------------------------------------
    Slider(
        "eye_size", "face", "Eye size", 0.60, 1.50, 1.0, 0.01, "ratio",
        "Eyeball radius.",
    ),
    Slider(
        "eye_spacing", "face", "Eye spacing", 0.80, 1.25, 1.0, 0.01, "ratio",
        "Distance of each eye and brow from the centre line.",
    ),
    Slider(
        "brow_size", "face", "Brow size", 0.60, 1.50, 1.0, 0.01, "ratio",
        "Brow-ridge mass.",
    ),
    Slider(
        "nose_size", "face", "Nose size", 0.60, 1.60, 1.0, 0.01, "ratio",
        "Nose projection from the face.",
    ),
    Slider(
        "nose_width", "face", "Nose width", 0.60, 1.60, 1.0, 0.01, "ratio",
        "Nose width across the face.",
    ),
    Slider(
        "mouth_size", "face", "Mouth size", 0.60, 1.50, 1.0, 0.01, "ratio",
        "Lip mass and width.",
    ),
    Slider(
        "ear_size", "face", "Ear size", 0.60, 1.60, 1.0, 0.01, "ratio",
        "Ear radius.",
    ),
    Slider(
        "jaw_width", "face", "Jaw width", 0.70, 1.40, 1.0, 0.01, "ratio",
        "Face width across the jaw and cheekbones.",
    ),
    # -- hair -------------------------------------------------------------
    Slider(
        "hair_volume", "hair", "Hair volume", 0.50, 1.60, 1.0, 0.01, "ratio",
        "Thickness of the hair mass and any hair fall.",
    ),
    Slider(
        "hair_length", "hair", "Hair length", 0.0, 1.0, 0.55, 0.01, "ratio",
        "Length of the hair fall down the back. Only visible for style 'long'.",
    ),
)

OPTIONS: tuple[Option, ...] = (
    Option(
        "hair_style",
        "Hair style",
        "inherit",
        ("inherit", "shaved", "crop", "mass", "topknot", "long"),
        "inherit keeps the base recipe's hair; long adds a swept hair fall.",
    ),
)

PALETTE_ROLES: tuple[PaletteRole, ...] = (
    PaletteRole("skin", "Skin", "Body skin tone (arms, legs, torso)."),
    PaletteRole("face", "Face", "Face texture tone, usually slightly warmer than skin."),
    PaletteRole("hair", "Hair", "Hair and brow colour."),
    PaletteRole("eye", "Eye", "Iris colour."),
    PaletteRole("lip", "Lip", "Lip colour."),
    PaletteRole("cloth", "Cloth", "Trousers, wraps, and fabric."),
    PaletteRole("leather", "Leather", "Boots, belts, and leather trim."),
    PaletteRole("horn", "Horn", "Horn, bone, or marble appendages."),
)


class _Catalog:
    """Lookup helper over the frozen tuple definitions."""

    def __init__(self, sliders: tuple[Slider, ...], options: tuple[Option, ...]) -> None:
        self.sliders = sliders
        self.options = options
        self._sliders = {slider.id: slider for slider in sliders}
        self._options = {option.id: option for option in options}

    def slider(self, slider_id: str) -> Slider | None:
        """Return one slider definition, or ``None`` for an unknown id."""
        return self._sliders.get(slider_id)

    def option(self, option_id: str) -> Option | None:
        """Return one enum option definition, or ``None`` for an unknown id."""
        return self._options.get(option_id)

    def defaults(self) -> dict[str, float]:
        """Return every slider's neutral value."""
        return {slider.id: slider.default for slider in self.sliders}

    def option_defaults(self) -> dict[str, str]:
        """Return every enum option's default."""
        return {option.id: option.default for option in self.options}

    def groups(self) -> list[dict[str, Any]]:
        """Return sliders in stable group order, as published JSON."""
        published: list[dict[str, Any]] = []
        for group in GROUP_ORDER:
            members = [slider.to_json() for slider in self.sliders if slider.group == group]
            published.append({"id": group, "label": GROUP_LABELS[group], "sliders": members})
        return published


CATALOG = _Catalog(SLIDERS, OPTIONS)


def catalog_document(*, bases: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Return the published schema document shared by UI, CLI, and MCP.

    ``bases`` is optional contextual data: when supplied, each base carries the
    palette roles its materials can actually recolour, so an agent never sends a
    colour the base cannot render.
    """
    return {
        "schema_version": "1",
        "sliders": [slider.to_json() for slider in SLIDERS],
        "groups": CATALOG.groups(),
        "options": [option.to_json() for option in OPTIONS],
        "palette_roles": [role.to_json() for role in PALETTE_ROLES],
        "bases": list(bases or []),
    }


__all__ = [
    "CATALOG",
    "GROUP_LABELS",
    "GROUP_ORDER",
    "OPTIONS",
    "PALETTE_ROLES",
    "SLIDERS",
    "Option",
    "PaletteRole",
    "Slider",
    "catalog_document",
]
