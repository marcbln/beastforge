"""Ordered sub-object matching: missing, extra, duplicate and reordered."""

from __future__ import annotations

from beastforge.model.recipe import Recipe
from beastforge.validation.objects import check_subobjects, subobject_detail
from tests.fixtures.objects import base_document


def _recipe(subobjects: list[str]) -> Recipe:
    return Recipe.model_validate(base_document("thing", subobjects=subobjects))


def test_exact_match_is_silent() -> None:
    assert subobject_detail(["a", "b"], ["a", "b"]) is None
    assert check_subobjects(_recipe(["a", "b"]), recipe_label="x", built_names=["a", "b"]) == []


def test_missing_built_primitive() -> None:
    detail = subobject_detail(["a"], ["a", "b"])
    assert detail is not None
    assert detail["kind"] == "missing"
    assert detail["missing"] == ["b"]


def test_extra_declared_entry() -> None:
    detail = subobject_detail(["a", "b"], ["a"])
    assert detail is not None
    assert detail["kind"] == "extra"
    assert detail["extra"] == ["b"]


def test_duplicate_declared_entry() -> None:
    detail = subobject_detail(["a", "a"], ["a"])
    assert detail is not None
    assert detail["kind"] == "duplicate"
    assert detail["duplicates"] == ["a"]


def test_reordered_entries() -> None:
    detail = subobject_detail(["b", "a"], ["a", "b"])
    assert detail is not None
    assert detail["kind"] == "reordered"
    assert detail["reordered"] == ["b", "a"]


def test_finding_carries_kind_and_detail() -> None:
    findings = check_subobjects(_recipe(["a", "b"]), recipe_label="x", built_names=["a", "c"])
    assert len(findings) == 1
    finding = findings[0]
    assert finding.code == "subobject-mismatch"
    assert finding.actual["kind"] in {"missing", "extra"}
    assert set(finding.actual) == {"kind", "missing", "extra", "duplicates", "reordered"}
