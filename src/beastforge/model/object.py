"""Object interface, spatial instance, and motion-channel models.

The declared models are inert and reject unknown keys at every level. The
resolved ``MotionChannel`` and ``ResolvedInstance`` shapes are the build-time
projection consumed by the manifest, the GLB writer and the catalog.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]

IDENTIFIER_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$")
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+$")
MAX_IDENTIFIER = 64


class StrictModel(BaseModel):
    """Base model: reject unknown keys everywhere."""

    model_config = ConfigDict(extra="forbid")


class ObjectRef(StrictModel):
    """A pinned pointer from one object to another (``name@MAJOR.MINOR.PATCH``)."""

    name: str
    version: str
    raw: str

    @classmethod
    def parse(cls, raw: str) -> ObjectRef:
        """Parse the authored reference grammar exactly, or raise ``ValueError``."""
        if not isinstance(raw, str) or raw.count("@") != 1:
            raise ValueError(f"object reference {raw!r} must be exactly name@MAJOR.MINOR.PATCH")
        name, version = raw.split("@", 1)
        if (
            not name
            or len(name) > MAX_IDENTIFIER
            or not IDENTIFIER_RE.match(name)
            or not VERSION_RE.match(version)
        ):
            raise ValueError(f"object reference {raw!r} must be exactly name@MAJOR.MINOR.PATCH")
        return cls(name=name, version=version, raw=raw)


class ObjectBounds(StrictModel):
    """An explicit axis-aligned bounding box in the object's local frame."""

    min: Vec3
    max: Vec3


class ObjectInterface(StrictModel):
    """The declared promises of one object version."""

    origin: Vec3
    up: str = "Y"
    forward: str = "-Z"
    unit: str = "m"
    bounds: Literal["auto"] | ObjectBounds = "auto"
    subobjects: list[str]


class SubObject(StrictModel):
    """One stable, detachable primitive of an object."""

    id: str
    primitive: int


class InstanceTransform(StrictModel):
    """A rest transform applied in the attachment frame."""

    translation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    scale: Vec3 = Field(default_factory=lambda: [1.0, 1.0, 1.0])


class Attachment(StrictModel):
    """How a spatial child is attached to its parent."""

    mode: Literal["world", "socket", "bone"] = "world"
    socket: str | None = None
    bone: str | None = None


class Motion(StrictModel):
    """One declared motion channel on a spatial instance."""

    name: str
    mode: Literal["spin", "yaw", "oscillate"]
    axis: Vec3
    default_rate: float
    amplitude: float | None = None
    phase: float = 0.0


class Instance(StrictModel):
    """One spatial placement of a referenced object version."""

    name: str
    object: str
    attach: Attachment = Field(default_factory=Attachment)
    transform: InstanceTransform = Field(default_factory=InstanceTransform)
    overrides: dict[str, Any] = Field(default_factory=dict)
    motion: list[Motion] = Field(default_factory=list)


class MotionChannelRange(StrictModel):
    """The published bounded range of a motion channel."""

    min: float
    max: float


class MotionChannel(StrictModel):
    """A resolved motion channel evaluated on global time."""

    address: str
    name: str
    node: str
    kind: Literal["spin", "yaw", "oscillate"]
    mode: Literal["rotation"] = "rotation"
    axis: Vec3
    unbounded: bool
    range: MotionChannelRange | None = None
    default: float = 0.0
    defaultRate: float
    phase: float = 0.0
    units: Literal["deg"] = "deg"
    timebase: Literal["global"] = "global"


@dataclass
class ResolvedInstance:
    """One built spatial child, resolved recursively (data-model §9)."""

    path: str
    name: str
    object: ObjectRef
    attach: Attachment
    transform: InstanceTransform
    built: Any = None
    fingerprint: str = ""
    world_matrix: Any = None
    motion: list[MotionChannel] = field(default_factory=list)
    subobjects: list[SubObject] = field(default_factory=list)
    sockets: list[dict[str, Any]] = field(default_factory=list)
    volumes: list[dict[str, Any]] = field(default_factory=list)
    bounds_min: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    bounds_max: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    textures: list[Any] = field(default_factory=list)
    children: list[ResolvedInstance] = field(default_factory=list)


__all__ = [
    "Attachment",
    "IDENTIFIER_RE",
    "Instance",
    "InstanceTransform",
    "MAX_IDENTIFIER",
    "Motion",
    "MotionChannel",
    "MotionChannelRange",
    "ObjectBounds",
    "ObjectInterface",
    "ObjectRef",
    "ResolvedInstance",
    "SubObject",
    "VERSION_RE",
    "Vec3",
]
