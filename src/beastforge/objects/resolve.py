"""Pure spatial-instance resolution.

The resolver turns ``recipe.instances[]`` into a tree of
:class:`~beastforge.model.object.ResolvedInstance` nodes. It never touches the
filesystem or texforge; the caller supplies the object and preset registries.
Each child is built through the existing :func:`beastforge.pipeline.prepare` with
its own digest and seed, so a wheel is byte-identical in every parent.
"""

from __future__ import annotations

import difflib
import math
from dataclasses import dataclass, field

import numpy as np

from beastforge.model.errors import BeastforgeError
from beastforge.model.findings import ValidationFinding
from beastforge.model.object import (
    Attachment,
    Instance,
    InstanceTransform,
    Motion,
    MotionChannel,
    MotionChannelRange,
    ObjectInterface,
    ResolvedInstance,
    SubObject,
)
from beastforge.model.recipe import Param, Recipe
from beastforge.objects.registry import ObjectRegistry
from beastforge.parts.registry import PresetRegistry
from beastforge.parts.resolve import resolve_parts
from beastforge.pipeline import prepare
from beastforge.rig.skeleton import BuiltSkeleton
from beastforge.validation.common import finding
from beastforge.validation.objects import AXIS_TOLERANCE, check_attachment, parse_reference


@dataclass
class InstanceResolution:
    """Resolved spatial children plus every finding produced while resolving."""

    instances: list[ResolvedInstance] = field(default_factory=list)
    findings: list[ValidationFinding] = field(default_factory=list)


def _translation(vector: list[float]) -> np.ndarray:
    matrix = np.eye(4, dtype=np.float64)
    matrix[:3, 3] = np.asarray(vector, dtype=np.float64)
    return matrix


def _rotation_x(degrees: float) -> np.ndarray:
    angle = math.radians(degrees)
    cosine, sine = math.cos(angle), math.sin(angle)
    matrix = np.eye(4, dtype=np.float64)
    matrix[1, 1], matrix[1, 2] = cosine, -sine
    matrix[2, 1], matrix[2, 2] = sine, cosine
    return matrix


def _rotation_y(degrees: float) -> np.ndarray:
    angle = math.radians(degrees)
    cosine, sine = math.cos(angle), math.sin(angle)
    matrix = np.eye(4, dtype=np.float64)
    matrix[0, 0], matrix[0, 2] = cosine, sine
    matrix[2, 0], matrix[2, 2] = -sine, cosine
    return matrix


def _rotation_z(degrees: float) -> np.ndarray:
    angle = math.radians(degrees)
    cosine, sine = math.cos(angle), math.sin(angle)
    matrix = np.eye(4, dtype=np.float64)
    matrix[0, 0], matrix[0, 1] = cosine, -sine
    matrix[1, 0], matrix[1, 1] = sine, cosine
    return matrix


def transform_matrix(transform: InstanceTransform) -> np.ndarray:
    """Compose ``T * Rz * Ry * Rx * S`` for a rest instance transform."""
    rotation = (
        _rotation_z(transform.rotation[2])
        @ _rotation_y(transform.rotation[1])
        @ _rotation_x(transform.rotation[0])
    )
    scale = np.eye(4, dtype=np.float64)
    scale[0, 0], scale[1, 1], scale[2, 2] = (float(value) for value in transform.scale)
    return _translation(transform.translation) @ rotation @ scale


def attachment_matrix(
    attach: Attachment,
    *,
    parent_skeleton: BuiltSkeleton,
    parent_recipe: Recipe,
) -> np.ndarray:
    """Return the rest world matrix of an attachment in the parent's local frame."""
    if attach.mode == "bone" and attach.bone is not None:
        return np.asarray(parent_skeleton.world_matrices[attach.bone], dtype=np.float64).copy()
    if attach.mode == "socket" and attach.socket is not None:
        socket = next(
            (item for item in parent_recipe.sockets if item.name == attach.socket), None
        )
        if socket is not None:
            bone = np.asarray(parent_skeleton.world_matrices[socket.bone], dtype=np.float64)
            return bone @ _translation([float(value) for value in socket.offset])
    return np.eye(4, dtype=np.float64)


