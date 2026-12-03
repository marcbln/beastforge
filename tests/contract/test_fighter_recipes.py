"""Fighter recipes are first-class library assets: they parse and pass the gate."""

from __future__ import annotations

import json

import jsonschema
import yaml

from beastforge.anim.registry import GENERATOR_NAMES
from beastforge.config import find_library_root, find_texforge_library
from beastforge.model.loader import load_recipe
from beastforge.parts.registry import PresetRegistry
from beastforge.parts.resolve import resolve_parts
from beastforge.validation.gate import error_findings, run_gate


def _fighter_paths(repo_root):
    root = repo_root / "library/fighters"
    return sorted(root.glob("*.yaml"))


def test_three_fighters_ship(repo_root) -> None:
    paths = _fighter_paths(repo_root)
    assert len(paths) >= 3
    assert {path.stem for path in paths} >= {
        "bare-knuckle-pilgrim",
        "mountain-grappler",
        "horn-kin-brute",
    }


def test_every_fighter_validates_clean(repo_root, settings) -> None:
    texforge_root = find_texforge_library(settings, library_root=find_library_root(settings))
    for path in _fighter_paths(repo_root):
        label = str(path.relative_to(repo_root))
        recipe, document = load_recipe(path, recipe_label=label)
        registry = PresetRegistry.from_library_root(repo_root / "library", cwd=repo_root)
        resolution = resolve_parts(recipe, registry, recipe_label=label)
        assert not resolution.findings, [finding.message for finding in resolution.findings]
        findings = run_gate(
            recipe,
            recipe_label=label,
            file_stem=path.stem,
            document=document,
            settings=settings,
            texforge_root=texforge_root,
            resolved_parts=resolution.parts,
        )
        assert not error_findings(findings), [item.model_dump() for item in findings]
        assert recipe.meta.category == "fighter"


def test_every_fighter_is_a_full_moveset(repo_root) -> None:
    for path in _fighter_paths(repo_root):
        recipe, _document = load_recipe(path, recipe_label=path.stem)
        names = {clip.name for clip in recipe.clips}
        assert names >= {"idle", "locomotion", "attack", "hurt", "death", "stance", "rod"}
        attack = next(clip for clip in recipe.clips if clip.name == "attack")
        assert "impact" in {event.name for event in attack.events}
        rod = next(clip for clip in recipe.clips if clip.name == "rod")
        assert rod.generator == "strike"
        assert rod.params.get("side") == "right"
        assert "impact" in {event.name for event in rod.events}
        assert attack.generator in GENERATOR_NAMES
        stance = next(clip for clip in recipe.clips if clip.name == "stance")
        assert stance.generator == "pose-track"
        assert stance.loop is True


def test_fighters_share_the_biped_joint_vocabulary(repo_root) -> None:
    expected = {
        "root",
        "hips",
        "spine-01",
        "spine-02",
        "chest",
        "neck",
        "head",
        "upper-arm-l",
        "forearm-l",
        "hand-l",
        "upper-arm-r",
        "forearm-r",
        "hand-r",
        "thigh-l",
        "shin-l",
        "foot-l",
        "thigh-r",
        "shin-r",
        "foot-r",
    }
    for path in _fighter_paths(repo_root):
        recipe, _document = load_recipe(path, recipe_label=path.stem)
        names = {bone.name for bone in recipe.skeleton.bones}
        missing = expected - names
        assert not missing, f"{path.stem} is missing {sorted(missing)}"


def test_fighter_recipe_matches_published_schema(repo_root) -> None:
    schema = json.loads(
        (
            repo_root
            / "specs/001-procedural-creature-generator/contracts/schema/recipe.schema.json"
        ).read_text(encoding="utf-8")
    )
    for path in _fighter_paths(repo_root):
        document = yaml.safe_load(path.read_text(encoding="utf-8"))
        jsonschema.validate(document, schema)
