"""Prop recipes are first-class library assets: inert data, gated, and closed."""

from __future__ import annotations

import json

import jsonschema
import yaml

from beastforge.config import find_library_root, find_texforge_library
from beastforge.model.loader import load_recipe
from beastforge.parts.registry import PresetRegistry
from beastforge.parts.resolve import resolve_parts
from beastforge.pipeline import build_mesh
from beastforge.rig.skeleton import build_skeleton
from beastforge.validation.gate import error_findings, run_gate


def _prop_paths(repo_root):
    legacy = sorted((repo_root / "library/props").glob("*.yaml"))
    versioned = sorted((repo_root / "library/objects").glob("*/*.yaml"))
    return legacy + versioned


def test_props_ship(repo_root) -> None:
    names = {
        path.parent.name if path.parent.parent.name == "objects" else path.stem
        for path in _prop_paths(repo_root)
    }
    assert names >= {"wooden-crate", "riot-rod", "wheel", "cart"}


def test_every_prop_validates_clean(repo_root, settings) -> None:
    texforge_root = find_texforge_library(settings, library_root=find_library_root(settings))
    registry = PresetRegistry.from_library_root(repo_root / "library", cwd=repo_root)
    for path in _prop_paths(repo_root):
        versioned = path.parent.parent.name == "objects"
        label = str(path.relative_to(repo_root))
        recipe, document = load_recipe(path, recipe_label=label)
        resolution = resolve_parts(recipe, registry, recipe_label=label)
        findings = run_gate(
            recipe,
            recipe_label=label,
            file_stem=None if versioned else path.stem,
            document=document,
            settings=settings,
            texforge_root=texforge_root,
            resolved_parts=resolution.parts,
        )
        assert not error_findings(findings), [item.model_dump() for item in findings]
        if recipe.meta.category != "prop":
            # ``library/objects/`` also hosts non-prop objects (e.g. mech-drone);
            # the prop-specific shape checks below only apply to props.
            continue
        assert recipe.boxes
        mesh = build_mesh(recipe, build_skeleton(recipe.skeleton), "test-seed")
        assert [surface.name for surface in mesh.surfaces] == [
            box.name for box in recipe.boxes
        ]


def test_prop_recipe_matches_published_schema(repo_root) -> None:
    schema = json.loads(
        (
            repo_root
            / "specs/001-procedural-creature-generator/contracts/schema/recipe.schema.json"
        ).read_text(encoding="utf-8")
    )
    for path in _prop_paths(repo_root):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        jsonschema.validate(document, schema)


def test_prop_manifest_matches_published_schema(repo_root, settings, tmp_path) -> None:
    from beastforge.render import render

    outcome = render("wooden-crate", settings=settings, out_dir=str(tmp_path), force=True)
    assert outcome.manifest_text is not None
    payload = json.loads(outcome.manifest_text)
    assert payload["creature"]["category"] == "prop"
    schema = json.loads(
        (
            repo_root
            / "specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json"
        ).read_text(encoding="utf-8")
    )
    jsonschema.validate(payload, schema)
