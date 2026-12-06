"""Manifest assembly (ADR 261114-1, data-model §14)."""

from __future__ import annotations

from typing import Any

from beastforge.anim.bake import BakedClip
from beastforge.export.gltf import TextureImage
from beastforge.geometry.mesh import Mesh
from beastforge.model.findings import CORE_CLIPS
from beastforge.model.manifest import (
    Bounds,
    Manifest,
    ManifestAttachment,
    ManifestBudgets,
    ManifestClip,
    ManifestControl,
    ManifestControlRange,
    ManifestCreature,
    ManifestEnvironment,
    ManifestEvent,
    ManifestInstance,
    ManifestInstanceMotion,
    ManifestInstanceTransform,
    ManifestJoint,
    ManifestMaterial,
    ManifestMotionChannel,
    ManifestMotionRange,
    ManifestObject,
    ManifestPart,
    ManifestPhase,
    ManifestProvenance,
    ManifestSkeleton,
    ManifestSocket,
    ManifestSubObject,
    ManifestTexture,
    ManifestVolume,
    Playback,
)
from beastforge.model.medium import profile_for
from beastforge.model.object import MotionChannel, ResolvedInstance
from beastforge.model.parts import ResolvedPart
from beastforge.model.recipe import Clip, Event, Recipe
from beastforge.rig.skeleton import BuiltSkeleton
from beastforge.validation.objects import project_interface


def event_time(event: Event) -> float | None:
    """Resolve an event time in seconds from ``time`` or integer ``ticks``."""
    if event.ticks is not None:
        return event.ticks / 60.0
    if event.time is not None:
        return float(event.time)
    return None


def ordered_clips(clips: list[Clip]) -> list[Clip]:
    """Reserved core clips first, then extras sorted by name."""
    by_name = {clip.name: clip for clip in clips}
    ordered = [by_name[name] for name in CORE_CLIPS if name in by_name]
    ordered.extend(
        sorted((clip for clip in clips if clip.name not in CORE_CLIPS), key=lambda c: c.name)
    )
    return ordered


def _scalar(value: Any) -> str | int | float | bool | None:
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def manifest_json(manifest: Manifest) -> dict[str, Any]:
    """Return the schema-shaped manifest mapping.

    ``parent`` is required-but-nullable, while ``volumes[].bone`` is optional:
    emit the former as ``null`` and omit the latter when absent. The 1.3
    additions follow the contract omission rules so legacy manifests stay
    byte-identical apart from the schema version.
    """
    payload = manifest.model_dump(mode="json")
    for volume in payload.get("volumes", []):
        if volume.get("bone") is None:
            volume.pop("bone", None)
    for part in payload.get("parts", []):
        for control in part.get("controls", []):
            if control.get("range") is None:
                control.pop("range", None)
    if payload.get("object") is None:
        payload.pop("object", None)
    if not payload.get("instances"):
        payload.pop("instances", None)
    else:
        for instance in payload["instances"]:
            _omit_instance_fields(instance)
    if not payload.get("motionChannels"):
        payload.pop("motionChannels", None)
    else:
        for channel in payload["motionChannels"]:
            if channel.get("range") is None:
                channel.pop("range", None)
    return payload


def _omit_instance_fields(instance: dict[str, Any]) -> None:
    attach = instance.get("attach", {})
    for key in ("socket", "bone"):
        if attach.get(key) is None:
            attach.pop(key, None)
    if not instance.get("instances"):
        instance.pop("instances", None)
    else:
        for child in instance["instances"]:
            _omit_instance_fields(child)


