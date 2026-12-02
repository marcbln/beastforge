"""Palette role resolution and texture-aware material patching."""

from __future__ import annotations

from beastforge.character.palette import (
    apply_palette,
    darken,
    lighten,
    palette_roles_for_materials,
    role_for_material,
    slot_color,
)


def test_role_aliases_and_tokens() -> None:
    assert role_for_material("skin") == "skin"
    assert role_for_material("face") == "face"
    assert role_for_material("fist-wrap") == "cloth"
    assert role_for_material("left-boot") == "leather"
    assert role_for_material("horn") == "horn"
    assert role_for_material("mystery") is None


def test_shade_helpers_are_deterministic() -> None:
    assert lighten("#000000", 0.5) == "#808080"
    assert darken("#ffffff", 0.5) == "#808080"
    assert slot_color("#804020", "base") == "#804020"
    assert slot_color("#804020", "light") != "#804020"


def _materials() -> list[dict]:
    return [
        {
            "name": "skin",
            "texture": "clouds",
            "params": {"sky-color": "#111111", "cloud-color": "#222222", "seed": 1},
        },
        {
            "name": "cloth",
            "texture": "denim",
            "params": {"indigo": "#333333", "highlight": "#444444", "seed": 2},
        },
        {"name": "horn", "texture": "marble-veined", "params": {"body-color": "#555555"}},
        {"name": "belt", "texture": "granite", "params": {"scale": 6}},
    ]


def test_palette_roles_report_current_colour() -> None:
    roles = palette_roles_for_materials(_materials())
    ids = [role["id"] for role in roles]
    assert ids == ["cloth", "horn", "skin"]
    skin = next(role for role in roles if role["id"] == "skin")
    assert skin["current"] == "#111111"


def test_apply_palette_patches_matching_textures() -> None:
    document = {"materials": _materials()}
    findings = apply_palette(
        document, {"skin": "#abcdef", "cloth": "#123456"}, recipe_label="test"
    )
    assert findings == []
    skin = document["materials"][0]
    assert skin["params"]["sky-color"] == "#abcdef"
    assert skin["params"]["seed"] == 1
    cloth = document["materials"][1]
    assert cloth["params"]["indigo"] == "#123456"
    assert document["materials"][3]["params"] == {"scale": 6}


def test_apply_palette_warns_on_unmapped_and_unsupported() -> None:
    findings = apply_palette(
        {"materials": _materials()},
        {"leather": "#ffffff", "mystery": "#000000"},
        recipe_label="test",
    )
    codes = {finding.code for finding in findings}
    assert "character-palette-unsupported" in codes
    assert "character-palette-unknown" in codes
    assert all(finding.severity == "warning" for finding in findings)


def test_apply_palette_rejects_bad_hex() -> None:
    findings = apply_palette({"materials": _materials()}, {"skin": "red"}, recipe_label="test")
    assert any(finding.code == "character-palette-invalid" for finding in findings)
    assert any(finding.severity == "error" for finding in findings)
