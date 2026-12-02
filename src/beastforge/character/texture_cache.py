"""Disk cache for rendered texforge textures, keyed by the exact material.

A character edit usually changes geometry, not every material. Re-rendering all
seven textures on each slider release makes the studio feel broken; this cache
reuses byte-identical PNGs so a shape change costs only geometry, skinning, and
baking. The cache key is the canonical material document, so a changed colour,
size, or parameter is a miss — never a stale texture.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from beastforge.export.gltf import TextureImage
from beastforge.model.recipe import Material
from beastforge.texture.texforge_adapter import TexforgeLibrary
from beastforge.utils.canonical import canonical_json, sha256_hex, sha256_text

TEXTURE_SUBDIR = "textures"


class TextureCache:
    """A content-addressed store of rendered texture PNGs."""

    def __init__(self, root: Path, texforge_root: Path | None) -> None:
        self.root = Path(root) / TEXTURE_SUBDIR
        self.library = TexforgeLibrary(texforge_root)

    @staticmethod
    def key_for(material: Material) -> str:
        return sha256_text(canonical_json(material.model_dump(mode="json")))[:40]

    def get(self, material: Material, staging_dir: Path) -> TextureImage:
        """Return the cached image, rendering it once on a miss."""
        key = self.key_for(material)
        png_path = self.root / f"{key}.png"
        meta_path = self.root / f"{key}.json"
        if png_path.is_file() and meta_path.is_file():
            cached = self._read(png_path, meta_path)
            if cached is not None:
                return cached
        image = self.library.render_material(material, staging_dir=staging_dir)
        self._write(image, png_path, meta_path)
        return image

    def _read(self, png_path: Path, meta_path: Path) -> TextureImage | None:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            png = png_path.read_bytes()
        except (OSError, ValueError):
            return None
        if sha256_hex(png) != meta.get("sha256"):
            return None
        try:
            return TextureImage(
                material=str(meta["material"]),
                recipe=str(meta["recipe"]),
                params=dict(meta.get("params") or {}),
                size=str(meta["size"]),
                width=int(meta["width"]),
                height=int(meta["height"]),
                sha256=str(meta["sha256"]),
                png=png,
            )
        except (KeyError, TypeError, ValueError):
            return None

    def _write(self, image: TextureImage, png_path: Path, meta_path: Path) -> None:
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            png_temp = png_path.with_suffix(".png.tmp")
            meta_temp = meta_path.with_suffix(".json.tmp")
            png_temp.write_bytes(image.png)
            payload: dict[str, Any] = {
                "material": image.material,
                "recipe": image.recipe,
                "params": dict(image.params),
                "size": image.size,
                "width": image.width,
                "height": image.height,
                "sha256": image.sha256,
            }
            meta_temp.write_text(canonical_json(payload), encoding="utf-8")
            os.replace(png_temp, png_path)
            os.replace(meta_temp, meta_path)
        except OSError:
            # A read-only cache must never fail a render; texforge already ran.
            png_path.unlink(missing_ok=True)
            meta_path.unlink(missing_ok=True)

    def warm(self, materials: list[Material], staging_dir: Path) -> None:
        """Render every missing material up front (used by the studio)."""
        for material in materials:
            self.get(material, staging_dir)


__all__ = ["TEXTURE_SUBDIR", "TextureCache"]
