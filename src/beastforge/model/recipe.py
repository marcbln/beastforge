"""Pydantic v2 recipe models (the inert authoring contract).

The models forbid unknown keys at every level. Structural typing is deliberately
permissive for fields whose *semantic* rejection has a stable finding code
(surface mode, identifiers, ranges); the validation gate owns those checks.

``instances[]`` is the spatial composition axis: a referenced whole object keeps
its own root, skeleton and mesh. It counts as geometry, exactly like
``surfaces``, ``parts`` and ``boxes``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from beastforge.model.object import Instance, ObjectInterface

if TYPE_CHECKING:
    from beastforge.model.parts import PartInstance

Vec2 = Annotated[list[float], Field(min_length=2, max_length=2)]
Vec3 = Annotated[list[float], Field(min_length=3, max_length=3)]
Quat = Annotated[list[float], Field(min_length=4, max_length=4)]


class StrictModel(BaseModel):
    """Base model: reject unknown keys everywhere (research D6)."""

    model_config = ConfigDict(extra="forbid")


class Transform(StrictModel):
    """A bone's rest transform, relative to its parent."""

    translation: Vec3
    rotation: Quat
    scale: Vec3 = Field(default_factory=lambda: [1.0, 1.0, 1.0])


class Bone(StrictModel):
    """One named joint in the skeleton."""

    name: str
    parent: str | None
    rest: Transform


class Chain(StrictModel):
    """An ordered, contiguous parent-to-child run of bones."""

    name: str
    bones: Annotated[list[str], Field(min_length=1)]


class Skeleton(StrictModel):
    """The articulation hierarchy; the skeleton is declared before surfaces."""

    root: str
    bones: Annotated[list[Bone], Field(min_length=1)]
    chains: list[Chain] = Field(default_factory=list)


class Taper(StrictModel):
    """Linear radius multiplier from the start to the end of a sweep."""

    start: float
    end: float


class RadialNoise(StrictModel):
    """Seeded radial displacement applied during sweep construction."""

    amplitude: float = 0.0
    frequency: float = 1.0
    seed: int = 0


class Modifiers(StrictModel):
    """Deterministic silhouette modifiers (FR-019)."""

    taper: Taper | None = None
    twist: float = 0.0
    radial_noise: RadialNoise | None = None
    squash: Vec3 = Field(default_factory=lambda: [1.0, 1.0, 1.0])
    scale: Vec3 = Field(default_factory=lambda: [1.0, 1.0, 1.0])


class RadiusProfile(StrictModel):
    """A linear radius profile along a surface."""

    start: float
    end: float


class Silhouette(StrictModel):
    """One or more closed 2D rings used as an extruded cross-section.

    Set exactly one of ``points`` or ``path``. ``points`` are metres and the
    polygon is implicitly closed (do not repeat the first point); ``samples`` >
    0 resamples them as a closed centripetal Catmull-Rom spline. ``path`` is an
    SVG-style command string (``M/L/H/V/C/S/Q/T/A/Z``, absolute or relative);
    for a path, ``samples`` is the flattening steps per curve segment (0 uses
    12). The first subpath is the outer ring and the rest are holes; nesting is
    resolved by containment, so an island inside a hole is legal too.
    """

    points: Annotated[list[list[float]], Field(min_length=3)] | None = None
    path: str | None = None
    samples: int = 0


class Outline(Silhouette):
    """A silhouette placed in a named plane (``mode: extrude``)."""

    plane: Literal["XY", "XZ", "YZ"] = "XY"


class ScaleRange(StrictModel):
    """A linear 2D scale profile applied to every cross-section."""

    start: Vec2 = Field(default_factory=lambda: [1.0, 1.0])
    end: Vec2 = Field(default_factory=lambda: [1.0, 1.0])


class Axis(StrictModel):
    """The path the cross-sections follow through the extrusion.

    Points are ``[u, v, w]`` in the outline's own frame: ``u`` and ``v`` lie in
    the outline plane and ``w`` runs along its normal. The first point is the
    centre of the start cap and the last point is the centre of the end cap.
    ``samples`` > 0 resamples the waypoints as a Catmull-Rom path with that many
    cross-sections (0 keeps the waypoints as-is).
    """

    points: Annotated[list[Vec3], Field(min_length=2)]
    samples: int = 0


class Station(StrictModel):
    """A cross-section along the extrusion: silhouette and/or 2D scale.

    An omitted ``outline`` inherits the previous station (and the surface
    ``outline`` before the first one); an omitted ``scale`` inherits the
    previous station's scale, starting at ``[1, 1]``. ``at`` is the normalised
    arc-length position along the axis (0 start, 1 end); omitted stations are
    spaced evenly. A station silhouette has no plane of its own; it uses the
    surface outline's plane.
    """

    at: float | None = None
    outline: Silhouette | None = None
    scale: Vec2 | None = None


