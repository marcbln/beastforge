"""Filesystem adapter for the versioned object library.

Each object version is one file at ``<library>/objects/<name>/<version>.yaml``.
Legacy flat recipes at ``<library>/<category>/<name>.yaml`` keep working until
they are promoted. The scan is sorted, duplicate ``(name, version)`` pairs are
warnings (the versioned source wins), and malformed files never crash the scan.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from beastforge.model.errors import BeastforgeError
from beastforge.model.loader import RecipeParseError, load_yaml_document, parse_recipe
from beastforge.model.object import Instance, ObjectRef
from beastforge.model.recipe import Recipe
from beastforge.parts.registry import version_key
from beastforge.utils.canonical import canonical_json, sha256_text


@dataclass(frozen=True)
class ObjectWarning:
    """A non-fatal scan problem (unreadable, mismatched, duplicate or shadowed)."""

    path: str
    message: str

    def to_json(self) -> dict[str, str]:
        return {"path": self.path, "message": self.message}


@dataclass
class ObjectDocument:
    """One parsed object version plus its source identity."""

    name: str
    version: str
    path: str
    sha256: str
    recipe: Recipe
    document: dict[str, Any]
    versioned: bool
    declared: bool
    source_path: Path = field(default_factory=Path)

    def to_json(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "path": self.path,
            "sha256": self.sha256,
            "versioned": self.versioned,
            "declared": self.declared,
            "description": self.recipe.meta.description,
            "category": self.recipe.meta.category,
            "tags": list(self.recipe.meta.tags),
        }


class ObjectRegistry:
    """An in-memory view of every object version in a library."""

    def __init__(self, root: Path | None, *, cwd: Path | None = None) -> None:
        self.root = root
        self.cwd = cwd
        self.objects: dict[tuple[str, str], ObjectDocument] = {}
        self.warnings: list[ObjectWarning] = []
        self.errors: dict[tuple[str, str], str] = {}
        self._scan()

    @classmethod
    def from_library_root(cls, library_root: Path | None, *, cwd: Path | None = None):
        """Build a registry rooted at a ``library/`` directory."""
        return cls(library_root, cwd=cwd)

    def _label(self, path: Path) -> str:
        base = (self.cwd or Path.cwd()).resolve()
        try:
            return str(path.resolve().relative_to(base))
        except ValueError:
            return str(path.resolve())

    def _scan(self) -> None:
        if self.root is None or not self.root.is_dir():
            return
        versioned_paths = sorted(
            set(self.root.glob("objects/*/*.yaml")) | set(self.root.glob("objects/*/*.yml"))
        )
        legacy_paths = sorted(set(self.root.glob("*/*.yaml")) | set(self.root.glob("*/*.yml")))
        versioned_names: set[str] = set()
        for path in versioned_paths:
            if not path.is_file():
                continue
            doc = self._load(path, versioned=True)
            if doc is None:
                continue
            versioned_names.add(doc.name)
            self._insert(doc)
        for path in legacy_paths:
            if not path.is_file():
                continue
            doc = self._load(path, versioned=False)
            if doc is None:
                continue
            if doc.name in versioned_names:
                self.warnings.append(
                    ObjectWarning(
                        path=doc.path,
                        message=(
                            f"object-name-shadowed: {doc.name!r} is provided by the "
                            "versioned objects/ store; the legacy file is ignored"
                        ),
                    )
                )
                continue
            self._insert(doc)
        self.warnings.sort(key=lambda item: (item.path, item.message))

    def _load(self, path: Path, *, versioned: bool) -> ObjectDocument | None:
        label = self._label(path)
        try:
            document = load_yaml_document(path, recipe_label=label)
            recipe = parse_recipe(document, recipe_label=label)
        except (RecipeParseError, ValidationError, BeastforgeError) as exc:
            message = getattr(exc, "message", str(exc))
            self.warnings.append(
                ObjectWarning(path=label, message=f"object-file-invalid: {message}")
            )
            return None
        if versioned:
            directory = path.parent.name
            stem = path.stem
            if recipe.meta.name != directory:
                self.warnings.append(
                    ObjectWarning(
                        path=label,
                        message=(
                            f"object-file-invalid: name {recipe.meta.name!r} does not match "
                            f"directory {directory!r}"
                        ),
                    )
                )
                return None
            if recipe.meta.version != stem:
                self.warnings.append(
                    ObjectWarning(
                        path=label,
                        message=(
                            f"object-file-invalid: version {recipe.meta.version!r} does not "
                            f"match filename {stem!r}"
                        ),
                    )
                )
                return None
        canonical = canonical_json(document, trailing_newline=False)
        return ObjectDocument(
            name=recipe.meta.name,
            version=recipe.meta.version,
            path=label,
            sha256=sha256_text(canonical),
            recipe=recipe,
            document=dict(document),
            versioned=versioned,
            declared=recipe.object is not None,
            source_path=path,
        )

    def _insert(self, doc: ObjectDocument) -> None:
        key = (doc.name, doc.version)
        existing = self.objects.get(key)
        if existing is None:
            self.objects[key] = doc
            return
        # A versioned source always wins over a legacy file.
        if doc.versioned and not existing.versioned:
            self.objects[key] = doc
            loser = existing
        else:
            loser = doc
        message = (
            f"object-duplicate-name: {doc.name}@{doc.version} is provided by more than one file"
        )
        self.warnings.append(ObjectWarning(path=loser.path, message=message))
        self.errors[key] = message

    # -- lookups ---------------------------------------------------------
    def get(self, name: str, version: str) -> ObjectDocument | None:
        """Return one exact object version, or ``None``."""
        return self.objects.get((name, version))

    def versions(self, name: str) -> list[str]:
        """Return a name's versions in ascending numeric order."""
        values = [version for (object_name, version) in self.objects if object_name == name]
        return sorted(set(values), key=version_key)

    def names(self) -> list[str]:
        """Return object names in sorted order."""
        return sorted({name for (name, _version) in self.objects})

    def all_objects(self) -> list[ObjectDocument]:
        """Return every object version sorted by ``(name, semver)``."""
        return sorted(
            self.objects.values(),
            key=lambda doc: (doc.name, version_key(doc.version)),
        )

    def declares_interface(self, name: str, version: str) -> bool:
        """Return whether the exact version declares an ``object`` block."""
        doc = self.get(name, version)
        return bool(doc is not None and doc.declared)

    def documents_for(self, instances: list[Instance] | None) -> list[dict[str, Any]]:
        """Return every recursively pinned object document in canonical order."""
        keys: set[tuple[str, str]] = set()

        def visit(items: list[Instance] | None) -> None:
            for instance in items or []:
                try:
                    ref = ObjectRef.parse(instance.object)
                except ValueError:
                    continue
                key = (ref.name, ref.version)
                if key in keys:
                    continue
                doc = self.get(ref.name, ref.version)
                if doc is None:
                    continue
                keys.add(key)
                visit(doc.recipe.instances)

        visit(instances)
        documents: list[dict[str, Any]] = []
        for key in sorted(keys, key=lambda item: (item[0], version_key(item[1]))):
            doc = self.objects.get(key)
            if doc is not None:
                documents.append(dict(doc.document))
        return documents


__all__ = ["ObjectDocument", "ObjectRegistry", "ObjectWarning"]
