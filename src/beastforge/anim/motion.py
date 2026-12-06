"""Pure motion-channel evaluation on global time (ADR 261206-15).

Motion declared on ``instances[].motion`` is a control channel, not baked
animation. ``angle(channel, t)`` is a pure function of global seconds; the GLB
carries no track and a runtime may override the rate without re-baking.
"""

from __future__ import annotations

import math
from typing import Any

from beastforge.model.object import MotionChannel

TWO_PI = 2.0 * math.pi


def _field(channel: Any, name: str, default: Any = None) -> Any:
    if isinstance(channel, dict):
        return channel.get(name, default)
    return getattr(channel, name, default)


def angle(channel: MotionChannel | dict[str, Any], t: float) -> float:
    """Return the channel angle in degrees at global time ``t`` seconds."""
    kind = _field(channel, "kind") or _field(channel, "mode")
    if kind == "rotation":
        kind = _field(channel, "kind")
    rate = float(_field(channel, "defaultRate", _field(channel, "default_rate", 0.0)))
    phase = float(_field(channel, "phase", 0.0))
    if kind == "spin" or kind == "yaw":
        return phase + rate * float(t)
    if kind == "oscillate":
        amplitude = float(_field(channel, "amplitude", 0.0))
        return amplitude * math.sin(TWO_PI * (rate * float(t) + phase / 360.0))
    raise ValueError(f"unsupported motion kind {kind!r}")


def evaluate_channels(
    channels: list[MotionChannel] | list[dict[str, Any]], t: float
) -> list[tuple[str, float]]:
    """Return ``(address, angle)`` for every channel at global time ``t``."""
    return [(str(_field(channel, "address")), angle(channel, t)) for channel in channels]


__all__ = ["angle", "evaluate_channels"]
