"""Filesystem library scanning and creature-name resolution (research D13)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from beastforge.config import Settings, find_library_root
from beastforge.model.errors import NotFoundError, UsageError
from beastforge.model.loader import RecipeParseError, load_yaml_document, parse_recipe
from beastforge.model.recipe import Meta
from beastforge.parts.registry import PresetRegistry, version_key
from beastforge.parts.resolve import resolve_parts
from beastforge.rng import build_digest

VERSIONED_OBJECT_RE = re.compile(
    r"^(?P<name>[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?)@(?P<version>\d+\.\d+\.\d+)$"
)


@dataclass
class LibraryEntry:
    """The catalog view of one recipe; never a stored duplicate."""

    name: str
    category: str
    description: str
    tags: list[str]
    tested_with: str
    version: str
    path: str
    params: list[dict[str, object]]

    def to_json(self) -> dict[str, object]:
        """Return the ``library.list`` entry shape."""
        return {
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "tags": list(self.tags),
            "params": list(self.params),
            "tested_with": self.tested_with,
            "version": self.version,
            "path": self.path,
        }


def library_paths(root: Path) -> list[Path]:
    """Return every recipe file under ``root`` in deterministic order.

    Versioned objects live at ``objects/<name>/<version>.yaml`` and are included
    explicitly. Part presets at ``parts/<name>/<version>.yaml`` are not recipes
    and stay excluded.
    """
    paths = set(root.glob("*/*.yaml")) | set(root.glob("*/*.yml"))
    paths |= set(root.glob("objects/*/*.yaml")) | set(root.glob("objects/*/*.yml"))
    return [path for path in sorted(paths) if path.is_file()]


def is_versioned_object(path: Path, root: Path) -> bool:
    """Return whether ``path`` is a versioned ``objects/<name>/<version>.yaml``."""
    try:
        parts = path.resolve().relative_to(root.resolve()).parts
    except ValueError:
        return False
    return len(parts) == 3 and parts[0] == "objects" and parts[2].endswith((".yaml", ".yml"))


def project_relative(path: Path, *, cwd: Path | None = None) -> str:
    """Render ``path`` relative to ``cwd`` when possible, else absolute."""
    base = cwd or Path.cwd()
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path.resolve())


def load_entry(
    path: Path, *, cwd: Path | None = None, registry: PresetRegistry | None = None
) -> LibraryEntry:
    """Load one catalog entry from a recipe file's ``meta`` and ``params``."""
    entry, _document, _digest = load_entry_with_document(path, cwd=cwd, registry=registry)
    return entry


def _library_root_for(path: Path) -> Path:
    """Return the library root that contains ``path`` (flat or versioned)."""
    parent = path.resolve().parent
    if parent.name == "objects" or parent.parent.name == "parts":
        return parent.parent
    if parent.parent.name == "objects":
        return parent.parent.parent
    return parent.parent


def load_entry_with_document(
    path: Path, *, cwd: Path | None = None, registry: PresetRegistry | None = None
) -> tuple[LibraryEntry, dict[str, object], str]:
    """Load an entry plus its parsed YAML document and canonical recipe digest.

    ``registry`` may be shared across a whole scan; otherwise one is built for
    this recipe. Rebuilding it per recipe re-parses every part preset, which is
    the single largest cost in a catalog scan.

    The document and digest are deliberately not part of :meth:`LibraryEntry.to_json`,
    so the published ``library.list`` shape stays unchanged.
    """
    label = project_relative(path, cwd=cwd)
    document = load_yaml_document(path, recipe_label=label)
    recipe = parse_recipe(document, recipe_label=label)
    meta: Meta = recipe.meta
    root = _library_root_for(path)
    preset_documents: list[dict[str, object]] = []
    if recipe.parts:
        registry = registry or PresetRegistry.from_library_root(root, cwd=cwd)
        resolution = resolve_parts(recipe, registry, recipe_label=label)
        if resolution.findings:
            raise RecipeParseError(resolution.findings)
        preset_documents = list(registry.documents_for(recipe.parts))
    object_documents: list[dict[str, object]] = []
    if recipe.instances:
        from beastforge.objects.registry import ObjectRegistry

        object_registry = ObjectRegistry.from_library_root(root, cwd=cwd)
        object_documents = list(object_registry.documents_for(recipe.instances))
    digest = build_digest(document, preset_documents, object_documents)
    params = [
        {
            key: value
            for key, value in {
                "name": param.name,
                "type": param.type,
                "default": param.default,
                "min": param.min,
                "max": param.max,
                "values": param.values,
                "unit": param.unit,
                "description": param.description,
            }.items()
            if value is not None
        }
        for param in recipe.params
    ]
    entry = LibraryEntry(
        name=meta.name,
        category=meta.category,
        description=meta.description,
        tags=list(meta.tags),
        tested_with=meta.tested_with,
        version=meta.version,
        path=label,
        params=params,
    )
    return entry, document, digest


