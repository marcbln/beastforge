"""Character studio: semantic sliders on top of the recipe generator.

A *character* is a small, stable document (``characters/<name>.character.yaml``)
that names a base fighter recipe plus a handful of human-readable sliders,
palette roles, and options. Compiling a character is a pure projection onto the
base recipe: skeleton proportions, part overrides, hair geometry, and material
colours. The compiled output is a normal beastforge recipe, so render, validate,
showroom, the viewer, and the game's bake script keep working unchanged.

Public surface:

- :mod:`beastforge.character.catalog` — the closed slider vocabulary.
- :mod:`beastforge.character.compile` — character + base recipe -> recipe.
- :mod:`beastforge.character.store` — the on-disk character library.
- :mod:`beastforge.character.studio` — the loopback editor and HTTP API.
"""

from __future__ import annotations

from beastforge.character.catalog import CATALOG, catalog_document
from beastforge.character.compile import CompileOutcome, compile_character
from beastforge.character.model import CharacterDocument
from beastforge.character.store import CharacterStore

__all__ = [
    "CATALOG",
    "CharacterDocument",
    "CharacterStore",
    "CompileOutcome",
    "catalog_document",
    "compile_character",
]
