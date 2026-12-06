"""Publishing a higher version supersedes the old one without breaking pins."""

from __future__ import annotations

from pathlib import Path

from beastforge.config import Settings
from beastforge.objects.catalog import build_catalog
from tests.conftest import TEXFORGE_LIBRARY, run_cli
from tests.fixtures.objects import base_document, write_object_library


def _settings(library: Path) -> Settings:
    return Settings(library=str(library), texforge_library=str(TEXFORGE_LIBRARY))


def _crate(version: str, *, width: float = 1.0) -> dict:
    document = base_document("wooden-crate", version=version, boxes=[
        {"name": "board", "bone": "root", "center": [0.0, 0.5, 0.0], "size": [width, 1.0, 1.0]}
    ])
    return document


def test_old_version_is_superseded_but_resolvable(env, tmp_path: Path) -> None:
    library = write_object_library(
        tmp_path,
        {
            ("wooden-crate", "1.1.0"): _crate("1.1.0"),
            ("wooden-crate", "1.2.0"): _crate("1.2.0", width=1.2),
        },
    )
    catalog = build_catalog(_settings(library))
    statuses = {(entry.name, entry.version): entry for entry in catalog.objects}
    assert statuses[("wooden-crate", "1.1.0")].status == "superseded"
    assert statuses[("wooden-crate", "1.1.0")].supersededBy == "1.2.0"
    assert statuses[("wooden-crate", "1.2.0")].status == "active"

    show = run_cli(
        ["objects", "show", "wooden-crate@1.1.0", "--library", str(library), "--json"],
        env=env,
    )
    assert show.returncode == 0, show.stderr

    output = tmp_path / "packages"
    package = run_cli(
        [
            "objects",
            "package",
            "wooden-crate@1.1.0",
            "--library",
            str(library),
            "-o",
            str(output),
        ],
        env=env,
    )
    assert package.returncode == 0, package.stderr
    assert (output / "wooden-crate/1.1.0/wooden-crate-1.1.0.zip").is_file()
