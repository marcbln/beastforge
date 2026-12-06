"""Package layout, hashes, provenance and licence."""

from __future__ import annotations

import hashlib
import json

from beastforge.config import find_library_root, find_texforge_library
from beastforge.objects.package import build_object, package_files
from beastforge.objects.registry import ObjectRegistry
from beastforge.parts.registry import PresetRegistry
from tests.conftest import ROOT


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


def test_exactly_six_files_with_matching_hashes(settings, tmp_path) -> None:
    built = _built(settings)
    files = package_files(built, licence_text=(ROOT / "LICENSE").read_text(encoding="utf-8"))
    assert set(files) == {
        "LICENCE",
        "manifest.json",
        "model.glb",
        "provenance.json",
        "recipe.yaml",
        "thumbnail.png",
    }
    for name, data in files.items():
        (tmp_path / name).write_bytes(data)
        assert (
            hashlib.sha256(data).hexdigest()
            == hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
        )

    provenance = json.loads(files["provenance.json"])
    assert provenance["object"] == "wooden-crate@1.1.0"
    assert provenance["fingerprint"] == hashlib.sha256(files["model.glb"]).hexdigest()
    assert provenance["manifestSha256"] == hashlib.sha256(files["manifest.json"]).hexdigest()
    assert provenance["licence"] == "MIT"
    assert provenance["instances"] == []


def test_provenance_has_no_clock_host_or_path(settings) -> None:
    built = _built(settings)
    text = package_files(built, licence_text="MIT")["provenance.json"].decode("utf-8")
    lowered = text.lower()
    for forbidden in ("timestamp", "hostname", "username", "/home/", "/tmp/", "cwd"):
        assert forbidden not in lowered


def test_licence_is_the_repository_file(settings) -> None:
    built = _built(settings)
    files = package_files(built, licence_text=(ROOT / "LICENSE").read_text(encoding="utf-8"))
    assert files["LICENCE"] == (ROOT / "LICENSE").read_bytes()