def transform_bounds(
    low: list[float], high: list[float], matrix: np.ndarray
) -> tuple[list[float], list[float]]:
    """Transform an AABB's eight corners and return the enclosing AABB."""
    corners = np.asarray(
        [
            [x, y, z, 1.0]
            for x in (low[0], high[0])
            for y in (low[1], high[1])
            for z in (low[2], high[2])
        ],
        dtype=np.float64,
    )
    transformed = (matrix @ corners.T).T[:, :3]
    return (
        [float(value) for value in transformed.min(axis=0)],
        [float(value) for value in transformed.max(axis=0)],
    )


def _axis_is_unit(axis: list[float]) -> bool:
    values = np.asarray(axis, dtype=np.float64)
    if not np.all(np.isfinite(values)):
        return False
    length = float(np.linalg.norm(values))
    return length > 0.0 and abs(length - 1.0) <= AXIS_TOLERANCE


def _type_ok(param: Param, value: object) -> bool:
    if param.type == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if param.type == "float":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if param.type == "bool":
        return isinstance(value, bool)
    if param.type == "string":
        return isinstance(value, str)
    if param.type == "enum":
        return value in (param.values or [])
    return False


def _range_ok(param: Param, value: object) -> bool:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return True
    if param.min is not None and float(value) < float(param.min) - 1e-9:
        return False
    return not (param.max is not None and float(value) > float(param.max) + 1e-9)


def _resolve_motion(
    motion: Motion,
    *,
    path: str,
    node: str,
    recipe_label: str,
) -> tuple[MotionChannel | None, list[ValidationFinding]]:
    findings: list[ValidationFinding] = []
    base = f"instances[{path.split('/')[-1]}].motion[{motion.name}]"
    if not _axis_is_unit(motion.axis):
        findings.append(
            finding(
                "instance-motion-axis-invalid",
                f"Motion {motion.name!r} has a non-unit axis.",
                recipe=recipe_label,
                path=f"{base}.axis",
                expected="three finite numbers forming a unit vector",
                actual=motion.axis,
                remedy="Normalize the axis; it is rejected rather than silently fixed.",
            )
        )
    if not math.isfinite(motion.default_rate):
        findings.append(
            finding(
                "instance-motion-rate-invalid",
                f"Motion {motion.name!r} has a non-finite rate.",
                recipe=recipe_label,
                path=f"{base}.default_rate",
                expected="a finite rate",
                actual=motion.default_rate,
                remedy="Use a finite rate.",
            )
        )
    elif motion.mode == "oscillate":
        if motion.default_rate <= 0.0:
            findings.append(
                finding(
                    "instance-motion-rate-invalid",
                    f"Motion {motion.name!r} must oscillate at a positive frequency.",
                    recipe=recipe_label,
                    path=f"{base}.default_rate",
                    expected="a finite frequency > 0 Hz",
                    actual=motion.default_rate,
                    remedy="Use a positive frequency.",
                )
            )
    elif motion.default_rate == 0.0:
        findings.append(
            finding(
                "instance-motion-rate-invalid",
                f"Motion {motion.name!r} has a zero rate.",
                recipe=recipe_label,
                path=f"{base}.default_rate",
                expected="a finite non-zero degrees/second rate",
                actual=motion.default_rate,
                remedy="Use a non-zero rate.",
            )
        )
    if motion.mode == "oscillate":
        if (
            motion.amplitude is None
            or not math.isfinite(motion.amplitude)
            or motion.amplitude <= 0.0
        ):
            findings.append(
                finding(
                    "instance-motion-amplitude-invalid",
                    f"Motion {motion.name!r} needs a positive amplitude.",
                    recipe=recipe_label,
                    path=f"{base}.amplitude",
                    expected="a finite amplitude > 0",
                    actual=motion.amplitude,
                    remedy="Add a positive amplitude for oscillate motion.",
                )
            )
    elif motion.amplitude is not None:
        findings.append(
            finding(
                "instance-motion-amplitude-invalid",
                f"Motion {motion.name!r} declares an amplitude for {motion.mode}.",
                recipe=recipe_label,
                path=f"{base}.amplitude",
                expected="no amplitude for spin or yaw",
                actual=motion.amplitude,
                remedy="Remove the amplitude.",
            )
        )
    if not math.isfinite(motion.phase):
        findings.append(
            finding(
                "instance-motion-phase-invalid",
                f"Motion {motion.name!r} has a non-finite phase.",
                recipe=recipe_label,
                path=f"{base}.phase",
                expected="finite degrees",
                actual=motion.phase,
                remedy="Use a finite phase.",
            )
        )
    if findings:
        return None, findings
    unbounded = motion.mode == "spin"
    published_range: MotionChannelRange | None
    if motion.mode == "yaw":
        published_range = MotionChannelRange(min=-180.0, max=180.0)
    elif motion.mode == "oscillate":
        amplitude = float(motion.amplitude or 0.0)
        published_range = MotionChannelRange(min=-amplitude, max=amplitude)
    else:
        published_range = None
    return (
        MotionChannel(
            address=f"{path}/{motion.name}",
            name=motion.name,
            node=node,
            kind=motion.mode,
            axis=[float(value) for value in motion.axis],
            unbounded=unbounded,
            range=published_range,
            default=0.0,
            defaultRate=float(motion.default_rate),
            phase=float(motion.phase),
        ),
        findings,
    )


