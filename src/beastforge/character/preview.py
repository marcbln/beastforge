"""Live character preview: compile + render into a content-addressed cache.

The studio edits a character document that has not been saved yet, so it cannot
rely on a recipe file in ``library/``. This module writes the compiled recipe to
a short-lived staging directory, runs the normal :func:`beastforge.render.render`
pipeline (same gate, same textures, same GLB), and installs the pair under
``<cache>/character-studio/<key>/`` with one atomic rename.

The cache key is derived from the character name and the compiled recipe digest,
so dragging a slider back to a previous value is an instant hit.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from beastforge import __version__
from beastforge.character.compile import CompileOutcome
from beastforge.character.model import CharacterDocument
from beastforge.character.store import CharacterStore
from beastforge.character.texture_cache import TextureCache
from beastforge.config import Settings
from beastforge.model.errors import IOFailure
from beastforge.render import render
from beastforge.utils.canonical import canonical_json, sha256_text

CACHE_SUBDIR = "character-studio"
META_NAME = "meta.json"
TEMP_PREFIX = ".preview-"


@dataclass
class PreviewArtifacts:
    """The files and facts one preview produced."""

    key: str
    name: str
    directory: Path
    glb_path: Path
    manifest_path: Path
    recipe_path: Path
    recipe_sha256: str
    manifest: dict[str, Any]
    outcome: CompileOutcome | None = None
    warnings: list[dict[str, Any]] = field(default_factory=list)

    @property
    def stats(self) -> dict[str, Any]:
        budgets = self.manifest.get("budgets") or {}
        return {
            "vertices": budgets.get("vertices"),
            "triangles": budgets.get("triangles"),
            "bones": budgets.get("bones"),
            "clips": len(self.manifest.get("clips") or []),
            "parts": len(self.manifest.get("parts") or []),
            "materials": len(self.manifest.get("materials") or []),
            "bounds": self.manifest.get("bounds"),
        }

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "key": self.key,
            "recipe_sha256": self.recipe_sha256,
            "stats": self.stats,
            "warnings": list(self.warnings),
            "urls": {
                "glb": f"/api/preview/{self.key}/model.glb",
                "manifest": f"/api/preview/{self.key}/manifest.json",
                "recipe": f"/api/preview/{self.key}/recipe.yaml",
            },
        }


class PreviewCache:
    """Materialise ``<cache>/character-studio/<key>/`` from a character document."""

    def __init__(self, root: Path, store: CharacterStore, settings: Settings) -> None:
        self.root = Path(root) / CACHE_SUBDIR
        self.store = store
        self.settings = settings
        from beastforge.config import find_texforge_library

        texforge_root = find_texforge_library(settings, library_root=store.library_root)
        self.textures = TextureCache(self.root, texforge_root)
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    # -- key/paths -------------------------------------------------------
    @staticmethod
    def key_for(name: str, recipe_sha256: str) -> str:
        return sha256_text(f"{name}\0{recipe_sha256}")[:32]

    def directory(self, key: str) -> Path:
        return self.root / key

    def glb_path(self, key: str, name: str) -> Path:
        return self.directory(key) / f"{name}.glb"

    def manifest_path(self, key: str, name: str) -> Path:
        return self.directory(key) / f"{name}.manifest.json"

    def recipe_path(self, key: str) -> Path:
        return self.directory(key) / "recipe.yaml"

    # -- compile ---------------------------------------------------------
    def compile(self, character: CharacterDocument) -> CompileOutcome:
        return self.store.compile(character)

    # -- ensure ----------------------------------------------------------
    def ensure(self, character: CharacterDocument) -> PreviewArtifacts:
        """Compile and render if needed, then return the cached artifacts."""
        outcome = self.compile(character)
        key = self.key_for(character.name, outcome.recipe_sha256)
        if self._is_ready(key, character.name, outcome.recipe_sha256):
            return self._load(key, character.name, outcome)
        lock = self._lock_for(key)
        with lock:
            if self._is_ready(key, character.name, outcome.recipe_sha256):
                return self._load(key, character.name, outcome)
            self._generate(key, character.name, outcome)
        return self._load(key, character.name, outcome)

    def _lock_for(self, key: str) -> threading.Lock:
        with self._guard:
            lock = self._locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._locks[key] = lock
            return lock

    def _is_ready(self, key: str, name: str, recipe_sha256: str) -> bool:
        glb = self.glb_path(key, name)
        manifest = self.manifest_path(key, name)
        meta = self.directory(key) / META_NAME
        if not (glb.is_file() and manifest.is_file() and meta.is_file()):
            return False
        try:
            payload = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return (
            payload.get("recipe_sha256") == recipe_sha256
            and payload.get("name") == name
            and payload.get("tool_version") == __version__
        )

    def _generate(self, key: str, name: str, outcome: CompileOutcome) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=TEMP_PREFIX, dir=self.root))
        try:
            from beastforge.character.store import RECIPE_HEADER

            compiled = staging / f"{name}.yaml"
            compiled.write_text(
                RECIPE_HEADER.format(name=name) + _dump_yaml(outcome.document),
                encoding="utf-8",
            )
            out_dir = staging / "out"
            render(
                str(compiled),
                settings=self.settings,
                out_dir=str(out_dir),
                force=True,
                cwd=self.store.library_root.parent,
                label=f"characters/{name}.character.yaml",
                texture_provider=self.textures.get,
                registry=self.store.registry,
                texforge_library=self.textures.library,
            )
            glb = out_dir / f"{name}.glb"
            manifest = out_dir / f"{name}.manifest.json"
            if not glb.is_file() or not manifest.is_file():
                raise IOFailure(
                    "io-failure",
                    f"Preview render for {name!r} produced no package.",
                    location={"path": str(out_dir)},
                    remedy="Check the compiled recipe with `beastforge validate`.",
                )
            os.replace(glb, staging / f"{name}.glb")
            os.replace(manifest, staging / f"{name}.manifest.json")
            shutil.rmtree(out_dir, ignore_errors=True)
            os.replace(compiled, staging / "recipe.yaml")
            (staging / META_NAME).write_text(
                canonical_json(
                    {
                        "name": name,
                        "key": key,
                        "recipe_sha256": outcome.recipe_sha256,
                        "tool_version": __version__,
                    }
                ),
                encoding="utf-8",
            )
            target = self.directory(key)
            if target.exists():
                shutil.rmtree(target, ignore_errors=True)
            os.replace(staging, target)
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    def _load(
        self, key: str, name: str, outcome: CompileOutcome
    ) -> PreviewArtifacts:
        manifest_file = self.manifest_path(key, name)
        try:
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise IOFailure(
                "io-failure",
                f"Cannot read the preview manifest {manifest_file}: {exc}",
                location={"path": str(manifest_file)},
                remedy="Clear the studio cache and try again.",
            ) from exc
        return PreviewArtifacts(
            key=key,
            name=name,
            directory=self.directory(key),
            glb_path=self.glb_path(key, name),
            manifest_path=manifest_file,
            recipe_path=self.recipe_path(key),
            recipe_sha256=outcome.recipe_sha256,
            manifest=manifest,
            outcome=outcome,
            warnings=[item.to_json() for item in outcome.warnings],
        )


def _dump_yaml(document: dict[str, Any]) -> str:
    import yaml

    return yaml.safe_dump(
        document,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=100,
    )


__all__ = ["CACHE_SUBDIR", "PreviewArtifacts", "PreviewCache"]
