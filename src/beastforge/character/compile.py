"""Pure character compilation: character document + base recipe -> recipe.

The projection is deliberately arithmetic and deterministic: scale bone rest
translations, multiply preset overrides, recolour material parameters. Nothing
here touches the filesystem or texforge, so the result is a pure function of
``(character, base document, preset documents)`` — the same inputs always produce
the same recipe digest, and therefore the same GLB.

Neutral values are exact identities. A character with no ``sliders``, no
``options``, and no ``palette`` compiles to the base recipe with only its meta
identity changed. That property is what lets the editor start from a real,
hand-tuned fighter instead of a synthetic mannequin.
"""

from __future__ import annotations

import copy
import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from beastforge import __version__
from beastforge.character.catalog import CATALOG
from beastforge.character.model import CharacterDocument
from beastforge.character.palette import apply_palette
from beastforge.model.findings import ValidationFinding
from beastforge.model.loader import RecipeParseError, parse_recipe
from beastforge.model.parts import PartPreset
from beastforge.model.recipe import Recipe
from beastforge.parts.registry import PresetRegistry
from beastforge.validation.common import finding

HAIR_PRESET = "humanoid-hair"
HAIR_TAIL_PRESET = "humanoid-hair-tail"
HAIR_TAIL_BONES = ("hair-02", "hair-03")
HAIR_STYLES = ("inherit", "shaved", "crop", "mass", "topknot", "long")

#: Radius a style uses for the hair mass, before ``hair_volume``.
HAIR_STYLE_RADIUS = {"crop": 0.048, "mass": 0.068, "topknot": 0.056, "long": 0.060}

HEAD_CHILD_BONES = (
    "eye-l",
    "eye-r",
    "brow-l",
    "brow-r",
    "nose",
    "jaw",
    "mouth",
    "ear-l",
    "ear-r",
    "crown",
    "hair",
)

#: Preset name -> (key, multiplier source). ``None`` means "skip when 1.0".
PART_MULTIPLIERS: tuple[tuple[str, str], ...] = (
    ("humanoid-torso", "squash-x"),
    ("humanoid-torso", "squash-z"),
    ("humanoid-torso", "radius-start"),
    ("humanoid-neck", "radius-start"),
    ("humanoid-neck", "radius-end"),
    ("humanoid-arm", "radius-start"),
    ("humanoid-arm", "radius-end"),
    ("humanoid-leg", "radius-start"),
    ("humanoid-leg", "radius-end"),
    ("humanoid-fist", "radius-start"),
    ("humanoid-foot", "radius-start"),
    ("humanoid-foot", "squash-x"),
    ("humanoid-head", "radius-start"),
    ("humanoid-head", "radius-end"),
    ("humanoid-head", "scale-x"),
    ("humanoid-eye", "radius-start"),
    ("humanoid-brow", "radius-start"),
    ("humanoid-nose", "radius-start"),
    ("humanoid-nose", "squash-x"),
    ("humanoid-mouth", "radius-start"),
    ("humanoid-mouth", "squash-x"),
    ("humanoid-ear", "radius-start"),
    ("humanoid-hair", "radius-start"),
    ("humanoid-hair", "squash-x"),
    ("humanoid-hair", "squash-z"),
    ("humanoid-hair-tail", "radius-start"),
    ("humanoid-hair-tail", "radius-end"),
)


@dataclass
class CompileOutcome:
    """A compiled recipe plus the facts the CLI and editor report."""

    recipe: Recipe
    document: dict[str, Any]
    applied: dict[str, float]
    options: dict[str, str]
    palette: dict[str, str]
    warnings: list[ValidationFinding] = field(default_factory=list)
    recipe_sha256: str = ""

    @property
    def overridden(self) -> dict[str, float]:
        """Return only sliders whose value differs from the catalog default."""
        defaults = CATALOG.defaults()
        return {
            key: value
            for key, value in self.applied.items()
            if not math.isclose(value, defaults[key], rel_tol=0.0, abs_tol=1e-12)
        }


# ---------------------------------------------------------------------------
# small numeric helpers
# ---------------------------------------------------------------------------
def _is_one(value: float) -> bool:
    return math.isclose(value, 1.0, rel_tol=0.0, abs_tol=1e-12)


def _round(value: float) -> float:
    return round(float(value), 6)