def _manifest_instance(node: ResolvedInstance) -> ManifestInstance:
    return ManifestInstance(
        path=node.path,
        object=node.object.name,
        version=node.object.version,
        fingerprint=node.fingerprint,
        attach=ManifestAttachment(
            mode=node.attach.mode, socket=node.attach.socket, bone=node.attach.bone
        ),
        transform=ManifestInstanceTransform(
            translation=[float(value) for value in node.transform.translation],
            rotation=[float(value) for value in node.transform.rotation],
            scale=[float(value) for value in node.transform.scale],
        ),
        bounds=Bounds(
            min=[float(value) for value in node.bounds_min],
            max=[float(value) for value in node.bounds_max],
        ),
        subobjects=[
            ManifestSubObject(id=sub.id, primitive=sub.primitive) for sub in node.subobjects
        ],
        sockets=[
            ManifestSocket(
                name=str(socket["name"]),
                target=str(socket["target"]),
                offset=[float(value) for value in socket["offset"]],
            )
            for socket in node.sockets
        ],
        motion=[
            ManifestInstanceMotion(
                address=channel.address,
                kind=channel.kind,
                axis=[float(value) for value in channel.axis],
                defaultRate=channel.defaultRate,
                phase=channel.phase,
            )
            for channel in node.motion
        ],
        instances=[_manifest_instance(child) for child in node.children],
    )


def _motion_channels(nodes: list[ResolvedInstance]) -> list[ManifestMotionChannel]:
    channels: list[ManifestMotionChannel] = []
    for node in nodes:
        for channel in node.motion:
            channels.append(_motion_channel(channel))
        channels.extend(_motion_channels(node.children))
    return channels


def _motion_channel(channel: MotionChannel) -> ManifestMotionChannel:
    return ManifestMotionChannel(
        address=channel.address,
        name=channel.name,
        node=channel.node,
        kind=channel.kind,
        axis=[float(value) for value in channel.axis],
        unbounded=channel.unbounded,
        range=ManifestMotionRange(min=channel.range.min, max=channel.range.max)
        if channel.range is not None
        else None,
        default=channel.default,
        defaultRate=channel.defaultRate,
        phase=channel.phase,
    )


