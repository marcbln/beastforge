"""Pydantic model for the character document (the human/AI authoring contract).

The document is deliberately small and stable: it never contains geometry,
bones, or clip data. Everything else is a deterministic projection of the base
recipe in :mod:`beastforge.character.compile`.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CharacterMeta(BaseModel):
    """Identity fields of a character document."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1"] = "1"
    name: str
    description: str = ""
    base: str
    version: str = "1.0.0"
    tags: list[str] = Field(default_factory=list)
    seed: int | None = None


class CharacterDocument(CharacterMeta):
    """A base fighter plus semantic overrides.

    ``sliders`` maps a catalog id to a number; ``options`` maps an enum id to a
    string; ``palette`` maps a role to a ``#rrggbb`` colour. Unknown keys are a
    compile error, not silently ignored, so a typo never produces a mystery
    render.
    """

    sliders: dict[str, float] = Field(default_factory=dict)
    options: dict[str, str] = Field(default_factory=dict)
    palette: dict[str, str] = Field(default_factory=dict)

    def to_document(self) -> dict[str, Any]:
        """Return the serialised document with stable key order."""
        return self.model_dump(mode="json", exclude_none=True)


__all__ = ["CharacterDocument", "CharacterMeta"]
