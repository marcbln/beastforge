"""Deterministic object package writer (contracts/package.md).

A package is six files plus a ``ZIP_STORED`` archive with fixed timestamps and
modes. The builder is shared by ``objects package`` and ``catalog build`` so a
fingerprint is always the same bytes.
"""

from __future__ import annotations

import io
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from beastforge import __version__
from beastforge.export.gltf import TextureImage, build_glb
from beastforge.export.manifest import build_manifest, manifest_json
from beastforge.model.errors import BeastforgeError, IOFailure
from beastforge.model.manifest import Manifest
from beastforge.model.object import ResolvedInstance
from beastforge.model.recipe import Recipe
from beastforge.objects.registry import ObjectDocument, ObjectRegistry
from beastforge.objects.resolve import resolve_instances
from beastforge.parts.registry import PresetRegistry
from beastforge.parts.resolve import resolve_parts
from beastforge.pipeline import BuiltCreature, prepare
from beastforge.showroom.raster import (
    FRAME_SIZE,
    RenderScene,
    compose_preview_scene,
    encode_png,
    render_frame,
)
from beastforge.texture.texforge_adapter import TexforgeLibrary, texforge_version
from beastforge.utils.canonical import canonical_json, sha256_hex

PACKAGE_FILES: tuple[str, ...] = (
    "LICENCE",
    "manifest.json",
    "model.glb",
    "provenance.json",
    "recipe.yaml",
    "thumbnail.png",
)
ARCHIVE_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
THUMBNAIL_VIEW = (-1.0, 0.35, -1.0)