def build_manifest(
    *,
    recipe: Recipe,
    recipe_path: str,
    recipe_sha256: str,
    resolved_params: dict[str, Any],
    skeleton: BuiltSkeleton,
    mesh: Mesh,
    baked_clips: list[BakedClip],
    textures: list[TextureImage],
    tool_version: str,
    texforge_version: str,
    parts: list[ResolvedPart] | None = None,
    instances: list[ResolvedInstance] | None = None,
    world_bounds: tuple[Any, Any] | None = None,
) -> Manifest:
    """Assemble the canonical manifest model for one built creature."""
    profile = profile_for(recipe.meta.medium)
    recipe_by_clip = {clip.name: clip for clip in recipe.clips}
    ordered = [clip for clip in baked_clips if clip.name in recipe_by_clip]
    ordered += sorted(
        (clip for clip in baked_clips if clip.name not in recipe_by_clip),
        key=lambda clip: clip.name,
    )
    by_core = {clip.name: clip for clip in ordered}
    clips_model: list[BakedClip] = []
    for core in CORE_CLIPS:
        if core in by_core:
            clips_model.append(by_core.pop(core))
    clips_model.extend(sorted(by_core.values(), key=lambda clip: clip.name))

    clips: list[ManifestClip] = []
    events: list[ManifestEvent] = []
    for baked in clips_model:
        clips.append(
            ManifestClip(
                name=baked.name,
                duration=baked.duration,
                loop=baked.loop,
                generator=baked.generator,
                source=baked.source,
            )
        )
        declared = recipe_by_clip.get(baked.name)
        if declared is None:
            continue
        for event in declared.events:
            time = event_time(event)
            if time is None:
                continue
            events.append(ManifestEvent(clip=baked.name, time=time, name=event.name))

    texture_by_material = {texture.material: texture for texture in textures}
    materials: list[ManifestMaterial] = []
    for material in recipe.materials:
        texture = texture_by_material.get(material.name)
        if texture is None:
            continue
        materials.append(
            ManifestMaterial(
                name=material.name,
                slot="baseColor",
                texture=ManifestTexture(
                    recipe=texture.recipe,
                    params=dict(texture.params),
                    size=texture.size,
                    sha256=texture.sha256,
                ),
                metallic=float(material.metallic),
                roughness=float(material.roughness),
            )
        )

    bounds_min, bounds_max = mesh.bounds()
    if world_bounds is not None:
        bounds_min, bounds_max = world_bounds
    resolved = instances or []
    built_names = [surface_range.name for surface_range in mesh.surfaces]
    interface = project_interface(
        recipe,
        bounds_min=[float(value) for value in bounds_min],
        bounds_max=[float(value) for value in bounds_max],
        built_names=built_names,
    )
    manifest_object = (
        ManifestObject(
            origin=[float(value) for value in interface["origin"]],
            up=interface["up"],
            forward=interface["forward"],
            unit=interface["unit"],
            bounds=Bounds(min=interface["bounds"]["min"], max=interface["bounds"]["max"]),
            subobjects=[
                ManifestSubObject(id=item["id"], primitive=item["primitive"])
                for item in interface["subobjects"]
            ],
        )
        if interface is not None
        else None
    )
    manifest_parts = [
        ManifestPart(
            name=part.name,
            preset=part.preset,
            presetVersion=part.preset_version,
            presetSha256=part.preset_sha256,
            family=part.family,
            controls=[
                ManifestControl(
                    address=control.address,
                    name=control.name,
                    joint=control.joint,
                    axis=[float(value) for value in control.axis],
                    mode=control.mode,
                    unbounded=control.unbounded,
                    range=ManifestControlRange(min=control.range.min, max=control.range.max)
                    if control.range is not None
                    else None,
                    default=control.default,
                    units=control.units,
                )
                for control in part.controls
            ],
        )
        for part in parts or []
    ]
    return Manifest(
        schemaVersion="1.3",
        toolVersion=tool_version,
        creature=ManifestCreature(
            name=recipe.meta.name,
            category=recipe.meta.category,
            description=recipe.meta.description,
        ),
        environment=ManifestEnvironment(
            medium=profile.medium,
            gravity=[float(value) for value in profile.gravity],
            drag=float(profile.drag),
            locomotion=profile.locomotion,
        ),
        provenance=ManifestProvenance(
            recipePath=recipe_path,
            recipeSha256=recipe_sha256,
            recipeVersion=recipe.meta.version,
            resolvedParams={key: _scalar(value) for key, value in resolved_params.items()},
            toolVersion=tool_version,
            texforgeVersion=texforge_version,
        ),
        bounds=Bounds(
            min=[float(value) for value in bounds_min],
            max=[float(value) for value in bounds_max],
        ),
        suggestedScale=1.0,
        skeleton=ManifestSkeleton(
            root=skeleton.node_order[0],
            joints=[
                ManifestJoint(name=name, parent=skeleton.parent_of(name))
                for name in skeleton.node_order
            ],
        ),
        clips=clips,
        parts=manifest_parts,
        events=events,
        sockets=[
            ManifestSocket(
                name=socket.name, target=socket.bone, offset=[float(v) for v in socket.offset]
            )
            for socket in recipe.sockets
        ],
        volumes=[
            ManifestVolume(
                name=volume.name,
                role=volume.role,
                center=[float(value) for value in volume.center],
                extents=[float(value) for value in volume.extents],
                bone=volume.bone,
            )
            for volume in recipe.volumes
        ],
        phases=[
            ManifestPhase(name=phase.name, threshold=float(phase.threshold))
            for phase in recipe.phases
        ],
        materials=materials,
        playback=Playback(
            eventTimeScaling="proportional",
            warning=(
                "Changing playback rate scales every event time by the same factor; "
                "read gameplay timing from this manifest, never from baked keyframes."
            ),
        ),
        budgets=ManifestBudgets(
            vertices=mesh.vertex_count,
            bones=len(skeleton.names),
            triangles=mesh.triangle_count,
        ),
        object=manifest_object,
        instances=[_manifest_instance(node) for node in resolved],
        motionChannels=_motion_channels(resolved),
    )
