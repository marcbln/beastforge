"""An external consumer verifies a package without importing beastforge."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
import trimesh

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.consumer
def test_package_is_self_contained(tmp_path: Path) -> None:
    output = tmp_path / "packages"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "beastforge",
            "objects",
            "package",
            "wooden-crate@1.1.0",
            "-o",
            str(output),
            "--json",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert result.returncode == 0, result.stderr
    archive = output / "wooden-crate/1.1.0/wooden-crate-1.1.0.zip"
    assert archive.is_file()

    target = tmp_path / "expanded"
    target.mkdir()
    with zipfile.ZipFile(archive) as handle:
        handle.extractall(target)
    names = sorted(path.name for path in target.iterdir() if path.is_file())
    assert names == [
        "LICENCE",
        "manifest.json",
        "model.glb",
        "provenance.json",
        "recipe.yaml",
        "thumbnail.png",
    ]

    provenance = json.loads((target / "provenance.json").read_text(encoding="utf-8"))
    glb = (target / "model.glb").read_bytes()
    manifest_bytes = (target / "manifest.json").read_bytes()
    assert hashlib.sha256(glb).hexdigest() == provenance["fingerprint"]
    assert hashlib.sha256(manifest_bytes).hexdigest() == provenance["manifestSha256"]
    assert provenance["licence"] == "MIT"

    manifest = json.loads(manifest_bytes)
    assert manifest["schemaVersion"] == "1.3"
    assert manifest["object"]["subobjects"]
    first = manifest["object"]["subobjects"][0]
    assert isinstance(first["primitive"], int)

    scene = trimesh.load(target / "model.glb", force="scene")
    assert scene.geometry
