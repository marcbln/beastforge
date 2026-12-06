"""Helpers for building temporary object libraries in tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def base_document(name: str, version: str = "1.0.0", *, boxes: list[dict[str, Any]] | None = None,
                  subobjects: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    """Return a minimal valid object document with a declared interface."""
    box_rows = boxes or [
        {"name": "body", "bone": "root", "center": [0.0, 0.5, 0.0], "size": [1.0, 1.0, 1.0]}
    ]
    document: dict[str, Any] = {
        "meta": {
            "name": name,
            "description": f"Test object {name}.",
            "category": "prop",
            "tags": [name],
            "tested_with": "0.6.0",
            "version": version,
        },
        "object": {
            "origin": [0.0, 0.5, 0.0],
            "bounds": "auto",
            "subobjects": (
                subobjects if subobjects is not None else [box["name"] for box in box_rows]
            ),
        },
        "params": [],
        "budgets": {"vertices": 2000, "bones": 8, "triangles": 4000, "max_clip_ticks": 600},
        "skeleton": {
            "root": "root",
            "bones": [
                {
                    "name": "root",
                    "parent": None,
                    "rest": {
                        "translation": [0, 0, 0],
                        "rotation": [0, 0, 0, 1],
                        "scale": [1, 1, 1],
                    },
                }
            ],
            "chains": [],
        },
        "surfaces": [],
        "boxes": box_rows,
        "materials": [],
        "clips": [],
        "sockets": [],
        "volumes": [
            {
                "name": f"{name}-hull",
                "role": "hit",
                "center": [0.0, 0.5, 0.0],
                "extents": [0.5, 0.5, 0.5],
            }
        ],
        "phases": [],
    }
    document.update(extra)
    return document


def wheel_document() -> dict[str, Any]:
    """A wheel-like object with an axle origin and one primitive."""
    return base_document("wheel", boxes=[
        {"name": "tyre", "bone": "root", "center": [0.0, 0.0, 0.0], "size": [0.2, 0.6, 0.6]}
    ])


def crate_document() -> dict[str, Any]:
    """A crate-like object with two detachable boards."""
    return base_document("crate", boxes=[
        {"name": "board-a", "bone": "root", "center": [0.0, 0.25, 0.0], "size": [0.5, 0.5, 0.5]},
        {"name": "board-b", "bone": "root", "center": [0.0, 0.75, 0.0], "size": [0.5, 0.5, 0.5]},
    ])


def parent_document(instances: list[dict[str, Any]], *, name: str = "parent") -> dict[str, Any]:
    """A parent object with the given spatial instances."""
    return base_document(
        name,
        boxes=[
            {"name": "hull", "bone": "root", "center": [0.0, 0.5, 0.0], "size": [1.0, 1.0, 1.0]}
        ],
        subobjects=["hull"],
        instances=instances,
        sockets=[
            {"name": "mount", "bone": "root", "offset": [0.0, 0.5, 0.0]},
        ],
    )


def write_object_library(
    root: Path,
    documents: dict[tuple[str, str], dict[str, Any]],
    *,
    legacy: dict[str, dict[str, Any]] | None = None,
) -> Path:
    """Write versioned and legacy objects into a temporary ``library`` tree."""
    library = root / "library"
    for (name, version), document in documents.items():
        path = library / "objects" / name / f"{version}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    for category, document in (legacy or {}).items():
        path = library / category / f"{document['meta']['name']}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")
    return library