@dataclass
class BuiltObject:
    """One fully built object, ready to package or catalogue."""

    document: ObjectDocument
    built: BuiltCreature
    instances: list[ResolvedInstance]
    textures: list[TextureImage]
    glb: bytes
    manifest: Manifest
    manifest_text: str
    fingerprint: str
    recipe_sha256: str
    build_digest: str
    thumbnail: bytes = b""

    @property
    def recipe(self) -> Recipe:
        return self.built.recipe

    def provenance_instances(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []

        def visit(nodes: list[ResolvedInstance]) -> None:
            for node in nodes:
                rows.append(
                    {
                        "path": node.path,
                        "object": f"{node.object.name}@{node.object.version}",
                        "fingerprint": node.fingerprint,
                        "recipeSha256": node.built.recipe_sha256,
                    }
                )
                visit(node.children)

        visit(self.instances)
        return sorted(rows, key=lambda row: row["path"])


def _strip_prefix(node: ResolvedInstance, prefix: str) -> ResolvedInstance:
    clone = ResolvedInstance(
        path=node.path[len(prefix) + 1 :] if node.path.startswith(prefix + "/") else node.path,
        name=node.name,
        object=node.object,
        attach=node.attach,
        transform=node.transform,
        built=node.built,
        fingerprint=node.fingerprint,
        world_matrix=node.world_matrix,
        motion=list(node.motion),
        subobjects=list(node.subobjects),
        sockets=list(node.sockets),
        volumes=list(node.volumes),
        bounds_min=list(node.bounds_min),
        bounds_max=list(node.bounds_max),
        textures=list(node.textures),
        children=[_strip_prefix(child, prefix) for child in node.children],
    )
    return clone


def _assign_fingerprints(nodes: list[ResolvedInstance], *, tool_version: str) -> None:
    for node in nodes:
        standalone_children = [_strip_prefix(child, node.path) for child in node.children]
        glb = build_glb(
            recipe=node.built.recipe,
            skeleton=node.built.skeleton,
            mesh=node.built.mesh,
            clips=node.built.clips,
            textures=node.textures,
            tool_version=tool_version,
            instances=standalone_children,
        )
        node.fingerprint = sha256_hex(glb)
        _assign_fingerprints(node.children, tool_version=tool_version)


def _render_textures(recipe: Recipe, library: TexforgeLibrary, staging: Path) -> list[TextureImage]:
    return [library.render_material(material, staging_dir=staging) for material in recipe.materials]


def _assign_textures(
    nodes: list[ResolvedInstance], library: TexforgeLibrary, staging: Path
) -> None:
    for node in nodes:
        node.textures = _render_textures(node.built.recipe, library, staging)
        _assign_textures(node.children, library, staging)


def _world_bounds(
    built: BuiltCreature, instances: list[ResolvedInstance]
) -> tuple[list[float], list[float]]:
    low = [float(value) for value in built.mesh.bounds_min]
    high = [float(value) for value in built.mesh.bounds_max]
    for node in instances:
        for index in range(3):
            low[index] = min(low[index], node.bounds_min[index])
            high[index] = max(high[index], node.bounds_max[index])
    return low, high


def build_object(
    document: ObjectDocument,
    *,
    object_registry: ObjectRegistry,
    preset_registry: PresetRegistry,
    texforge_root: Path | None,
    tool_version: str = __version__,
) -> BuiltObject:
    """Build one object version into GLB + manifest + textures."""
    recipe = document.recipe
    parts = resolve_parts(recipe, preset_registry, recipe_label=document.path)
    if any(item.severity == "error" for item in parts.findings):
        from beastforge.validation.gate import ValidationFailed

        raise ValidationFailed([item for item in parts.findings if item.severity == "error"])
    object_documents = object_registry.documents_for(recipe.instances)
    built = prepare(
        recipe,
        document=document.document,
        recipe_path=document.path,
        tool_version=tool_version,
        resolved_parts=parts.parts,
        object_documents=object_documents,
    )
    resolution = resolve_instances(
        recipe,
        object_registry=object_registry,
        preset_registry=preset_registry,
        parent_skeleton=built.skeleton,
        recipe_label=document.path,
        tool_version=tool_version,
    )
    errors = [item for item in resolution.findings if item.severity == "error"]
    if errors:
        from beastforge.validation.gate import ValidationFailed

        raise ValidationFailed(errors)

    staging = Path(tempfile.mkdtemp(prefix=".beastforge-object-"))
    try:
        library = TexforgeLibrary(texforge_root)
        textures = _render_textures(recipe, library, staging)
        _assign_textures(resolution.instances, library, staging)
        _assign_fingerprints(resolution.instances, tool_version=tool_version)
        world_bounds = _world_bounds(built, resolution.instances)
        manifest = build_manifest(
            recipe=recipe,
            recipe_path=document.path,
            recipe_sha256=built.recipe_sha256,
            resolved_params=built.resolved_params,
            skeleton=built.skeleton,
            mesh=built.mesh,
            baked_clips=built.clips,
            textures=textures,
            tool_version=tool_version,
            texforge_version=texforge_version(),
            parts=parts.parts,
            instances=resolution.instances,
            world_bounds=world_bounds,
        )
        glb = build_glb(
            recipe=recipe,
            skeleton=built.skeleton,
            mesh=built.mesh,
            clips=built.clips,
            textures=textures,
            tool_version=tool_version,
            instances=resolution.instances,
        )
        manifest_text = canonical_json(manifest_json(manifest))
        thumbnail = render_thumbnail(
            recipe=recipe,
            built=built,
            instances=resolution.instances,
            textures=textures,
        )
        return BuiltObject(
            document=document,
            built=built,
            instances=resolution.instances,
            textures=textures,
            glb=glb,
            manifest=manifest,
            manifest_text=manifest_text,
            fingerprint=sha256_hex(glb),
            recipe_sha256=built.recipe_sha256,
            build_digest=built.recipe_sha256,
            thumbnail=thumbnail,
        )
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def render_thumbnail(
    *,
    recipe: Recipe,
    built: BuiltCreature,
    instances: list[ResolvedInstance],
    textures: list[TextureImage],
) -> bytes:
    """Render the fixed 512x512 three-quarter thumbnail with no metadata."""
    import numpy as np

    mesh, material_source, scene_textures = compose_preview_scene(
        recipe, built, instances, t=0.0
    )
    scene = RenderScene.build(mesh=mesh, recipe=material_source, textures=scene_textures)
    direction = np.asarray(THUMBNAIL_VIEW, dtype=np.float64)
    rgba = render_frame(scene, direction)
    if rgba.shape[0] != FRAME_SIZE or rgba.shape[1] != FRAME_SIZE:
        raise BeastforgeError(
            "package-incomplete",
            "Thumbnail renderer produced an unexpected size.",
            location={"path": "thumbnail.png"},
            expected=f"{FRAME_SIZE}x{FRAME_SIZE}",
            actual=f"{rgba.shape[1]}x{rgba.shape[0]}",
            remedy="Reinstall beastforge; the rasterizer frame size is fixed.",
        )
    return encode_png(rgba)


def canonical_recipe_yaml(document: dict[str, Any]) -> bytes:
    """Serialize the authored document with the project's canonical YAML rules."""
    text = yaml.safe_dump(
        document,
        sort_keys=True,
        default_flow_style=False,
        indent=2,
        width=1000,
        allow_unicode=True,
    )
    return text.encode("utf-8")


def provenance_document(built: BuiltObject) -> dict[str, Any]:
    return {
        "schemaVersion": "1.0",
        "object": f"{built.document.name}@{built.document.version}",
        "fingerprint": built.fingerprint,
        "manifestSha256": sha256_hex(built.manifest_text.encode("utf-8")),
        "recipeSha256": built.recipe_sha256,
        "buildDigest": built.build_digest,
        "toolVersion": __version__,
        "texforgeVersion": texforge_version(),
        "licence": "MIT",
        "instances": built.provenance_instances(),
    }


def package_files(built: BuiltObject, *, licence_text: str) -> dict[str, bytes]:
    """Return the six package files keyed by their archive path."""
    provenance = canonical_json(provenance_document(built)).encode("utf-8")
    return {
        "LICENCE": licence_text.encode("utf-8"),
        "manifest.json": built.manifest_text.encode("utf-8"),
        "model.glb": built.glb,
        "provenance.json": provenance,
        "recipe.yaml": canonical_recipe_yaml(built.document.document),
        "thumbnail.png": built.thumbnail,
    }


def build_archive(files: dict[str, bytes]) -> bytes:
    """Build the deterministic ``ZIP_STORED`` archive."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as archive:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=ARCHIVE_TIMESTAMP)
            info.compress_type = zipfile.ZIP_STORED
            info.external_attr = 0o644 << 16
            info.create_system = 3
            info.extra = b""
            info.comment = b""
            archive.writestr(info, files[name])
    return buffer.getvalue()


def licence_text(library_root: Path | None) -> str:
    """Return the repository LICENSE text or raise ``package-licence-missing``."""
    candidates: list[Path] = []
    if library_root is not None:
        candidates.append(library_root.parent / "LICENSE")
    candidates.append(Path.cwd() / "LICENSE")
    for candidate in candidates:
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    raise IOFailure(
        "package-licence-missing",
        "The repository LICENSE file is missing; a package cannot be built.",
        location={"path": "LICENSE"},
        expected="the MIT licence text at the repository root",
        actual=None,
        remedy="Add LICENSE (MIT) to the repository root.",
        exit_code=3,
    )


def package_paths(
    built: BuiltObject, output_root: Path
) -> tuple[Path, Path]:
    directory = output_root / built.document.name / built.document.version
    archive = directory / f"{built.document.name}-{built.document.version}.zip"
    return directory, archive


def write_package(
    built: BuiltObject,
    *,
    output_root: Path,
    licence: str,
    force: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Write the package tree and archive atomically."""
    directory, archive_path = package_paths(built, output_root)
    if dry_run:
        files = package_files(built, licence_text=licence)
        return {
            "object": f"{built.document.name}@{built.document.version}",
            "directory": str(directory),
            "archive": str(archive_path),
            "fingerprint": built.fingerprint,
            "manifest_sha256": sha256_hex(built.manifest_text.encode("utf-8")),
            "package_sha256": sha256_hex(build_archive(files)),
            "files": [
                {"path": name, "sha256": sha256_hex(data), "bytes": len(data)}
                for name, data in sorted(files.items())
            ],
            "dry_run": True,
        }
    if not force and (directory.exists() or archive_path.exists()):
        raise IOFailure(
            "output-exists",
            f"Package already exists for {built.document.name}@{built.document.version}.",
            location={"path": str(directory)},
            expected="a clean package directory",
            actual="existing output",
            remedy="Pass --force to overwrite, or choose a different -o directory.",
            exit_code=3,
        )
    files = package_files(built, licence_text=licence)
    archive = build_archive(files)
    output_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".beastforge-package-", dir=output_root))
    try:
        package_dir = staging / built.document.name / built.document.version
        package_dir.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (package_dir / name).write_bytes(data)
        (package_dir / archive_path.name).write_bytes(archive)
        _verify_package(package_dir, built)
        if directory.exists():
            shutil.rmtree(directory)
        directory.parent.mkdir(parents=True, exist_ok=True)
        os.replace(package_dir, directory)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return {
        "object": f"{built.document.name}@{built.document.version}",
        "directory": str(directory),
        "archive": str(archive_path),
        "fingerprint": built.fingerprint,
        "manifest_sha256": sha256_hex(built.manifest_text.encode("utf-8")),
        "package_sha256": sha256_hex(archive),
        "files": [
            {"path": name, "sha256": sha256_hex(data), "bytes": len(data)}
            for name, data in sorted(files.items())
        ],
        "dry_run": False,
    }


def _verify_package(package_dir: Path, built: BuiltObject) -> None:
    missing = [name for name in PACKAGE_FILES if not (package_dir / name).is_file()]
    if missing:
        raise BeastforgeError(
            "package-incomplete",
            "The package is missing required files.",
            location={"path": str(package_dir)},
            expected=list(PACKAGE_FILES),
            actual=missing,
            remedy="Rebuild the package; a partial package is never installed.",
        )
    if sha256_hex((package_dir / "model.glb").read_bytes()) != built.fingerprint:
        raise BeastforgeError(
            "package-incomplete",
            "The packaged GLB does not match its fingerprint.",
            location={"path": str(package_dir / "model.glb")},
            expected=built.fingerprint,
            actual=None,
            remedy="Rebuild the package; this indicates an internal writer bug.",
        )


__all__ = [
    "BuiltObject",
    "PACKAGE_FILES",
    "build_archive",
    "build_object",
    "canonical_recipe_yaml",
    "licence_text",
    "package_files",
    "package_paths",
    "provenance_document",
    "render_thumbnail",
    "write_package",
]
