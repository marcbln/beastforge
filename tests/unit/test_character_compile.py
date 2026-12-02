"""Compilation is deterministic, neutral-safe, and projects every slider."""

from __future__ import annotations

import copy

import numpy as np
import pytest

from beastforge.character.compile import compile_character, world_positions
from beastforge.character.model import CharacterDocument
from beastforge.character.store import CharacterStore
from beastforge.model.loader import RecipeParseError
from tests.conftest import ROOT


@pytest.fixture(scope="module")
def store() -> CharacterStore:
    return CharacterStore(ROOT / "library")


def _document(**kwargs) -> CharacterDocument:
    base = {
        "name": "unit-subject",
        "base": "bare-knuckle-pilgrim",
        "description": "unit test",
        "sliders": {},
        "options": {},
        "palette": {},
    }
    base.update(kwargs)
    return CharacterDocument.model_validate(base)


def _compile(store: CharacterStore, document: CharacterDocument):
    base, base_document = store.load_base(document.base)
    return compile_character(
        document, base, base_document, registry=store.registry, recipe_label="unit"
    )


def test_neutral_character_is_an_identity_projection(store: CharacterStore) -> None:
    base, base_document = store.load_base("bare-knuckle-pilgrim")
    outcome = _compile(store, _document())
    expected = copy.deepcopy(base_document)
    expected["meta"] = outcome.document["meta"]
    assert outcome.document == expected
    assert outcome.recipe.meta.name == "unit-subject"
    assert "character" in outcome.recipe.meta.tags
    assert outcome.overridden == {}


def test_compilation_is_deterministic(store: CharacterStore) -> None:
    document = _document(sliders={"height": 1.07, "build": 1.12})
    first = _compile(store, document)
    second = _compile(store, document)
    assert first.recipe_sha256 == second.recipe_sha256
    assert first.document == second.document


def test_height_lifts_the_body_and_keeps_feet_planted(store: CharacterStore) -> None:
    base, base_document = store.load_base("bare-knuckle-pilgrim")
    before = world_positions(base_document)
    outcome = _compile(store, _document(sliders={"height": 1.1}))
    after = world_positions(outcome.document)
    assert after["head"][1] > before["head"][1]
    assert after["hips"][1] > before["hips"][1]
    assert after["foot-l"][1] == pytest.approx(before["foot-l"][1], abs=1e-6)
    # The head's internal proportions are head_size's job, not height's.
    assert np.allclose(after["eye-l"] - after["head"], before["eye-l"] - before["head"])
    assert np.allclose(after["ear-l"] - after["head"], before["ear-l"] - before["head"])


def test_limb_length_scales_the_matching_chain(store: CharacterStore) -> None:
    base, base_document = store.load_base("bare-knuckle-pilgrim")
    before = world_positions(base_document)
    outcome = _compile(store, _document(sliders={"leg_length": 1.15, "arm_length": 1.15}))
    after = world_positions(outcome.document)
    # Longer legs under planted feet lift the pelvis.
    assert after["hips"][1] > before["hips"][1] + 0.05
    assert after["foot-l"][1] == pytest.approx(before["foot-l"][1], abs=1e-6)
    # A longer arm hangs further below the shoulder.
    before_arm = before["upper-arm-l"][1] - before["hand-l"][1]
    after_arm = after["upper-arm-l"][1] - after["hand-l"][1]
    assert after_arm > before_arm + 0.05


def test_build_scales_part_overrides(store: CharacterStore) -> None:
    outcome = _compile(store, _document(sliders={"build": 1.2, "chest": 1.1}))
    parts = {part["name"]: part for part in outcome.document["parts"]}
    assert parts["torso"]["overrides"]["squash-x"] == pytest.approx(1.2 * 1.2 * 1.1)
    assert parts["arm-l"]["overrides"]["radius-start"] == pytest.approx(0.036 * 1.2)
    assert parts["arm-l"]["overrides"]["radius-end"] == pytest.approx(0.038 * 1.2)
    assert parts["leg-l"]["overrides"]["radius-end"] == pytest.approx(0.041 * 1.2)


def test_face_sliders_touch_face_parts(store: CharacterStore) -> None:
    outcome = _compile(
        store,
        _document(sliders={"eye_size": 1.4, "nose_width": 1.3, "jaw_width": 1.2}),
    )
    parts = {part["name"]: part for part in outcome.document["parts"]}
    assert "radius-start" in parts["eye-l"]["overrides"]
    assert parts["nose"]["overrides"]["squash-x"] == pytest.approx(0.62 * 1.3)
    assert parts["head"]["overrides"]["scale-x"] > 1.0


def test_long_hair_adds_the_tail_rig(store: CharacterStore) -> None:
    outcome = _compile(
        store,
        _document(
            options={"hair_style": "long"},
            sliders={"hair_length": 1.0, "hair_volume": 1.2},
        ),
    )
    names = {bone["name"] for bone in outcome.document["skeleton"]["bones"]}
    assert {"hair-02", "hair-03"} <= names
    presets = {part["preset"] for part in outcome.document["parts"]}
    assert {"humanoid-hair", "humanoid-hair-tail"} <= presets
    tail = next(
        part
        for part in outcome.document["parts"]
        if part["preset"] == "humanoid-hair-tail"
    )
    assert tail["bind"] == {"root": "hair", "mid": "hair-02", "tip": "hair-03"}


def test_shaved_removes_hair_parts(store: CharacterStore) -> None:
    outcome = _compile(
        store,
        _document(base="mountain-grappler", options={"hair_style": "shaved"}),
    )
    presets = {part["preset"] for part in outcome.document["parts"]}
    assert "humanoid-hair" not in presets


def test_palette_patches_materials(store: CharacterStore) -> None:
    outcome = _compile(store, _document(palette={"cloth": "#123456", "skin": "#abcdef"}))
    materials = {material["name"]: material for material in outcome.document["materials"]}
    assert materials["cloth"]["params"]["indigo"] == "#123456"
    assert materials["wrap"]["params"]["indigo"] == "#123456"
    assert materials["skin"]["params"]["sky-color"] == "#abcdef"


def test_seed_overrides_the_declared_default(store: CharacterStore) -> None:
    outcome = _compile(store, _document(seed=4242))
    seed = next(param for param in outcome.document["params"] if param["name"] == "seed")
    assert seed["default"] == 4242


def test_unknown_slider_is_a_compile_error(store: CharacterStore) -> None:
    with pytest.raises(RecipeParseError) as caught:
        _compile(store, _document(sliders={"widht": 1.1}))
    assert caught.value.findings[0].code == "character-unknown-slider"


def test_out_of_range_slider_is_a_compile_error(store: CharacterStore) -> None:
    with pytest.raises(RecipeParseError) as caught:
        _compile(store, _document(sliders={"height": 4.0}))
    assert caught.value.findings[0].code == "character-slider-range"


def test_invalid_option_is_a_compile_error(store: CharacterStore) -> None:
    with pytest.raises(RecipeParseError) as caught:
        _compile(store, _document(options={"hair_style": "mohawk"}))
    assert caught.value.findings[0].code == "character-option-invalid"


def test_tags_are_normalised_and_deduplicated(store: CharacterStore) -> None:
    outcome = _compile(store, _document(tags=["Player", "player", "player"]))
    tags = outcome.recipe.meta.tags
    assert tags.count("player") == 1
    assert "character" in tags
    assert all(tag == tag.lower() for tag in tags)
    assert len(tags) == len(set(tags))
    assert outcome.warnings == []