def _interface_mismatch(
    parent: ObjectInterface,
    child: ObjectInterface,
) -> dict[str, str] | None:
    mismatched: dict[str, str] = {}
    if child.up != parent.up:
        mismatched["up"] = child.up
    if child.forward != parent.forward:
        mismatched["forward"] = child.forward
    if child.unit != parent.unit:
        mismatched["unit"] = child.unit
    return mismatched or None


def resolve_instances(
    recipe: Recipe,
    *,
    object_registry: ObjectRegistry,
    preset_registry: PresetRegistry,
    parent_skeleton: BuiltSkeleton,
    recipe_label: str,
    tool_version: str,
    depth: int = 0,
    path_prefix: str = "",
    ancestors: tuple[tuple[str, str], ...] | None = None,
    max_depth: int | None = None,
    parent_interface: ObjectInterface | None = None,
) -> InstanceResolution:
    """Resolve every ``recipe.instances`` entry recursively.

    ``ancestors`` is the chain of pinned identities currently being resolved; a
    reference that repeats on the chain is ``instance-cycle``. ``max_depth`` is
    taken from the root recipe's budget and enforced for the whole tree.
    """
    resolution = InstanceResolution()
    if not recipe.instances:
        return resolution
    chain = ancestors or ((recipe.meta.name, recipe.meta.version),)
    limit = max_depth if max_depth is not None else recipe.budgets.max_instance_depth
    interface = parent_interface or recipe.object or ObjectInterface(
        origin=[0.0, 0.0, 0.0], subobjects=[]
    )

    seen_names: set[str] = set()
    for instance in recipe.instances:
        if instance.name in seen_names:
            resolution.findings.append(
                finding(
                    "instance-duplicate-name",
                    f"Instance name {instance.name!r} is declared more than once.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}]",
                    expected="unique instance names within one recipe",
                    actual=instance.name,
                    remedy="Rename one of the duplicate instances.",
                )
            )
            continue
        seen_names.add(instance.name)

        ref, reference_findings = parse_reference(instance, recipe_label=recipe_label)
        resolution.findings.extend(reference_findings)
        if ref is None:
            continue
        doc = object_registry.get(ref.name, ref.version)
        if doc is None:
            if ref.name in object_registry.names():
                resolution.findings.append(
                    finding(
                        "instance-version-missing",
                        f"Object {ref.name!r} has no version {ref.version!r}.",
                        recipe=recipe_label,
                        path=f"instances[{instance.name}].object",
                        expected=object_registry.versions(ref.name),
                        actual=ref.version,
                        remedy="Pin an available version or add the version file.",
                    )
                )
            else:
                suggestion = next(
                    iter(difflib.get_close_matches(ref.name, object_registry.names(), n=1)),
                    None,
                )
                resolution.findings.append(
                    finding(
                        "instance-object-missing",
                        f"Object {ref.name!r} does not exist in the library.",
                        recipe=recipe_label,
                        path=f"instances[{instance.name}].object",
                        expected="an object present in library/objects",
                        actual=ref.name,
                        remedy="Run `beastforge objects list` to see available objects.",
                        suggestion=suggestion,
                    )
                )
            continue
        if not doc.declared:
            resolution.findings.append(
                finding(
                    "instance-object-undeclared",
                    f"Object {ref.raw!r} does not declare an object interface.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}].object",
                    expected="a declared object block on the target",
                    actual=None,
                    remedy=f"Run `beastforge objects adopt {ref.name}` first.",
                )
            )
            continue

        child_interface = doc.recipe.object
        assert child_interface is not None
        mismatch = _interface_mismatch(interface, child_interface)
        if mismatch is not None:
            resolution.findings.append(
                finding(
                    "instance-interface-mismatch",
                    f"Object {ref.raw!r} does not match the parent's interface.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}].object",
                    expected={
                        "up": interface.up,
                        "forward": interface.forward,
                        "unit": interface.unit,
                    },
                    actual=mismatch,
                    remedy=(
                        "Re-author the child or convert it to the parent's "
                        "orientation and units."
                    ),
                )
            )

        attach_findings = check_attachment(instance, recipe=recipe, recipe_label=recipe_label)
        resolution.findings.extend(attach_findings)
        if attach_findings:
            continue

        overrides, override_findings = _resolve_overrides(
            instance, doc.recipe, recipe_label=recipe_label
        )
        resolution.findings.extend(override_findings)
        if override_findings:
            continue

        if (ref.name, ref.version) in chain:
            chain_display = [
                f"{name}@{version}" for name, version in (*chain, (ref.name, ref.version))
            ]
            resolution.findings.append(
                finding(
                    "instance-cycle",
                    f"Instance {instance.name!r} resolves back to {ref.raw}.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}].object",
                    expected="an acyclic object reference chain",
                    actual=chain_display,
                    remedy="Remove the reference that closes the cycle.",
                )
            )
            continue

        child_depth = depth + 1
        if child_depth > limit:
            resolution.findings.append(
                finding(
                    "instance-depth-exceeded",
                    f"Instance {instance.name!r} nests deeper than {limit} levels.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}]",
                    expected=f"<= {limit}",
                    actual=child_depth,
                    remedy="Flatten the composition or raise budgets.max_instance_depth.",
                )
            )
            continue

        child_path = f"{path_prefix}/{instance.name}" if path_prefix else instance.name
        motion, motion_findings = _resolve_motion_entries(
            instance,
            path=child_path,
            node=f"{child_path}/{doc.recipe.skeleton.root}",
            recipe_label=recipe_label,
        )
        resolution.findings.extend(motion_findings)
        if motion_findings:
            continue

        child_parts = resolve_parts(doc.recipe, preset_registry, recipe_label=doc.path)
        if any(item.severity == "error" for item in child_parts.findings):
            resolution.findings.extend(child_parts.findings)
            continue
        child_objects = object_registry.documents_for(doc.recipe.instances)
        try:
            built = prepare(
                doc.recipe,
                document=doc.document,
                recipe_path=doc.path,
                overrides=overrides,
                tool_version=tool_version,
                resolved_parts=child_parts.parts,
                object_documents=child_objects,
            )
        except BeastforgeError as exc:
            resolution.findings.append(
                finding(
                    exc.code,
                    exc.message,
                    recipe=recipe_label,
                    path=f"instances[{instance.name}]",
                    expected=exc.expected,
                    actual=exc.actual,
                    remedy=exc.remedy,
                )
            )
            continue

        nested = resolve_instances(
            doc.recipe,
            object_registry=object_registry,
            preset_registry=preset_registry,
            parent_skeleton=built.skeleton,
            recipe_label=doc.path,
            tool_version=tool_version,
            depth=child_depth,
            path_prefix=child_path,
            ancestors=(*chain, (ref.name, ref.version)),
            max_depth=limit,
            parent_interface=child_interface,
        )
        resolution.findings.extend(nested.findings)

        world_matrix = attachment_matrix(
            instance.attach, parent_skeleton=parent_skeleton, parent_recipe=recipe
        ) @ transform_matrix(instance.transform)
        own_low = [float(value) for value in built.mesh.bounds_min]
        own_high = [float(value) for value in built.mesh.bounds_max]
        for child in nested.instances:
            own_low = [min(own_low[index], child.bounds_min[index]) for index in range(3)]
            own_high = [max(own_high[index], child.bounds_max[index]) for index in range(3)]
        bounds_low, bounds_high = transform_bounds(own_low, own_high, world_matrix)

        resolution.instances.append(
            ResolvedInstance(
                path=child_path,
                name=instance.name,
                object=ref,
                attach=instance.attach,
                transform=instance.transform,
                built=built,
                world_matrix=world_matrix,
                motion=motion,
                subobjects=[
                    SubObject(id=f"{child_path}/{surface_range.name}", primitive=index)
                    for index, surface_range in enumerate(built.mesh.surfaces)
                ],
                sockets=[
                    {
                        "name": f"{child_path}/{socket.name}",
                        "target": f"{child_path}/{socket.bone}",
                        "offset": [float(value) for value in socket.offset],
                    }
                    for socket in doc.recipe.sockets
                ],
                volumes=[
                    {
                        "name": f"{child_path}/{volume.name}",
                        "role": volume.role,
                        "center": [float(value) for value in volume.center],
                        "extents": [float(value) for value in volume.extents],
                        "bone": f"{child_path}/{volume.bone}" if volume.bone else None,
                    }
                    for volume in doc.recipe.volumes
                ],
                bounds_min=bounds_low,
                bounds_max=bounds_high,
                children=nested.instances,
            )
        )
    return resolution


