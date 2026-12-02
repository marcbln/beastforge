"""Per-creature locomotion medium and the physics profile derived from it.

A recipe declares ``meta.medium``; the manifest publishes the derived profile so a
game runtime never has to guess whether gravity applies to a creature. The mapping
is data, not behaviour: one closed table, no per-recipe overrides, byte-identical
output for the same medium.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Medium = Literal["land", "water", "air", "space"]
Locomotion = Literal["gait", "swim", "hover"]

MEDIUMS: tuple[Medium, ...] = ("land", "water", "air", "space")


@dataclass(frozen=True)
class MediumProfile:
    """The runtime physics a medium implies (SI units, world Y up)."""

    medium: Medium
    gravity: tuple[float, float, float]
    drag: float
    locomotion: Locomotion

    def as_dict(self) -> dict[str, object]:
        """Return the manifest-shaped mapping."""
        return {
            "medium": self.medium,
            "gravity": [float(value) for value in self.gravity],
            "drag": float(self.drag),
            "locomotion": self.locomotion,
        }


# Net downward acceleration a runtime should apply. Water is buoyancy-reduced and
# heavily damped; space is free fall without a down vector. These are gameplay
# numbers, not a physics simulation: readable arcs beat exact constants.
PROFILES: dict[Medium, MediumProfile] = {
    "land": MediumProfile("land", (0.0, -9.81, 0.0), 0.0, "gait"),
    "water": MediumProfile("water", (0.0, -2.0, 0.0), 2.4, "swim"),
    "air": MediumProfile("air", (0.0, -9.81, 0.0), 0.35, "hover"),
    "space": MediumProfile("space", (0.0, 0.0, 0.0), 0.0, "hover"),
}


def profile_for(medium: Medium) -> MediumProfile:
    """Return the closed-table profile for a medium (``land`` when unknown)."""
    return PROFILES.get(medium, PROFILES["land"])


__all__ = ["Locomotion", "MEDIUMS", "Medium", "MediumProfile", "PROFILES", "profile_for"]
