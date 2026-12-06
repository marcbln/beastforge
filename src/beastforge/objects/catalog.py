"""Object catalog projection, verification and withdrawal safety.

The catalog is a generated, committed metadata document. It is never hand
edited: ``catalog build`` rebuilds every declared object, computes the GLB
fingerprint and writes canonical JSON; ``catalog verify`` is the CI drift gate.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from beastforge import __version__
from beastforge.config import Settings, find_library_root, find_texforge_library
from beastforge.model.errors import BeastforgeError
from beastforge.model.findings import ValidationFinding
from beastforge.model.object import ObjectRef
from beastforge.objects.package import (
    BuiltObject,
    build_archive,
    build_object,
    licence_text,
    package_files,
    write_package,
)
from beastforge.objects.registry import ObjectRegistry
from beastforge.parts.registry import PresetRegistry, version_key
from beastforge.utils.canonical import canonical_json, sha256_hex

CATALOG_SCHEMA_VERSION = "1.0"
CATALOG_MAJOR = "1"
GENERATOR = "beastforge"


class CatalogVersionError(ValueError):
    """Raised when a catalog cannot be read by this consumer."""


@dataclass
class CatalogEntry:
    """One published object version as the catalog records it."""

    name: str
    version: str
    status: str
    supersededBy: str | None
    fingerprint: str
    manifestSha256: str
    recipeSha256: str
    category: str
    tags: list[str]
    bounds: dict[str, list[float]]
    origin: list[float]
    up: str
    forward: str
    unit: str
    sockets: list[dict[str, Any]]
    subobjects: list[dict[str, Any]]
    instances: list[dict[str, str]]
    motion: list[dict[str, Any]]
    thumbnail: str
    package: str
    packageSha256: str
    licence: str = "MIT"

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "status": self.status,
            "supersededBy": self.supersededBy,
            "fingerprint": self.fingerprint,
            "manifestSha256": self.manifestSha256,
            "recipeSha256": self.recipeSha256,
            "category": self.category,
            "tags": list(self.tags),
            "bounds": self.bounds,
            "origin": list(self.origin),
            "up": self.up,
            "forward": self.forward,
            "unit": self.unit,
            "sockets": list(self.sockets),
            "subobjects": list(self.subobjects),
            "instances": list(self.instances),
            "motion": list(self.motion),
            "thumbnail": self.thumbnail,
            "package": self.package,
            "packageSha256": self.packageSha256,
            "licence": self.licence,
        }


@dataclass
class CatalogDocument:
    """The generated catalog document."""

    tool_version: str
    objects: list[CatalogEntry] = field(default_factory=list)
    warnings: list[dict[str, str]] = field(default_factory=list)
    schema_version: str = CATALOG_SCHEMA_VERSION

    def to_json(self) -> dict[str, Any]:
        return {
            "schemaVersion": self.schema_version,
            "generatedBy": GENERATOR,
            "toolVersion": self.tool_version,
            "objects": [entry.to_json() for entry in self.objects],
            "warnings": list(self.warnings),
        }


def catalog_json(document: CatalogDocument) -> str:
    """Serialize a catalog in canonical JSON with a trailing newline."""
    return canonical_json(document.to_json())


def _entry_for(
    built: BuiltObject,
    *,
    archive_sha: str,
) -> CatalogEntry:
    manifest = built.manifest
    interface = manifest.object
    assert interface is not None
    document = built.document
    return CatalogEntry(
        name=document.name,
        version=document.version,
        status="active",
        supersededBy=None,
        fingerprint=built.fingerprint,
        manifestSha256=sha256_hex(built.manifest_text.encode("utf-8")),
        recipeSha256=built.recipe_sha256,
        category=document.recipe.meta.category,
        tags=sorted({tag.lower() for tag in document.recipe.meta.tags}),
        bounds={
            "min": [float(value) for value in manifest.bounds.min],
            "max": [float(value) for value in manifest.bounds.max],
        },
        origin=[float(value) for value in interface.origin],
        up=interface.up,
        forward=interface.forward,
        unit=interface.unit,
        sockets=[
            {
                "name": socket.name,
                "target": socket.target,
                "offset": [float(value) for value in socket.offset],
            }
            for socket in manifest.sockets
        ],
        subobjects=[
            {"id": item.id, "primitive": item.primitive} for item in interface.subobjects
        ],
        instances=[
            {
                "name": node.name,
                "object": f"{node.object.name}@{node.object.version}",
            }
            for node in built.instances
        ],
        motion=[
            {
                "address": channel.address,
                "kind": channel.kind,
                "axis": [float(value) for value in channel.axis],
                "defaultRate": channel.defaultRate,
            }
            for channel in manifest.motionChannels
        ],
        thumbnail=f"objects/{document.name}/{document.version}/thumbnail.png",
        package=f"objects/{document.name}/{document.version}/"
        f"{document.name}-{document.version}.zip",
        packageSha256=archive_sha,
        licence="MIT",
    )


def _apply_supersession(entries: list[CatalogEntry]) -> None:
    by_name: dict[str, list[CatalogEntry]] = {}
    for entry in entries:
        by_name.setdefault(entry.name, []).append(entry)
    for versions in by_name.values():
        versions.sort(key=lambda item: version_key(item.version))
        for index, entry in enumerate(versions):
            if index == len(versions) - 1:
                entry.status = "active"
                entry.supersededBy = None
            else:
                entry.status = "superseded"
                entry.supersededBy = versions[index + 1].version


def build_catalog(
    settings: Settings,
    *,
    cwd: Path | None = None,
    tool_version: str = __version__,
    package_root: Path | None = None,
    write_packages: bool = False,
    licence: str | None = None,
) -> CatalogDocument:
    """Rebuild every declared object into a catalog document."""
    root = find_library_root(settings, cwd=cwd)
    texforge_root = find_texforge_library(settings, library_root=root)
    registry = ObjectRegistry.from_library_root(root, cwd=cwd)
    presets = PresetRegistry.from_library_root(root, cwd=cwd)
    licence_value = licence if licence is not None else licence_text(root)
    entries: list[CatalogEntry] = []
    warnings: list[dict[str, str]] = [
        warning.to_json() for warning in registry.warnings
    ]
    for document in registry.all_objects():
        if not document.declared:
            warnings.append(
                {
                    "path": document.path,
                    "message": "object-interface-undeclared: not catalogued",
                }
            )
            continue
        try:
            built = build_object(
                document,
                object_registry=registry,
                preset_registry=presets,
                texforge_root=texforge_root,
                tool_version=tool_version,
            )
        except BeastforgeError as exc:
            warnings.append(
                {"path": document.path, "message": f"object-build-failed: {exc.message}"}
            )
            continue
        except Exception as exc:  # noqa: BLE001 - one bad object must not hide the rest
            warnings.append(
                {"path": document.path, "message": f"object-build-failed: {exc}"}
            )
            continue
        files = package_files(built, licence_text=licence_value)
        archive = build_archive(files)
        entries.append(_entry_for(built, archive_sha=sha256_hex(archive)))
        if write_packages and package_root is not None:
            write_package(
                built,
                output_root=package_root,
                licence=licence_value,
                force=True,
            )
    entries.sort(key=lambda item: (item.name, version_key(item.version)))
    _apply_supersession(entries)
    warnings.sort(key=lambda item: (item["path"], item["message"]))
    return CatalogDocument(tool_version=tool_version, objects=entries, warnings=warnings)


def parse_catalog(payload: Any) -> dict[str, Any]:
    """Read a catalog major-strict/minor-tolerant, ignoring unknown fields."""
    if not isinstance(payload, dict):
        raise CatalogVersionError("catalog-schema-invalid: expected a JSON object")
    version = payload.get("schemaVersion")
    if not isinstance(version, str) or not re.match(r"^\d+\.\d+$", version):
        raise CatalogVersionError("catalog-schema-invalid: schemaVersion must be MAJOR.MINOR")
    if version.split(".", 1)[0] != CATALOG_MAJOR:
        raise CatalogVersionError(
            f"catalog-schema-unsupported: major version {version.split('.', 1)[0]} "
            f"is not supported (expected {CATALOG_MAJOR}.x)"
        )
    for key in ("generatedBy", "toolVersion", "objects", "warnings"):
        if key not in payload:
            raise CatalogVersionError(f"catalog-schema-invalid: missing required field {key}")
    if not isinstance(payload["objects"], list):
        raise CatalogVersionError("catalog-schema-invalid: objects must be an array")
    return payload


def load_catalog(path: Path) -> dict[str, Any]:
    """Read and validate a committed catalog document."""
    import json

    if not path.is_file():
        raise CatalogVersionError(f"catalog-schema-invalid: {path} does not exist")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise CatalogVersionError(f"catalog-schema-invalid: {exc}") from exc
    return parse_catalog(payload)


def verify_catalog(
    settings: Settings,
    *,
    names: list[str] | None = None,
    cwd: Path | None = None,
    tool_version: str = __version__,
) -> tuple[list[ValidationFinding], int]:
    """Rebuild every catalogued object and report fingerprint drift."""
    root = find_library_root(settings, cwd=cwd)
    catalog_path = root / "catalog.json"
    committed = load_catalog(catalog_path)
    recorded = {
        (entry["name"], entry["version"]): entry for entry in committed["objects"]
    }
    fresh = build_catalog(settings, cwd=cwd, tool_version=tool_version)
    rebuilt = {(entry.name, entry.version): entry for entry in fresh.objects}
    findings: list[ValidationFinding] = []
    selected: set[tuple[str, str]] = set()
    if names:
        for value in names:
            if "@" in value:
                try:
                    ref = ObjectRef.parse(value)
                except ValueError as exc:
                    raise CatalogVersionError(str(exc)) from exc
                selected.add((ref.name, ref.version))
            else:
                matches = [key for key in recorded if key[0] == value]
                if not matches:
                    raise CatalogVersionError(
                        f"catalog-entry-missing: no catalogued object named {value!r}"
                    )
                selected.update(matches)
        missing = selected - set(recorded)
        if missing:
            raise CatalogVersionError(
                "catalog-entry-missing: "
                + ", ".join(f"{name}@{version}" for name, version in sorted(missing))
            )
    checked = 0
    for key, entry in rebuilt.items():
        if selected and key not in selected:
            continue
        checked += 1
        expected = recorded.get(key)
        if expected is None:
            findings.append(
                ValidationFinding(
                    code="catalog-entry-missing",
                    location={"path": f"catalog.objects[{key[0]}@{key[1]}]"},
                    message=f"{key[0]}@{key[1]} is in the library but not the catalog.",
                    expected="a catalog entry",
                    actual=None,
                    remedy="Run `beastforge catalog build` and commit the catalog.",
                )
            )
            continue
        for field_name in ("fingerprint", "manifestSha256", "recipeSha256"):
            if expected.get(field_name) != entry.to_json().get(field_name):
                findings.append(
                    ValidationFinding(
                        code="catalog-fingerprint-mismatch",
                        location={
                            "recipe": entry.thumbnail,
                            "path": f"catalog.objects[{key[0]}@{key[1]}].{field_name}",
                        },
                        message=f"{key[0]}@{key[1]} rebuilt to a different {field_name}.",
                        expected=expected.get(field_name),
                        actual=entry.to_json().get(field_name),
                        remedy=(
                            "Review the change, then run `beastforge catalog build` and "
                            "commit the catalog."
                        ),
                    )
                )
    for key, expected in recorded.items():
        if selected and key not in selected:
            continue
        if key not in rebuilt:
            findings.append(
                ValidationFinding(
                    code="catalog-entry-extra",
                    location={"path": f"catalog.objects[{key[0]}@{key[1]}]"},
                    message=f"{key[0]}@{key[1]} is catalogued but no longer builds.",
                    expected="a source object",
                    actual=expected.get("thumbnail"),
                    remedy="Restore the object or withdraw it and rebuild the catalog.",
                )
            )
    return findings, checked


def referrers(
    registry: ObjectRegistry, target: tuple[str, str]
) -> list[str]:
    """Return every catalogued object that recursively pins ``target``."""
    found: list[str] = []

    def visit(document_name: str, instances, chain: tuple[tuple[str, str], ...]) -> bool:
        for instance in instances or []:
            try:
                ref = ObjectRef.parse(instance.object)
            except ValueError:
                continue
            key = (ref.name, ref.version)
            if key == target:
                return True
            if key in chain:
                continue
            document = registry.get(ref.name, ref.version)
            if document is not None and visit(
                document_name, document.recipe.instances, (*chain, key)
            ):
                return True
        return False

    for document in registry.all_objects():
        if not document.declared:
            continue
        if visit(document.name, document.recipe.instances, ((document.name, document.version),)):
            found.append(f"{document.name}@{document.version}")
    return sorted(found)


def withdrawable(
    registry: ObjectRegistry, name: str, version: str
) -> tuple[bool, list[str]]:
    """Return whether a version can be withdrawn and the referrer list."""
    pinned = referrers(registry, (name, version))
    if pinned:
        return False, pinned
    versions = registry.versions(name)
    if versions and versions[-1] == version:
        return False, []
    return True, []


__all__ = [
    "CATALOG_SCHEMA_VERSION",
    "CatalogDocument",
    "CatalogEntry",
    "CatalogVersionError",
    "build_catalog",
    "catalog_json",
    "load_catalog",
    "parse_catalog",
    "referrers",
    "verify_catalog",
    "withdrawable",
]
