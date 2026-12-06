"""Withdrawal is refused while referenced and deletes only unreferenced versions."""

from __future__ import annotations

from pathlib import Path

from tests.conftest import run_cli
from tests.fixtures.objects import (
    parent_document,
    wheel_document,
    write_object_library,
)


def _library(tmp_path: Path) -> Path:
    wheel_1 = wheel_document()
    wheel_1["meta"]["version"] = "1.0.0"
    wheel_2 = wheel_document()
    wheel_2["meta"]["version"] = "1.1.0"
    parent = parent_document([{"name": "wheel", "object": "wheel@1.1.0"}])
    return write_object_library(
        tmp_path,
        {("wheel", "1.0.0"): wheel_1, ("wheel", "1.1.0"): wheel_2, ("parent", "1.0.0"): parent},
    )


def test_referenced_version_is_refused(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    result = run_cli(["objects", "withdraw", "wheel@1.1.0", "--library", str(library)], env)
    assert result.returncode == 3
    assert "object-referenced" in result.stderr or "referenced" in result.stderr
    assert (library / "objects/wheel/1.1.0.yaml").is_file()


def test_highest_active_version_is_refused(env, tmp_path: Path) -> None:
    wheel = wheel_document()
    library = write_object_library(tmp_path, {("wheel", "1.0.0"): wheel})
    result = run_cli(["objects", "withdraw", "wheel@1.0.0", "--library", str(library)], env)
    assert result.returncode == 3
    assert (library / "objects/wheel/1.0.0.yaml").is_file()


def test_dry_run_reports_without_deleting(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    result = run_cli(
        ["objects", "withdraw", "wheel@1.0.0", "--dry-run", "--library", str(library)], env
    )
    assert result.returncode == 0, result.stderr
    assert "would withdraw" in result.stdout
    assert (library / "objects/wheel/1.0.0.yaml").is_file()


def test_unreferenced_withdrawal_deletes_and_rebuilds(env, tmp_path: Path) -> None:
    library = _library(tmp_path)
    result = run_cli(["objects", "withdraw", "wheel@1.0.0", "--library", str(library)], env)
    assert result.returncode == 0, result.stderr
    assert not (library / "objects/wheel/1.0.0.yaml").exists()
    assert (library / "catalog.json").is_file()
