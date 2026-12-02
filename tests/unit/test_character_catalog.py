"""The character slider catalog is closed, ordered, and self-consistent."""

from __future__ import annotations

from beastforge.character.catalog import (
    CATALOG,
    GROUP_ORDER,
    OPTIONS,
    PALETTE_ROLES,
    SLIDERS,
    catalog_document,
)


def test_slider_ids_are_unique_and_neutral() -> None:
    ids = [slider.id for slider in SLIDERS]
    assert len(ids) == len(set(ids))
    for slider in SLIDERS:
        assert slider.minimum < slider.maximum
        assert slider.minimum <= slider.default <= slider.maximum
        assert slider.step > 0
        assert slider.unit in {"ratio", "count", "m", "deg", "s"}


def test_every_slider_belongs_to_a_known_group() -> None:
    for slider in SLIDERS:
        assert slider.group in GROUP_ORDER
    grouped = [item["id"] for group in CATALOG.groups() for item in group["sliders"]]
    assert sorted(grouped) == sorted(slider.id for slider in SLIDERS)


def test_options_are_closed_enums() -> None:
    for option in OPTIONS:
        assert option.default in option.values
        assert len(set(option.values)) == len(option.values)


def test_palette_roles_are_unique() -> None:
    ids = [role.id for role in PALETTE_ROLES]
    assert len(ids) == len(set(ids))


def test_catalog_document_shape() -> None:
    document = catalog_document(bases=[{"name": "fighter"}])
    assert document["schema_version"] == "1"
    assert len(document["sliders"]) == len(SLIDERS)
    assert len(document["groups"]) == len(GROUP_ORDER)
    assert document["bases"] == [{"name": "fighter"}]
    first = document["sliders"][0]
    assert {"id", "min", "max", "default", "step", "unit", "description"} <= set(first)
