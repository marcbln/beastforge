"""Interface defect corpus: stable codes and no partial output."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from beastforge.model.loader import parse_recipe
from beastforge.render import render
from beastforge.validation.gate import ValidationFailed, run_gate
from tests.fixtures.objects import base_document


def _codes(document: dict) -> list[str]:
    recipe = parse_recipe(document, recipe_label="thing.yaml")
    findings = run_gate(recipe, recipe_label="thing.yaml", document=document)
    return [finding.code for finding in findings]


@pytest.mark.parametrize(
    "mutate, expected",
    [
        (lambda d: d["object"].__setitem__("up", "Z"), "object-orientation-unsupported"),
        (lambda d: d["object"].__setitem__("unit", "cm"), "object-unit-unsupported"),
        (
            lambda d: d["object"].__setitem__("origin", [9.0, 9.0, 9.0]),
            "object-origin-outside-bounds",
        ),
        (
            lambda d: d["object"].__setitem__(
                "bounds", {"min": [-9.0, -9.0, -9.0], "max": [9.0, 9.0, 9.0]}
            ),
            "object-bounds-mismatch",
        ),
        (
            lambda d: d["object"].__setitem__(
                "bounds", {"min": [1.0, 1.0, 1.0], "max": [-1.0, -1.0, -1.0]}
            ),
            "object-bounds-invalid",
        ),
    ],
)
def test_interface_defects(mutate, expected: str) -> None:
    document = base_document("thing")
    mutate(document)
    assert expected in _codes(document)


def test_strict_promotes_undeclared() -> None:
    document = base_document("thing")
    document.pop("object")
    recipe = parse_recipe(document, recipe_label="thing.yaml")
    findings = run_gate(recipe, recipe_label="thing.yaml", document=document, strict=True)
    undeclared = [item for item in findings if item.code == "object-interface-undeclared"]
    assert undeclared and undeclared[0].severity == "error"


def test_render_writes_nothing_on_an_interface_error(settings, tmp_path: Path) -> None:
    document = base_document("thing")
    document["object"]["up"] = "Z"
    source = tmp_path / "thing.yaml"
    source.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    out = tmp_path / "out"
    with pytest.raises(ValidationFailed) as exc:
        render(str(source), settings=settings, out_dir=str(out), force=True)
    assert exc.value.code == "object-orientation-unsupported"
    assert not (out / "thing.glb").exists()
