"""Object grammar: optional blocks, unknown keys, and migration warnings."""

from __future__ import annotations

from beastforge.config import Settings
from beastforge.model.loader import RecipeParseError, parse_recipe
from beastforge.validation.gate import error_findings, run_gate
from beastforge.validation.runner import validate_library
from tests.fixtures.objects import base_document


def test_object_and_instances_are_optional() -> None:
    document = base_document("plain")
    document.pop("object")
    recipe = parse_recipe(document, recipe_label="plain.yaml")
    assert recipe.object is None
    assert recipe.instances == []


def test_unknown_keys_inside_object_are_rejected() -> None:
    document = base_document("thing")
    document["object"]["mystery"] = 1
    try:
        parse_recipe(document, recipe_label="thing.yaml")
    except RecipeParseError as exc:
        assert exc.findings[0].code == "recipe-unknown-field"
    else:  # pragma: no cover - defensive
        raise AssertionError("unknown object key was accepted")


def test_unknown_keys_inside_instance_are_rejected() -> None:
    document = base_document(
        "parent",
        instances=[{"name": "child", "object": "child@1.0.0", "mystery": 1}],
    )
    try:
        parse_recipe(document, recipe_label="parent.yaml")
    except RecipeParseError as exc:
        assert exc.findings[0].code == "recipe-unknown-field"
    else:  # pragma: no cover - defensive
        raise AssertionError("unknown instance key was accepted")


def test_legacy_recipe_warns_not_fails() -> None:
    document = base_document("legacy")
    document.pop("object")
    recipe = parse_recipe(document, recipe_label="legacy.yaml")
    findings = run_gate(recipe, recipe_label="legacy.yaml", document=document)
    codes = [finding.code for finding in findings]
    assert codes.count("object-interface-undeclared") == 1
    assert error_findings(findings) == []
    assert findings[0].severity == "warning"


def test_the_whole_library_still_validates(settings: Settings) -> None:
    outcome = validate_library(settings)
    assert outcome.valid
    assert outcome.errors == 0