def _resolve_overrides(
    instance: Instance,
    child: Recipe,
    *,
    recipe_label: str,
) -> tuple[dict[str, object], list[ValidationFinding]]:
    findings: list[ValidationFinding] = []
    declared = {param.name: param for param in child.params}
    resolved: dict[str, object] = {}
    for key, value in instance.overrides.items():
        path = f"instances[{instance.name}].overrides.{key}"
        param = declared.get(key)
        if param is None:
            suggestion = next(
                iter(difflib.get_close_matches(key, sorted(declared), n=1)), None
            )
            findings.append(
                finding(
                    "instance-override-unknown",
                    f"Override {key!r} is not a declared parameter of {child.meta.name!r}.",
                    recipe=recipe_label,
                    path=path,
                    expected=f"one of: {', '.join(sorted(declared)) or '(none)'}",
                    actual=key,
                    remedy="Remove the override or add the parameter to the child.",
                    suggestion=suggestion,
                )
            )
            continue
        if not _type_ok(param, value):
            findings.append(
                finding(
                    "instance-override-type",
                    f"Override {key!r} is not a valid {param.type}.",
                    recipe=recipe_label,
                    path=path,
                    expected=param.type,
                    actual=value,
                    remedy=f"Pass a valid {param.type} value.",
                )
            )
            continue
        if not _range_ok(param, value):
            findings.append(
                finding(
                    "instance-override-range",
                    f"Override {key!r} is outside its declared range.",
                    recipe=recipe_label,
                    path=path,
                    expected={"min": param.min, "max": param.max},
                    actual=value,
                    remedy="Choose a value inside the declared limits.",
                )
            )
            continue
        resolved[key] = value
    return resolved, findings


def _resolve_motion_entries(
    instance: Instance,
    *,
    path: str,
    node: str,
    recipe_label: str,
) -> tuple[list[MotionChannel], list[ValidationFinding]]:
    findings: list[ValidationFinding] = []
    channels: list[MotionChannel] = []
    seen: set[str] = set()
    for motion in instance.motion:
        if motion.name in seen:
            findings.append(
                finding(
                    "instance-motion-duplicate",
                    f"Motion name {motion.name!r} is declared more than once on {instance.name!r}.",
                    recipe=recipe_label,
                    path=f"instances[{instance.name}].motion",
                    expected="unique motion names within one instance",
                    actual=motion.name,
                    remedy="Rename one of the channels.",
                )
            )
            continue
        seen.add(motion.name)
        channel, channel_findings = _resolve_motion(
            motion, path=path, node=node, recipe_label=recipe_label
        )
        findings.extend(channel_findings)
        if channel is not None:
            channels.append(channel)
    return channels, findings


__all__ = [
    "InstanceResolution",
    "attachment_matrix",
    "resolve_instances",
    "transform_bounds",
    "transform_matrix",
]
