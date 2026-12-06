"""Deterministic package archive bytes and entry metadata."""

from __future__ import annotations

import zipfile

from beastforge.config import find_library_root, find_texforge_library
from beastforge.objects.package import (
    build_archive,
    build_object,
    package_files,
)
from beastforge.objects.registry import ObjectRegistry
from beastforge.parts.registry import PresetRegistry


def _built(settings):
    root = find_library_root(settings)
    registry = ObjectRegistry.from_library_root(root)
    presets = PresetRegistry.from_library_root(root)
    texforge_root = find_texforge_library(settings, library_root=root)
    document = registry.get("wooden-crate", "1.1.0")
    assert document is not None
    return build_object(
        document,
        object_registry=registry,
        preset_registry=presets,
        texforge_root=texforge_root,
    )


def test_two_archives_are_identical(settings) -> None:
    built = _built(settings)
    first = build_archive(package_files(built, licence_text="MIT"))
    second = build_archive(package_files(built, licence_text="MIT"))
    assert first == second


def test_archive_entries_are_canonical(settings, tmp_path) -> None:
    built = _built(settings)
    archive = build_archive(package_files(built, licence_text="MIT"))
    path = tmp_path / "package.zip"
    path.write_bytes(archive)
    with zipfile.ZipFile(path) as handle:
        infos = handle.infolist()
    assert [info.filename for info in infos] == sorted(
        ["LICENCE", "manifest.json", "model.glb", "provenance.json", "recipe.yaml", "thumbnail.png"]
    )
    for info in infos:
        assert info.compress_type == zipfile.ZIP_STORED
        assert info.date_time == (1980, 1, 1, 0, 0, 0)
        assert info.external_attr >> 16 == 0o644
        assert info.extra == b""
        assert info.comment == b""