def scan(settings: Settings, *, cwd: Path | None = None) -> list[LibraryEntry]:
    """Scan the library on demand, sorted by path; broken recipes are skipped."""
    entries, _warnings = scan_with_warnings(settings, cwd=cwd)
    return entries


def scan_with_warnings(
    settings: Settings, *, cwd: Path | None = None
) -> tuple[list[LibraryEntry], list[str]]:
    """Scan the library and return both entries and per-file parse warnings.

    Entries are deduplicated by ``(name, version)`` with the versioned
    ``objects/<name>/<version>.yaml`` source winning, so a promoted object never
    appears twice while its legacy flat file still exists.
    """
    root = find_library_root(settings, cwd=cwd)
    registry = PresetRegistry.from_library_root(root, cwd=cwd)
    warnings: list[str] = []
    found: list[tuple[Path, LibraryEntry]] = []
    for path in library_paths(root):
        try:
            found.append((path, load_entry(path, cwd=cwd, registry=registry)))
        except RecipeParseError as exc:
            warnings.append(f"{project_relative(path, cwd=cwd)}: {exc.message}")
    by_key: dict[tuple[str, str], tuple[Path, LibraryEntry]] = {}
    for path, entry in found:
        key = (entry.name, entry.version)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = (path, entry)
            continue
        existing_versioned = is_versioned_object(existing[0], root)
        candidate_versioned = is_versioned_object(path, root)
        if candidate_versioned and not existing_versioned:
            by_key[key] = (path, entry)
            loser = existing[0]
        else:
            loser = path
        warnings.append(
            f"{project_relative(loser, cwd=cwd)}: object-duplicate-name: "
            f"{entry.name}@{entry.version} is provided by more than one file"
        )
    entries = [entry for _path, entry in sorted(by_key.values(), key=lambda item: item[0])]
    return entries, warnings


def _looks_like_path(source: str) -> bool:
    return source.endswith((".yaml", ".yml")) or os.sep in source or "/" in source


def resolve_recipe_path(source: str, settings: Settings, *, cwd: Path | None = None) -> Path:
    """Resolve a name, ``name@VERSION`` pin, or explicit path.

    Explicit paths keep precedence. A bare name resolves to the highest
    versioned object when one exists, otherwise to a legacy flat recipe. A
    ``name@MAJOR.MINOR.PATCH`` pin resolves only the exact versioned file.
    """
    base = cwd or Path.cwd()
    if _looks_like_path(source):
        candidate = Path(source)
        if not candidate.is_absolute():
            candidate = base / candidate
        if candidate.is_file():
            return candidate.resolve()
        raise NotFoundError(
            "recipe-not-found",
            f"Recipe file {source!r} does not exist.",
            location={"recipe": source, "path": ""},
            remedy="Check the path or pass a library creature name instead.",
        )

    root = find_library_root(settings, cwd=cwd)
    match = VERSIONED_OBJECT_RE.match(source)
    if match:
        name, version = match.group("name"), match.group("version")
        candidate = root / "objects" / name / f"{version}.yaml"
        if candidate.is_file():
            return candidate.resolve()
        alternatives = (
            sorted((root / "objects" / name).glob("*.yaml"))
            if candidate.parent.is_dir()
            else []
        )
        raise NotFoundError(
            "recipe-not-found",
            f"No object {name!r} has version {version!r}.",
            location={"recipe": source, "path": ""},
            expected=[path.stem for path in alternatives],
            actual=version,
            remedy="Pin an available version or run `beastforge objects list`.",
        )
    if "@" in source:
        raise UsageError(
            "usage-error",
            f"Invalid object reference {source!r}.",
            remedy="Use name@MAJOR.MINOR.PATCH, such as wheel@1.0.0.",
        )

    versioned = (
        sorted((root / "objects" / source).glob("*.yaml"))
        if (root / "objects" / source).is_dir()
        else []
    )
    versioned = [path for path in versioned if path.is_file()]
    if versioned:
        highest = max(versioned, key=lambda path: version_key(path.stem))
        return highest.resolve()

    matches: list[Path] = []
    for path in library_paths(root):
        if path.stem == source:
            matches.append(path)
    if not matches:
        raise NotFoundError(
            "recipe-not-found",
            f"No creature named {source!r} exists in the library.",
            location={"recipe": source, "path": ""},
            remedy="Run `beastforge list` to see available creatures.",
        )
    if len(matches) > 1:
        locations = ", ".join(project_relative(path, cwd=cwd) for path in matches)
        raise NotFoundError(
            "ambiguous-name",
            f"Creature name {source!r} matches more than one recipe: {locations}.",
            location={"recipe": source, "path": ""},
            remedy="Pass the explicit recipe path instead of the bare name.",
        )
    return matches[0].resolve()