def _quat_rotate(quat: Iterable[float], vector: Iterable[float]) -> np.ndarray:
    """Rotate ``vector`` by the unit quaternion ``[x, y, z, w]``."""
    x, y, z, w = (float(value) for value in quat)
    vx, vy, vz = (float(value) for value in vector)
    tx = 2.0 * (y * vz - z * vy)
    ty = 2.0 * (z * vx - x * vz)
    tz = 2.0 * (x * vy - y * vx)
    return np.array(
        [
            vx + w * tx + (y * tz - z * ty),
            vy + w * ty + (z * tx - x * tz),
            vz + w * tz + (x * ty - y * tx),
        ],
        dtype=np.float64,
    )


def _quat_mul(left: Iterable[float], right: Iterable[float]) -> np.ndarray:
    lx, ly, lz, lw = (float(value) for value in left)
    rx, ry, rz, rw = (float(value) for value in right)
    return np.array(
        [
            lw * rx + lx * rw + ly * rz - lz * ry,
            lw * ry - lx * rz + ly * rw + lz * rx,
            lw * rz + lx * ry - ly * rx + lz * rw,
            lw * rw - lx * rx - ly * ry - lz * rz,
        ],
        dtype=np.float64,
    )


def _bones(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {bone["name"]: bone for bone in document["skeleton"]["bones"]}


def world_positions(document: dict[str, Any]) -> dict[str, np.ndarray]:
    """Return each bone's rest world position, honouring parent rotations."""
    bones = _bones(document)
    positions: dict[str, np.ndarray] = {}
    rotations: dict[str, np.ndarray] = {}

    def resolve(name: str, guard: set[str]) -> tuple[np.ndarray, np.ndarray]:
        if name in positions:
            return positions[name], rotations[name]
        if name in guard:
            raise ValueError(f"skeleton cycle at {name!r}")
        guard.add(name)
        bone = bones[name]
        rest = bone["rest"]
        local = np.asarray(rest["translation"], dtype=np.float64)
        local_rot = np.asarray(rest["rotation"], dtype=np.float64)
        parent = bone.get("parent")
        if parent and parent in bones:
            parent_pos, parent_rot = resolve(parent, guard)
            pos = parent_pos + _quat_rotate(parent_rot, local)
            rot = _quat_mul(parent_rot, local_rot)
        else:
            pos = local.copy()
            rot = local_rot.copy()
        positions[name] = pos
        rotations[name] = rot
        return pos, rot

    for name in bones:
        resolve(name, set())
    return positions


def _scale_bones(
    document: dict[str, Any],
    names: Iterable[str],
    factor: float,
    *,
    axes: tuple[int, ...] = (0, 1, 2),
) -> None:
    if _is_one(factor):
        return
    bones = _bones(document)
    for name in names:
        bone = bones.get(name)
        if bone is None:
            continue
        translation = bone["rest"]["translation"]
        for axis in axes:
            translation[axis] = _round(float(translation[axis]) * factor)


def _scale_all_bones(
    document: dict[str, Any], factor: float, *, exclude: Iterable[str] = ()
) -> None:
    """Scale every bone translation except the excluded head-internal bones.

    ``height`` grows the body and moves the head, but it must not spread the
    eyes, ears, and crown away from a skull whose radius is controlled by
    ``head_size``. Excluding the head's direct children keeps the face attached.
    """
    if _is_one(factor):
        return
    skip = set(exclude)
    for bone in document["skeleton"]["bones"]:
        if bone["name"] in skip:
            continue
        translation = bone["rest"]["translation"]
        for axis in range(3):
            translation[axis] = _round(float(translation[axis]) * factor)


def _ground(document: dict[str, Any], *, foot_reference: float) -> None:
    """Shift the root so the lowest foot keeps the base recipe's ground height."""
    positions = world_positions(document)
    feet = [position[1] for name, position in positions.items() if name.startswith("foot")]
    if not feet:
        return
    delta = foot_reference - min(feet)
    if abs(delta) < 1e-12:
        return
    root = _bones(document).get("root")
    if root is None:
        return
    root["rest"]["translation"][1] = _round(float(root["rest"]["translation"][1]) + delta)


# ---------------------------------------------------------------------------
# preset override helpers
# ---------------------------------------------------------------------------
def _preset(part: dict[str, Any], registry: PresetRegistry) -> PartPreset | None:
    name = part.get("preset")
    version = part.get("preset_version")
    if not isinstance(name, str) or not isinstance(version, str):
        return None
    return registry.get(name, version)


def _surface_default(preset: PartPreset, key: str) -> float | None:
    surface = preset.surface
    if key == "radius-start":
        radius = surface.radius
        return float(radius.start if hasattr(radius, "start") else radius[0])
    if key == "radius-end":
        radius = surface.radius
        return float(radius.end if hasattr(radius, "end") else radius[-1])
    if key == "rings":
        return float(surface.rings)
    if key == "segments":
        return float(surface.segments)
    if key == "blend":
        return float(surface.blend)
    if key == "twist":
        return float(surface.modifiers.twist)
    if key.startswith("squash-"):
        return float(surface.modifiers.squash[{"x": 0, "y": 1, "z": 2}[key[-1]]])
    if key.startswith("scale-"):
        return float(surface.modifiers.scale[{"x": 0, "y": 1, "z": 2}[key[-1]]])
    if key in {"taper-start", "taper-end"}:
        taper = surface.modifiers.taper
        if taper is None:
            return None
        return float(taper.start if key == "taper-start" else taper.end)
    if key.startswith("noise-"):
        noise = surface.modifiers.radial_noise
        if noise is None:
            return None
        return {
            "noise-amplitude": float(noise.amplitude),
            "noise-frequency": float(noise.frequency),
            "noise-seed": float(noise.seed),
        }.get(key)
    return None


def _declared_range(preset: PartPreset, key: str) -> tuple[float | None, float | None]:
    for param in preset.params:
        if param.name == key:
            return param.min, param.max
    return None, None


def _parts_for_preset(document: dict[str, Any], preset_name: str) -> list[dict[str, Any]]:
    return [part for part in document.get("parts", []) if part.get("preset") == preset_name]


def _effective(part: dict[str, Any], preset: PartPreset, key: str) -> float | None:
    overrides = part.get("overrides") or {}
    if key in overrides:
        value = overrides[key]
        return float(value) if isinstance(value, (int, float)) else None
    return _surface_default(preset, key)


def _multiply_part(
    document: dict[str, Any],
    preset_name: str,
    key: str,
    factor: float,
    *,
    registry: PresetRegistry,
    recipe_label: str,
    findings: list[ValidationFinding],
) -> None:
    """Multiply one effective override value, clamping to the preset's range."""
    if _is_one(factor):
        return
    for part in _parts_for_preset(document, preset_name):
        preset = _preset(part, registry)
        if preset is None:
            continue
        current = _effective(part, preset, key)
        if current is None:
            findings.append(
                finding(
                    "character-slider-unsupported",
                    f"Preset {preset_name!r} does not expose {key!r}, so the slider "
                    "had no effect on this part.",
                    recipe=recipe_label,
                    path=f"parts[{part.get('name')}].overrides.{key}",
                    expected="a preset parameter with that name",
                    actual=key,
                    remedy="Add the parameter to the preset or drop that slider for this base.",
                    severity="warning",
                )
            )
            continue
        value = current * factor
        low, high = _declared_range(preset, key)
        clamped = value
        if low is not None and clamped < low:
            clamped = low
        if high is not None and clamped > high:
            clamped = high
        if not math.isclose(clamped, value, rel_tol=0.0, abs_tol=1e-9):
            findings.append(
                finding(
                    "character-slider-clamped",
                    f"{key!r} on {preset_name!r} was clamped to the preset range.",
                    recipe=recipe_label,
                    path=f"parts[{part.get('name')}].overrides.{key}",
                    expected={"min": low, "max": high},
                    actual=_round(value),
                    remedy="Use a gentler slider value; presets keep hard geometry limits.",
                    severity="warning",
                )
            )
        overrides = part.setdefault("overrides", {})
        if isinstance(overrides, dict):
            overrides[key] = _round(clamped)


def _set_override(part: dict[str, Any], key: str, value: float) -> None:
    overrides = part.setdefault("overrides", {})
    if isinstance(overrides, dict):
        overrides[key] = _round(value)


# ---------------------------------------------------------------------------
# hair geometry
# ---------------------------------------------------------------------------
def _hair_bone(document: dict[str, Any]) -> str | None:
    bones = _bones(document)
    if "hair" in bones:
        return "hair"
    for name, bone in bones.items():
        if name.startswith("hair") and bone.get("parent") == "head":
            return name
    return None


def _hair_material(document: dict[str, Any]) -> str | None:
    names = {str(material.get("name")) for material in document.get("materials", [])}
    for candidate in ("hair", "brow", "skin", "face"):
        if candidate in names:
            return candidate
    return None


def _insert_after(parts: list[dict[str, Any]], anchor: str, part: dict[str, Any]) -> None:
    for index, existing in enumerate(parts):
        if existing.get("name") == anchor:
            parts.insert(index + 1, part)
            return
    parts.append(part)


def _ensure_hair_mass(
    document: dict[str, Any],
    *,
    radius: float,
) -> dict[str, Any] | None:
    hair_bone = _hair_bone(document)
    if hair_bone is None:
        return None
    parts = document.setdefault("parts", [])
    for part in parts:
        if part.get("preset") == HAIR_PRESET:
            _set_override(part, "radius-start", radius)
            return part
    part = {
        "name": "hair",
        "preset": HAIR_PRESET,
        "preset_version": "1.0.0",
        "bind": {"mass": hair_bone},
        "overrides": {"radius-start": _round(radius), "squash-x": 1.04, "squash-z": 1.04},
    }
    material = _hair_material(document)
    if material is not None:
        part["material"] = material
    _insert_after(parts, "head", part)
    return part


def _ensure_hair_tail(
    document: dict[str, Any],
    *,
    length_factor: float,
    volume: float,
    head_size: float,
) -> None:
    hair_bone = _hair_bone(document)
    if hair_bone is None:
        return
    skeleton = document["skeleton"]["bones"]
    names = {bone["name"] for bone in skeleton}
    parent = hair_bone
    for index, name in enumerate(HAIR_TAIL_BONES):
        if name not in names:
            skeleton.append(
                {
                    "name": name,
                    "parent": parent,
                    "rest": {
                        "translation": [
                            0.0,
                            _round(-0.16 * head_size),
                            _round((0.13 - index * 0.05) * head_size),
                        ],
                        "rotation": [0.0, 0.0, 0.0, 1.0],
                        "scale": [1.0, 1.0, 1.0],
                    },
                }
            )
            names.add(name)
        parent = name
    # Length changes the drop, not how far behind the back the fall sits.
    _scale_bones(document, HAIR_TAIL_BONES, length_factor, axes=(1,))
    parts = document.setdefault("parts", [])
    tail = next((part for part in parts if part.get("preset") == HAIR_TAIL_PRESET), None)
    if tail is None:
        tail = {
            "name": "hair-tail",
            "preset": HAIR_TAIL_PRESET,
            "preset_version": "1.0.0",
            "bind": {"root": hair_bone, "mid": "hair-02", "tip": "hair-03"},
            "overrides": {},
        }
        material = _hair_material(document)
        if material is not None:
            tail["material"] = material
        _insert_after(parts, "hair", tail)
    _set_override(tail, "radius-start", 0.075 * volume)
    _set_override(tail, "radius-end", 0.022 * volume)


def _apply_hair_style(
    document: dict[str, Any],
    *,
    style: str,
    volume: float,
    length: float,
    head_size: float,
    recipe_label: str,
    findings: list[ValidationFinding],
) -> None:
    parts = document.setdefault("parts", [])
    if style == "shaved":
        document["parts"] = [
            part
            for part in parts
            if part.get("preset") not in {HAIR_PRESET, HAIR_TAIL_PRESET}
        ]
        return
    if style == "inherit":
        if any(part.get("preset") == HAIR_TAIL_PRESET for part in parts):
            _ensure_hair_tail(
                document,
                length_factor=0.45 + 1.15 * length,
                volume=volume,
                head_size=head_size,
            )
        return
    radius = HAIR_STYLE_RADIUS.get(style, 0.068) * volume
    if _hair_bone(document) is None:
        findings.append(
            finding(
                "character-hair-missing",
                f"Hair style {style!r} needs a hair bone, but the base recipe has none.",
                recipe=recipe_label,
                path="skeleton.bones",
                expected="a bone named 'hair' parented to 'head'",
                actual=None,
                remedy="Choose a base with a hair rig, or add the bone to the base recipe.",
                severity="warning",
            )
        )
        return
    mass = _ensure_hair_mass(document, radius=radius)
    if style == "topknot":
        _scale_bones(document, [_hair_bone(document) or "hair"], 1.35, axes=(1,))
        if mass is not None:
            _set_override(mass, "radius-start", radius * 0.82)
    if style == "long":
        _ensure_hair_tail(
            document,
            length_factor=0.45 + 1.15 * length,
            volume=volume,
            head_size=head_size,
        )


# ---------------------------------------------------------------------------
# volumes and sockets
# ---------------------------------------------------------------------------
def _scale_hooks(
    document: dict[str, Any],
    *,
    height: float,
    body_shift: float,
    width: float,
    hand_size: float,
    foot_size: float,
    head_size: float,
) -> None:
    for volume in document.get("volumes", []):
        center = volume.get("center") or [0.0, 0.0, 0.0]
        extents = volume.get("extents") or [0.0, 0.0, 0.0]
        bone = volume.get("bone")
        if bone:
            scale = head_size if bone == "head" else 1.0
            volume["extents"] = [_round(float(value) * scale) for value in extents]
            continue
        volume["center"] = [
            _round(float(center[0])),
            _round(float(center[1]) * height + body_shift),
            _round(float(center[2]) * height),
        ]
        volume["extents"] = [
            _round(float(extents[0]) * width),
            _round(float(extents[1]) * height),
            _round(float(extents[2]) * width),
        ]

    for socket in document.get("sockets", []):
        offset = socket.get("offset") or [0.0, 0.0, 0.0]
        bone = str(socket.get("bone", ""))
        if "hand" in bone:
            scale = hand_size
        elif "foot" in bone:
            scale = foot_size
        else:
            scale = height
        socket["offset"] = [_round(float(value) * scale) for value in offset]


# ---------------------------------------------------------------------------
# validation of the character's own vocabulary
# ---------------------------------------------------------------------------
def _effective_values(
    character: CharacterDocument,
    *,
    recipe_label: str,
    findings: list[ValidationFinding],
) -> dict[str, float]:
    values = CATALOG.defaults()
    for slider_id, raw in sorted(character.sliders.items()):
        slider = CATALOG.slider(slider_id)
        if slider is None:
            findings.append(
                finding(
                    "character-unknown-slider",
                    f"Slider {slider_id!r} is not in the character catalog.",
                    recipe=recipe_label,
                    path=f"sliders.{slider_id}",
                    expected="one of: " + ", ".join(sorted(CATALOG.defaults())),
                    actual=slider_id,
                    remedy="Run `beastforge character schema` for the closed slider list.",
                )
            )
            continue
        if not isinstance(raw, (int, float)) or isinstance(raw, bool) or not math.isfinite(
            float(raw)
        ):
            findings.append(
                finding(
                    "character-slider-type",
                    f"Slider {slider_id!r} must be a finite number.",
                    recipe=recipe_label,
                    path=f"sliders.{slider_id}",
                    expected="a finite number",
                    actual=raw,
                    remedy="Pass a numeric value inside the declared range.",
                )
            )
            continue
        value = float(raw)
        if value < slider.minimum - 1e-9 or value > slider.maximum + 1e-9:
            findings.append(
                finding(
                    "character-slider-range",
                    f"Slider {slider_id!r} value {value} is outside "
                    f"[{slider.minimum}, {slider.maximum}].",
                    recipe=recipe_label,
                    path=f"sliders.{slider_id}",
                    expected={"min": slider.minimum, "max": slider.maximum},
                    actual=value,
                    remedy="Choose a value inside the declared range.",
                )
            )
            continue
        values[slider_id] = value
    return values


def _effective_options(
    character: CharacterDocument,
    *,
    recipe_label: str,
    findings: list[ValidationFinding],
) -> dict[str, str]:
    values = CATALOG.option_defaults()
    for option_id, raw in sorted(character.options.items()):
        option = CATALOG.option(option_id)
        if option is None:
            findings.append(
                finding(
                    "character-unknown-option",
                    f"Option {option_id!r} is not in the character catalog.",
                    recipe=recipe_label,
                    path=f"options.{option_id}",
                    expected="one of: " + ", ".join(sorted(CATALOG.option_defaults())),
                    actual=option_id,
                    remedy="Run `beastforge character schema` for the closed option list.",
                )
            )
            continue
        if raw not in option.values:
            findings.append(
                finding(
                    "character-option-invalid",
                    f"Option {option_id!r} value {raw!r} is not supported.",
                    recipe=recipe_label,
                    path=f"options.{option_id}",
                    expected=list(option.values),
                    actual=raw,
                    remedy="Use one of the published values.",
                )
            )
            continue
        values[option_id] = raw
    return values


def _apply_seed(
    document: dict[str, Any],
    seed: int | None,
    *,
    recipe_label: str,
    findings: list[ValidationFinding],
) -> None:
    if seed is None:
        return
    for param in document.get("params", []):
        if param.get("name") != "seed":
            continue
        low, high = param.get("min"), param.get("max")
        value = seed
        if isinstance(low, (int, float)) and value < low:
            value = int(low)
        if isinstance(high, (int, float)) and value > high:
            value = int(high)
        if value != seed:
            findings.append(
                finding(
                    "character-seed-clamped",
                    f"Seed {seed} was clamped to the recipe's declared range.",
                    recipe=recipe_label,
                    path="seed",
                    expected={"min": low, "max": high},
                    actual=seed,
                    remedy="Choose a seed inside the base recipe's parameter range.",
                    severity="warning",
                )
            )
        param["default"] = int(value)
        return
    findings.append(
        finding(
            "character-seed-unsupported",
            "The base recipe declares no 'seed' parameter, so the seed was ignored.",
            recipe=recipe_label,
            path="seed",
            expected="a parameter named 'seed'",
            actual=seed,
            remedy="Choose a base whose recipe declares a seed parameter.",
            severity="warning",
        )
    )


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------
def compile_character(
    character: CharacterDocument,
    base: Recipe,
    base_document: dict[str, Any],
    *,
    registry: PresetRegistry,
    tool_version: str = __version__,
    recipe_label: str = "",
) -> CompileOutcome:
    """Project ``character`` onto ``base_document`` and return a validated recipe.

    Raises :class:`RecipeParseError` when the document contains an error finding
    (unknown slider, out-of-range value, unsupported option). Warnings — a
    clamped range, a texture without a colour knob — ride on the outcome.
    """
    label = recipe_label or f"characters/{character.name}.character.yaml"
    findings: list[ValidationFinding] = []
    values = _effective_values(character, recipe_label=label, findings=findings)
    options = _effective_options(character, recipe_label=label, findings=findings)
    errors = [item for item in findings if item.severity == "error"]
    if errors:
        raise RecipeParseError(errors)

    document = copy.deepcopy(base_document)
    positions_before = world_positions(document)
    foot_reference = min(
        (position[1] for name, position in positions_before.items() if name.startswith("foot")),
        default=0.0,
    )
    hips_before = float(positions_before.get("hips", np.zeros(3))[1])

    meta = document["meta"]
    meta["name"] = character.name
    meta["description"] = character.description or (
        f"A {base.meta.category} derived from {base.meta.name}."
    )
    meta["category"] = base.meta.category
    meta["version"] = character.version
    meta["author"] = "character-studio"
    meta["tested_with"] = tool_version
    base_tags = [tag for tag in base.meta.tags if tag != "character"]
    extra_tags: list[str] = []
    seen_tags = set(base_tags)
    for raw_tag in character.tags:
        tag = str(raw_tag).strip().lower()
        if not tag:
            findings.append(
                finding(
                    "character-tag-invalid",
                    "An empty tag was dropped.",
                    recipe=label,
                    path="tags",
                    expected="a non-empty lowercase token",
                    actual=raw_tag,
                    remedy="Remove the empty tag or give it a name.",
                    severity="warning",
                )
            )
            continue
        if tag in seen_tags:
            continue
        seen_tags.add(tag)
        extra_tags.append(tag)
    meta["tags"] = [*base_tags, *extra_tags, "character"]

    height = values["height"]
    head_size = values["head_size"]

    # -- skeleton proportions ------------------------------------------------
    _scale_all_bones(
        document,
        height,
        exclude=(*HEAD_CHILD_BONES, *HAIR_TAIL_BONES),
    )
    leg = values["leg_length"]
    _scale_bones(document, ("thigh-l", "thigh-r"), leg, axes=(1,))
    _scale_bones(document, ("shin-l", "shin-r", "foot-l", "foot-r"), leg)
    _scale_bones(document, ("forearm-l", "forearm-r", "hand-l", "hand-r"), values["arm_length"])
    _scale_bones(document, ("neck",), values["neck_length"], axes=(1,))
    _scale_bones(
        document,
        ("clavicle-l", "clavicle-r", "upper-arm-l", "upper-arm-r"),
        values["shoulders"],
        axes=(0,),
    )
    _scale_bones(document, ("thigh-l", "thigh-r"), values["hips"], axes=(0,))
    _scale_bones(document, HEAD_CHILD_BONES, head_size)
    _scale_bones(
        document,
        ("eye-l", "eye-r", "brow-l", "brow-r"),
        values["eye_spacing"],
        axes=(0,),
    )

    # -- part shape ----------------------------------------------------------
    build = values["build"]
    shoulder_width = 1.0 + (values["shoulders"] - 1.0) * 0.8
    multipliers = {
        ("humanoid-torso", "squash-x"): build * values["chest"] * shoulder_width,
        ("humanoid-torso", "squash-z"): build * values["belly"],
        ("humanoid-torso", "radius-start"): 1.0 + (values["belly"] - 1.0) * 0.5,
        ("humanoid-neck", "radius-start"): build,
        ("humanoid-neck", "radius-end"): build,
        ("humanoid-arm", "radius-start"): build,
        ("humanoid-arm", "radius-end"): build,
        ("humanoid-leg", "radius-start"): build * (1.0 + (values["hips"] - 1.0) * 0.5),
        ("humanoid-leg", "radius-end"): build,
        ("humanoid-fist", "radius-start"): values["hand_size"],
        ("humanoid-foot", "radius-start"): values["foot_size"],
        ("humanoid-foot", "squash-x"): values["foot_size"],
        ("humanoid-head", "radius-start"): head_size,
        ("humanoid-head", "radius-end"): head_size,
        ("humanoid-head", "scale-x"): values["jaw_width"],
        ("humanoid-eye", "radius-start"): values["eye_size"] * head_size,
        ("humanoid-brow", "radius-start"): values["brow_size"] * head_size,
        ("humanoid-nose", "radius-start"): values["nose_size"] * head_size,
        ("humanoid-nose", "squash-x"): values["nose_width"],
        ("humanoid-mouth", "radius-start"): values["mouth_size"] * head_size,
        ("humanoid-mouth", "squash-x"): values["mouth_size"],
        ("humanoid-ear", "radius-start"): values["ear_size"] * head_size,
        ("humanoid-hair", "radius-start"): values["hair_volume"],
        ("humanoid-hair", "squash-x"): values["hair_volume"],
        ("humanoid-hair", "squash-z"): values["hair_volume"],
    }
    for (preset_name, key), factor in multipliers.items():
        _multiply_part(
            document,
            preset_name,
            key,
            factor,
            registry=registry,
            recipe_label=label,
            findings=findings,
        )

    # -- hair ----------------------------------------------------------------
    _apply_hair_style(
        document,
        style=options["hair_style"],
        volume=values["hair_volume"],
        length=values["hair_length"],
        head_size=head_size,
        recipe_label=label,
        findings=findings,
    )

    # -- ground the rig, then move the absolute hooks with it ----------------
    _ground(document, foot_reference=foot_reference)
    positions_after = world_positions(document)
    hips_after = float(positions_after.get("hips", np.zeros(3))[1])
    body_shift = hips_after - hips_before
    _scale_hooks(
        document,
        height=height,
        body_shift=body_shift,
        width=build,
        hand_size=values["hand_size"],
        foot_size=values["foot_size"],
        head_size=head_size,
    )

    # -- palette and seed ----------------------------------------------------
    findings.extend(apply_palette(document, character.palette, recipe_label=label))
    _apply_seed(document, character.seed, recipe_label=label, findings=findings)

    errors = [item for item in findings if item.severity == "error"]
    if errors:
        raise RecipeParseError(errors)
    recipe = parse_recipe(document, recipe_label=label)
    from beastforge.rng import build_digest, recipe_digest

    digest = (
        build_digest(document, registry.documents_for(recipe.parts))
        if recipe.parts
        else recipe_digest(document)
    )

    return CompileOutcome(
        recipe=recipe,
        document=document,
        applied=values,
        options=options,
        palette=dict(character.palette),
        warnings=[item for item in findings if item.severity == "warning"],
        recipe_sha256=digest,
    )


__all__ = [
    "CompileOutcome",
    "HAIR_STYLES",
    "PART_MULTIPLIERS",
    "compile_character",
    "world_positions",
]