class Surface(StrictModel):
    """A skinned body region bound to bones at construction time."""

    name: str
    mode: str = "sweep"
    kind: str
    bones: Annotated[list[str], Field(min_length=1)]
    rigid_bone: str | None = None
    rings: int = 1
    segments: int = 1
    radius: RadiusProfile | Annotated[list[float], Field(min_length=1)] | None = None
    blend: float = 0.25
    modifiers: Modifiers = Field(default_factory=Modifiers)
    material: str | None = None
    # ``mode: extrude`` only: a closed outline swept through ``depth`` or along
    # ``axis``, optionally morphed and scaled from station to station.
    outline: Outline | None = None
    outline_end: Silhouette | None = None
    stations: Annotated[list[Station], Field(min_length=2)] | None = None
    scale: ScaleRange | None = None
    axis: Axis | None = None
    depth: float | None = None
    center: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    rotation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])


class Box(StrictModel):
    """A closed box primitive for static props and simple hard-surface parts.

    ``center`` and ``size`` are metres in the bound bone's local space;
    ``rotation`` is degrees applied X, then Y, then Z. Boxes carry one joint
    influence at weight 1.0, so they follow a bone but never deform.
    """

    name: str
    bone: str
    center: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    size: Vec3
    rotation: Vec3 = Field(default_factory=lambda: [0.0, 0.0, 0.0])
    material: str | None = None


class Material(StrictModel):
    """A reference to a texforge texture recipe (never a path)."""

    name: str
    texture: str
    params: dict[str, Any] = Field(default_factory=dict)
    size: str = "512x512"
    slot: str = "baseColor"
    metallic: float = 0.0
    roughness: float = 0.8


class Event(StrictModel):
    """A gameplay cue inside a clip; time is in seconds or integer 60 Hz ticks."""

    name: str
    time: float | None = None
    ticks: int | None = None


class Clip(StrictModel):
    """A clip declaration: one closed-registry generator plus timing metadata."""

    name: str
    generator: str
    duration: float | None = None
    ticks: int | None = None
    loop: bool = False
    params: dict[str, Any] = Field(default_factory=dict)
    events: list[Event] = Field(default_factory=list)


class Socket(StrictModel):
    """A named attachment point on a bone."""

    name: str
    bone: str
    offset: Vec3


class Volume(StrictModel):
    """A hit, weak-point, or collision proxy."""

    name: str
    role: str
    center: Vec3
    extents: Annotated[list[float], Field(min_length=3, max_length=3)]
    bone: str | None = None


class Phase(StrictModel):
    """A named boss-phase threshold, as a fraction of max health."""

    name: str
    threshold: float


class Orientation(StrictModel):
    """The only accepted orientation in v1."""

    up: str = "Y"
    forward: str = "-Z"


class Meta(StrictModel):
    """Catalog identity for one creature."""

    name: str
    description: str
    category: Literal["boss", "fighter", "quadruped", "swarm", "prop", "other"]
    medium: Literal["land", "water", "air", "space"] = "land"
    tags: list[str] = Field(default_factory=list)
    author: str | None = None
    tested_with: str
    version: str
    units: str = "m"
    orientation: Orientation = Field(default_factory=Orientation)


class Param(StrictModel):
    """One declared recipe knob."""

    name: str
    type: Literal["int", "float", "bool", "enum", "string"]
    default: Any
    min: float | None = None
    max: float | None = None
    values: list[Any] | None = None
    unit: Literal["m", "rad", "deg", "s", "count", "ratio"] | None = None
    description: str


class Budgets(StrictModel):
    """Measured-value ceilings; exceeding one is a gate failure (FR-028)."""

    vertices: int = 20000
    bones: int = 64
    triangles: int = 60000
    max_clip_ticks: int = 600
    max_instance_depth: int = 4


class Recipe(StrictModel):
    """The complete declarative description of one creature or prop.

    ``surfaces`` and ``clips`` may be empty: an asset can be assembled entirely
    from part presets, box primitives or spatial instances, and an
    anatomy-neutral asset may have no authored clips. At least one of
    ``surfaces`` / ``parts`` / ``boxes`` / ``instances`` is required, enforced by
    the gate.
    """

    meta: Meta
    object: ObjectInterface | None = None
    params: list[Param] = Field(default_factory=list)
    budgets: Budgets = Field(default_factory=Budgets)
    skeleton: Skeleton
    surfaces: list[Surface] = Field(default_factory=list)
    parts: list[PartInstance] = Field(default_factory=list)
    boxes: list[Box] = Field(default_factory=list)
    instances: list[Instance] = Field(default_factory=list)
    materials: list[Material] = Field(default_factory=list)
    clips: list[Clip] = Field(default_factory=list)
    sockets: list[Socket] = Field(default_factory=list)
    volumes: Annotated[list[Volume], Field(min_length=1)]
    phases: list[Phase] = Field(default_factory=list)


class ResolvedRecipe(StrictModel):
    """The pure, hashable build input (data-model §12)."""

    recipe: Recipe
    recipe_path: str
    recipe_sha256: str
    resolved_params: dict[str, Any]
    seed: str
    tool_version: str
