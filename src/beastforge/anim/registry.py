"""Closed clip-generator registry (ADR 261114-4, FR-022).

Generators return a small set of local joint deltas as functions of time. The
baker samples those functions at 60 Hz; nothing here is evaluated at runtime.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from beastforge.model.findings import ValidationFinding
from beastforge.model.recipe import Clip, Recipe
from beastforge.rig.skeleton import BuiltSkeleton, quat_from_axis_angle, quat_multiply

IDENTITY_ROTATION = np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)


@dataclass
class Delta:
    """A local-space offset from a joint's rest transform."""

    translation: np.ndarray = field(default_factory=lambda: np.zeros(3, dtype=np.float64))
    rotation: np.ndarray = field(default_factory=lambda: IDENTITY_ROTATION.copy())
    scale: np.ndarray = field(default_factory=lambda: np.ones(3, dtype=np.float64))


@dataclass
class GeneratorSpec:
    """One generator's defaults, accepted parameter types, and animation builder."""

    name: str
    defaults: dict[str, Any]
    types: dict[str, type | tuple[type, ...]]
    factory: Callable[
        [Recipe, BuiltSkeleton, dict[str, Any], float, bool],
        dict[str, Callable[[float], Delta]],
    ]


def identity() -> Delta:
    """Return an identity delta."""
    return Delta()


def _clamp01(value: float) -> float:
    return min(1.0, max(0.0, value))


def _smoothstep(value: float) -> float:
    t = _clamp01(value)
    return t * t * (3.0 - 2.0 * t)


def _bones_matching(skeleton: BuiltSkeleton, keywords: tuple[str, ...]) -> list[str]:
    return [name for name in skeleton.names if any(keyword in name.lower() for keyword in keywords)]


def _chains_matching(recipe: Recipe, keywords: tuple[str, ...]) -> list[list[str]]:
    return [
        list(chain.bones)
        for chain in recipe.skeleton.chains
        if any(keyword in chain.name.lower() for keyword in keywords)
    ]


def _all_chains(recipe: Recipe) -> list[list[str]]:
    return [list(chain.bones) for chain in recipe.skeleton.chains]


def _locomotion_chains(recipe: Recipe) -> list[list[str]]:
    chains = _chains_matching(recipe, ("leg", "limb", "foot", "arm", "hand", "claw"))
    return chains or [
        chain
        for chain in _all_chains(recipe)
        if not any(token in " ".join(chain) for token in ("tail", "head", "jaw", "neck"))
    ]


def _attack_chain(recipe: Recipe, skeleton: BuiltSkeleton) -> list[str]:
    chains = _chains_matching(recipe, ("claw", "arm", "weapon", "jaw", "head", "maw"))
    if chains:
        return max(chains, key=len)
    heads = _bones_matching(skeleton, ("head", "jaw", "maw", "claw"))
    if heads:
        return [heads[-1]]
    chains = _all_chains(recipe)
    if chains:
        return max(chains, key=len)
    return [skeleton.node_order[-1]]


def _spine_bones(skeleton: BuiltSkeleton) -> list[str]:
    spine = _bones_matching(skeleton, ("spine", "chest", "torso", "body"))
    if spine:
        return spine
    return [name for name in skeleton.names if skeleton.parent_of(name) == skeleton.node_order[0]]


def _breathe(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    amplitude = float(params["amplitude"])
    cycles = float(params["cycles"])
    bones = _spine_bones(skeleton)
    functions: dict[str, Callable[[float], Delta]] = {}
    for index, name in enumerate(bones):
        phase = index * 0.45

        def make(bone_phase: float) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                pulse = math.sin(math.tau * cycles * t / max(duration, 1e-9) + bone_phase)
                return Delta(
                    scale=np.array(
                        [1.0 + amplitude * pulse, 1.0 + amplitude * pulse, 1.0 + amplitude * pulse]
                    )
                )

            return evaluate

        functions[name] = make(phase)
    return functions


def _gait(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    stride = float(params["stride"])
    bob = float(params["bob"])
    chains = _locomotion_chains(recipe)
    functions: dict[str, Callable[[float], Delta]] = {}
    for chain_index, chain in enumerate(chains):
        phase = math.tau * chain_index / max(len(chains), 1)
        for bone_index, bone in enumerate(chain):
            if bone not in skeleton.parents:
                continue

            def make(bone_phase: float, depth: int) -> Callable[[float], Delta]:
                def evaluate(t: float) -> Delta:
                    wave = math.sin(math.tau * t / max(duration, 1e-9) + bone_phase)
                    angle = stride * wave * (0.55 if depth == 0 else 1.0)
                    rotation = quat_from_axis_angle(np.array([1.0, 0.0, 0.0]), angle)
                    return Delta(rotation=rotation)

                return evaluate

            functions[bone] = make(phase + 0.35 * bone_index, bone_index)
    root = skeleton.node_order[0]

    def root_bob(t: float) -> Delta:
        offset = bob * math.sin(2.0 * math.tau * t / max(duration, 1e-9))
        return Delta(translation=np.array([0.0, offset, 0.0]))

    functions[root] = root_bob
    return functions


def _swim(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    """Buoyant travel: a wave down the spine and wide, slow limb sculls.

    Land gaits plant feet; a swimmer never does. The body undulates around its
    forward axis, limbs sweep on a quarter-cycle offset, and the root carries a
    gentle buoyancy surge so the silhouette reads as suspended, not walking.
    """
    amplitude = float(params["amplitude"])
    cycles = float(params["cycles"])
    surge = float(params["surge"])
    scull = float(params["scull"])
    period = max(duration, 1e-9)

    functions: dict[str, Callable[[float], Delta]] = {}
    roll_axis = np.array([0.0, 0.0, 1.0])
    pitch_axis = np.array([1.0, 0.0, 0.0])

    for index, bone in enumerate(_spine_bones(skeleton)):
        if bone not in skeleton.parents:
            continue

        def make_spine(phase: float) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                wave = math.sin(math.tau * cycles * t / period + phase)
                return Delta(rotation=quat_from_axis_angle(roll_axis, amplitude * wave))

            return evaluate

        functions[bone] = make_spine(0.65 * index)

    for chain_index, chain in enumerate(_locomotion_chains(recipe)):
        phase = 0.5 * math.pi * (chain_index % 2) + 0.35 * chain_index
        for depth, bone in enumerate(chain):
            if bone not in skeleton.parents:
                continue

            def make_limb(bone_phase: float, joint_depth: int) -> Callable[[float], Delta]:
                def evaluate(t: float) -> Delta:
                    wave = math.sin(math.tau * cycles * t / period + bone_phase)
                    angle = scull * wave * (0.6 if joint_depth == 0 else 1.0)
                    return Delta(rotation=quat_from_axis_angle(pitch_axis, angle))

                return evaluate

            functions[bone] = make_limb(phase + 0.4 * depth, depth)

    root = skeleton.node_order[0]

    def root_surge(t: float) -> Delta:
        offset = surge * math.sin(math.tau * cycles * t / period + 1.2)
        tilt = 0.5 * amplitude * math.sin(math.tau * cycles * t / period)
        return Delta(
            translation=np.array([0.0, offset, 0.0]),
            rotation=quat_from_axis_angle(pitch_axis, tilt),
        )

    functions[root] = root_surge
    return functions


def _hover_bob(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    amplitude = float(params["amplitude"])
    cycles = float(params["cycles"])
    root = skeleton.node_order[0]

    def evaluate(t: float) -> Delta:
        offset = amplitude * math.sin(math.tau * cycles * t / max(duration, 1e-9))
        tilt = 0.12 * amplitude * math.sin(math.tau * cycles * t / max(duration, 1e-9) + 0.7)
        return Delta(
            translation=np.array([0.0, offset, 0.0]),
            rotation=quat_from_axis_angle(np.array([0.0, 0.0, 1.0]), tilt),
        )

    return {root: evaluate}


def _recoil(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    amplitude = float(params["amplitude"])
    decay = float(params["decay"])
    root = skeleton.node_order[0]
    spine = _spine_bones(skeleton)[:2] or [root]

    def impulse(t: float) -> float:
        envelope = math.exp(-decay * t / max(duration, 1e-9))
        return amplitude * envelope * math.sin(math.pi * _clamp01(t / max(duration, 1e-9)))

    def root_eval(t: float) -> Delta:
        value = impulse(t)
        return Delta(
            translation=np.array([0.0, 0.0, value]),
            rotation=quat_from_axis_angle(np.array([1.0, 0.0, 0.0]), -value * 1.5),
        )

    functions: dict[str, Callable[[float], Delta]] = {root: root_eval}
    for index, bone in enumerate(spine):
        if bone == root:
            continue

        def make(scale: float) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                return Delta(
                    rotation=quat_from_axis_angle(
                        np.array([1.0, 0.0, 0.0]), -impulse(t) * 1.2 * scale
                    )
                )

            return evaluate

        functions[bone] = make(1.0 + 0.2 * index)
    return functions


def _telegraph_attack(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    windup = float(params["windup"])
    strike = float(params["strike"])
    recovery = float(params["recovery"])
    reach = float(params["reach"])
    chain = _attack_chain(recipe, skeleton)
    root = skeleton.node_order[0]
    impact_start = windup
    impact_end = windup + strike

    def attack_curve(t: float) -> float:
        if t < impact_start:
            return -1.0 * _smoothstep(t / max(windup, 1e-9))
        if t < impact_end:
            return -1.0 + 2.0 * _smoothstep((t - impact_start) / max(strike, 1e-9))
        return 1.0 - _smoothstep((t - impact_end) / max(recovery, 1e-9))

    functions: dict[str, Callable[[float], Delta]] = {}
    for index, bone in enumerate(chain):
        if bone not in skeleton.parents:
            continue

        def make(depth: int) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                angle = attack_curve(t) * (0.65 if depth == 0 else 0.9)
                return Delta(rotation=quat_from_axis_angle(np.array([1.0, 0.0, 0.0]), angle))

            return evaluate

        functions[bone] = make(index)

    def root_eval(t: float) -> Delta:
        forward = -reach * 0.15 * max(0.0, attack_curve(t))
        return Delta(translation=np.array([0.0, 0.0, forward]))

    functions[root] = root_eval
    return functions


def _side_sign(side: str) -> float:
    """Return +1 for the character's left (+X) and -1 for its right (-X)."""
    return 1.0 if side == "left" else -1.0


def _limb_joints(skeleton: BuiltSkeleton, kind: str, side: str) -> tuple[str, str, str] | None:
    """Resolve a biped limb from the canonical joint names.

    The naming convention is part of the biped anatomy: an arm is
    ``upper-arm-<side>`` -> ``forearm-<side>`` -> ``hand-<side>`` and a leg is
    ``thigh-<side>`` -> ``shin-<side>`` -> ``foot-<side>``.
    """
    names = set(skeleton.names)
    prefixes = ("thigh", "shin", "foot") if kind == "kick" else (
        "upper-arm",
        "forearm",
        "hand",
    )
    suffixes = ("l", "left") if side == "left" else ("r", "right")
    for suffix in suffixes:
        chain = (
            f"{prefixes[0]}-{suffix}",
            f"{prefixes[1]}-{suffix}",
            f"{prefixes[2]}-{suffix}",
        )
        if all(bone in names for bone in chain):
            return chain
    return None


def _strike(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    """A single committed strike from a biped limb.

    The curve runs -1 (chambered) -> +1 (full extension) -> 0 (recovered), so a
    recipe only has to name the limb and the three timing windows. Torso twist
    and a short root lunge carry the weight of the blow.
    """
    side = str(params["side"])
    kind = str(params["kind"])
    windup = max(float(params["windup"]), 1e-6)
    strike = max(float(params["strike"]), 1e-6)
    recovery = max(float(params["recovery"]), 1e-6)
    reach = float(params["reach"])
    twist = float(params["twist"])
    joints = _limb_joints(skeleton, kind, side)
    if joints is None:
        return {}
    shoulder, elbow, wrist = joints
    sign = _side_sign(side)
    envelope = windup + strike + recovery

    def curve(t: float) -> float:
        t = min(max(t, 0.0), envelope)
        if t < windup:
            return -_smoothstep(t / windup)
        if t < windup + strike:
            # Fast out, settle in: a punch snaps.
            u = (t - windup) / strike
            return -1.0 + 2.0 * (1.0 - (1.0 - u) ** 3)
        u = (t - windup - strike) / recovery
        return 1.0 - _smoothstep(u)

    if kind == "kick":
        shoulder_base, shoulder_swing = 0.12, 1.05
        elbow_base, elbow_swing = -0.70, 0.70
    else:
        shoulder_base, shoulder_swing = 0.28, 0.95
        elbow_base, elbow_swing = 0.72, -0.62

    def shoulder_eval(t: float) -> Delta:
        value = curve(t)
        return Delta(
            rotation=quat_from_axis_angle(
                np.array([1.0, 0.0, 0.0]), shoulder_base + shoulder_swing * value
            )
        )

    def elbow_eval(t: float) -> Delta:
        value = curve(t)
        return Delta(
            rotation=quat_from_axis_angle(
                np.array([1.0, 0.0, 0.0]), elbow_base + elbow_swing * value
            )
        )

    def wrist_eval(t: float) -> Delta:
        value = curve(t)
        return Delta(
            rotation=quat_from_axis_angle(
                np.array([1.0, 0.0, 0.0]), 0.15 * value * (1.0 if kind == "kick" else -1.0)
            )
        )

    functions: dict[str, Callable[[float], Delta]] = {
        shoulder: shoulder_eval,
        elbow: elbow_eval,
        wrist: wrist_eval,
    }

    # Torso counter-rotation: wind up away, drive through, recover square.
    twist_axis = np.array([0.0, 1.0, 0.0])
    for bone, scale in (("spine-02", 0.65), ("chest", 1.0)):
        if bone not in skeleton.parents:
            continue

        def make(bone_scale: float) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                angle = twist * bone_scale * curve(t) * sign
                return Delta(rotation=quat_from_axis_angle(twist_axis, angle))

            return evaluate

        functions[bone] = make(scale)

    if kind == "kick":
        for bone, amount in (("spine-01", -0.22), ("hips", 0.18)):
            if bone not in skeleton.parents:
                continue

            def make_lean(value: float) -> Callable[[float], Delta]:
                def evaluate(t: float) -> Delta:
                    return Delta(
                        rotation=quat_from_axis_angle(
                            np.array([1.0, 0.0, 0.0]), value * curve(t)
                        )
                    )

                return evaluate

            functions[bone] = make_lean(amount)

    root = skeleton.node_order[0]

    def root_eval(t: float) -> Delta:
        value = max(0.0, curve(t))
        return Delta(translation=np.array([0.0, 0.0, -reach * 0.10 * value]))

    functions[root] = root_eval
    return functions


def _euler_to_quat(value: list[float]) -> np.ndarray:
    """Compose degrees about X, then Y, then Z, into one local rotation."""
    radians = np.radians(np.asarray(value, dtype=np.float64))
    quat = np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)
    for axis, angle in zip(
        (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])),
        radians,
        strict=True,
    ):
        quat = quat_multiply(quat, quat_from_axis_angle(axis, float(angle)))
    return quat


def _pose_track(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    """Interpolate a named pose library over keyed times.

    A move is authored as data: ``poses`` maps a pose name to joint deltas and
    ``keys`` walks those poses over the clip. Every bone named anywhere in the
    library is animated for the whole clip, so a pose that omits a joint returns
    it to rest instead of freezing the previous value.
    """
    poses: dict[str, Any] = dict(params.get("poses") or {})
    keys: list[Any] = list(params.get("keys") or [])
    frames: list[tuple[float, dict[str, Any]]] = []
    for key in keys:
        pose_name = str(key["pose"])
        payload = {
            bone: _pose_entry(value)
            for bone, value in dict(poses.get(pose_name) or {}).items()
        }
        frames.append((float(key["at"]), payload))
    frames.sort(key=lambda item: item[0])
    if not frames:
        return {}
    envelope = max(float(frames[-1][0]), 1e-6)
    bones: list[str] = []
    for _at, payload in frames:
        for bone in payload:
            if bone not in bones:
                bones.append(bone)

    def sample(t: float) -> dict[str, Any]:
        if len(frames) == 1:
            return frames[0][1]
        if t <= frames[0][0]:
            return frames[0][1]
        for index in range(len(frames) - 1):
            start_at, start_pose = frames[index]
            end_at, end_pose = frames[index + 1]
            if t <= end_at or index == len(frames) - 2:
                span = max(end_at - start_at, 1e-9)
                u = _smoothstep((t - start_at) / span)
                blended: dict[str, Any] = {}
                for bone in bones:
                    blended[bone] = _blend_pose_value(
                        start_pose.get(bone), end_pose.get(bone), u
                    )
                return blended
        return frames[-1][1]

    def make(bone: str) -> Callable[[float], Delta]:
        def evaluate(t: float) -> Delta:
            value = sample(min(max(t, 0.0), envelope)).get(bone)
            if value is None:
                return Delta()
            rotation = _euler_to_quat(list(value.get("rot", [0.0, 0.0, 0.0])))
            translation = np.asarray(value.get("loc", [0.0, 0.0, 0.0]), dtype=np.float64)
            return Delta(translation=translation, rotation=rotation)

        return evaluate

    return {bone: make(bone) for bone in bones if bone in skeleton.parents}


def _pose_entry(value: Any) -> dict[str, Any]:
    """Accept ``[x, y, z]`` degrees or ``{rot, loc}`` for one bone."""
    if isinstance(value, (list, tuple)):
        return {"rot": [float(item) for item in value]}
    return dict(value)


def _blend_pose_value(start: Any, end: Any, u: float) -> dict[str, list[float]]:
    """Linearly blend two pose entries, treating a missing side as rest."""
    start_rot = list((start or {}).get("rot", [0.0, 0.0, 0.0]))
    end_rot = list((end or {}).get("rot", [0.0, 0.0, 0.0]))
    start_loc = list((start or {}).get("loc", [0.0, 0.0, 0.0]))
    end_loc = list((end or {}).get("loc", [0.0, 0.0, 0.0]))
    return {
        "rot": [
            float(a) + (float(b) - float(a)) * u for a, b in zip(start_rot, end_rot, strict=True)
        ],
        "loc": [
            float(a) + (float(b) - float(a)) * u for a, b in zip(start_loc, end_loc, strict=True)
        ],
    }


def _death_collapse(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    collapse = float(params["collapse"])
    root = skeleton.node_order[0]
    spine = _spine_bones(skeleton)

    def progress(t: float) -> float:
        return _smoothstep(t / max(duration, 1e-9)) * collapse

    def root_eval(t: float) -> Delta:
        amount = progress(t)
        return Delta(
            translation=np.array([0.0, -0.45 * amount, 0.0]),
            rotation=quat_from_axis_angle(np.array([1.0, 0.0, 0.0]), -1.35 * amount),
        )

    functions: dict[str, Callable[[float], Delta]] = {root: root_eval}
    for index, bone in enumerate(spine):
        if bone == root:
            continue

        def make(depth: int) -> Callable[[float], Delta]:
            def evaluate(t: float) -> Delta:
                amount = progress(t)
                return Delta(
                    rotation=quat_from_axis_angle(
                        np.array([1.0, 0.0, 0.0]), -0.45 * amount * (1.0 + 0.15 * depth)
                    )
                )

            return evaluate

        functions[bone] = make(index)
    return functions


REGISTRY: dict[str, GeneratorSpec] = {
    "breathe": GeneratorSpec(
        name="breathe",
        defaults={"amplitude": 0.04, "cycles": 1.0},
        types={"amplitude": (int, float), "cycles": (int, float)},
        factory=_breathe,
    ),
    "gait": GeneratorSpec(
        name="gait",
        defaults={"stride": 0.35, "duty": 0.6, "bob": 0.02},
        types={"stride": (int, float), "duty": (int, float), "bob": (int, float), "legs": list},
        factory=_gait,
    ),
    "hover-bob": GeneratorSpec(
        name="hover-bob",
        defaults={"amplitude": 0.08, "cycles": 1.0},
        types={"amplitude": (int, float), "cycles": (int, float)},
        factory=_hover_bob,
    ),
    "swim": GeneratorSpec(
        name="swim",
        defaults={"amplitude": 0.16, "cycles": 1.0, "surge": 0.04, "scull": 0.22},
        types={
            "amplitude": (int, float),
            "cycles": (int, float),
            "surge": (int, float),
            "scull": (int, float),
        },
        factory=_swim,
    ),
    "recoil": GeneratorSpec(
        name="recoil",
        defaults={"amplitude": 0.18, "decay": 8.0},
        types={"amplitude": (int, float), "decay": (int, float)},
        factory=_recoil,
    ),
    "telegraph-attack": GeneratorSpec(
        name="telegraph-attack",
        defaults={"windup": 0.4, "strike": 0.15, "recovery": 0.35, "reach": 1.2},
        types={
            "windup": (int, float),
            "strike": (int, float),
            "recovery": (int, float),
            "reach": (int, float),
        },
        factory=_telegraph_attack,
    ),
    "strike": GeneratorSpec(
        name="strike",
        defaults={
            "side": "left",
            "kind": "punch",
            "windup": 0.12,
            "strike": 0.08,
            "recovery": 0.22,
            "reach": 1.0,
            "twist": 0.28,
        },
        types={
            "side": str,
            "kind": str,
            "windup": (int, float),
            "strike": (int, float),
            "recovery": (int, float),
            "reach": (int, float),
            "twist": (int, float),
        },
        factory=_strike,
    ),
    "pose-track": GeneratorSpec(
        name="pose-track",
        defaults={},
        types={"poses": dict, "keys": list},
        factory=_pose_track,
    ),
    "death-collapse": GeneratorSpec(
        name="death-collapse",
        defaults={"collapse": 0.9},
        types={"collapse": (int, float)},
        factory=_death_collapse,
    ),
}

GENERATOR_NAMES: tuple[str, ...] = tuple(REGISTRY)


def normalize_clip_params(clip: Clip) -> dict[str, Any]:
    """Merge generator defaults with declared parameters; reject unknown keys."""
    spec = REGISTRY.get(clip.generator)
    if spec is None:
        from beastforge.model.errors import BeastforgeError

        raise BeastforgeError(
            "clip-unknown-generator",
            f"Clip {clip.name!r} selects unknown generator {clip.generator!r}.",
            location={"path": f"clips[{clip.name}].generator"},
            expected="one of: " + ", ".join(GENERATOR_NAMES),
            actual=clip.generator,
            remedy="Choose a generator from the closed registry.",
        )
    params = dict(spec.defaults)
    for key, value in clip.params.items():
        if key not in spec.types:
            from beastforge.model.errors import BeastforgeError

            raise BeastforgeError(
                "clip-param-invalid",
                f"Clip {clip.name!r} generator {clip.generator!r} "
                f"does not accept parameter {key!r}.",
                location={"path": f"clips[{clip.name}].params.{key}"},
                expected="one of: " + ", ".join(sorted(spec.types)),
                actual=key,
                remedy="Remove the parameter or use a documented generator parameter.",
            )
        expected = spec.types[key]
        if expected is list:
            if not isinstance(value, list):
                raise _bad_param(clip, key, value, "list")
        elif (
            not isinstance(value, expected)
            or isinstance(value, bool)
            and isinstance(expected, tuple)
            and float not in [t for t in expected if t is not bool]
        ):
            raise _bad_param(clip, key, value, str(expected))
        params[key] = value
    return params


def _bad_param(clip: Clip, key: str, value: Any, expected: str):
    from beastforge.model.errors import BeastforgeError

    return BeastforgeError(
        "clip-param-invalid",
        f"Clip {clip.name!r} parameter {key!r} has invalid value {value!r}.",
        location={"path": f"clips[{clip.name}].params.{key}"},
        expected=expected,
        actual=value,
        remedy="Use a value of the documented type.",
    )


def check_clip_params(
    clip: Clip,
    *,
    recipe_label: str = "",
    bone_names: set[str] | None = None,
) -> list[ValidationFinding]:
    """Return findings for an unknown generator or invalid generator parameter."""
    findings: list[ValidationFinding] = []
    spec = REGISTRY.get(clip.generator)
    if spec is None:
        findings.append(
            ValidationFinding(
                code="clip-unknown-generator",
                location={"recipe": recipe_label, "path": f"clips[{clip.name}].generator"},
                message=f"Clip {clip.name!r} selects unknown generator {clip.generator!r}.",
                expected="one of: " + ", ".join(GENERATOR_NAMES),
                actual=clip.generator,
                remedy="Choose a generator from the closed registry.",
            )
        )
        return findings
    for key, value in clip.params.items():
        if key not in spec.types:
            findings.append(
                ValidationFinding(
                    code="clip-param-invalid",
                    location={"recipe": recipe_label, "path": f"clips[{clip.name}].params.{key}"},
                    message=f"Generator {clip.generator!r} does not accept parameter {key!r}.",
                    expected="one of: " + ", ".join(sorted(spec.types)),
                    actual=key,
                    remedy="Remove the parameter or use a documented generator parameter.",
                )
            )
            continue
        expected = spec.types[key]
        valid = isinstance(value, expected)
        if expected is list:
            valid = isinstance(value, list)
        elif isinstance(expected, tuple) and bool in expected:
            valid = (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                or isinstance(value, bool)
            )
        if not valid:
            findings.append(
                ValidationFinding(
                    code="clip-param-invalid",
                    location={"recipe": recipe_label, "path": f"clips[{clip.name}].params.{key}"},
                    message=f"Clip {clip.name!r} parameter {key!r} has invalid value {value!r}.",
                    expected=str(expected),
                    actual=value,
                    remedy="Use a value of the documented type.",
                )
            )
    if clip.generator == "strike":
        findings.extend(_check_strike(clip, recipe_label=recipe_label))
    if clip.generator == "pose-track":
        findings.extend(
            _check_pose_track(clip, recipe_label=recipe_label, bone_names=bone_names)
        )
    return findings


def _clip_finding(
    code: str,
    message: str,
    *,
    recipe_label: str,
    path: str,
    expected,
    actual,
    remedy,
):
    return ValidationFinding(
        code=code,
        location={"recipe": recipe_label, "path": path},
        message=message,
        expected=expected,
        actual=actual,
        remedy=remedy,
    )


def _check_strike(clip: Clip, *, recipe_label: str) -> list[ValidationFinding]:
    """Reject a strike that names a side, kind, or window the rig cannot honour."""
    findings: list[ValidationFinding] = []
    path = f"clips[{clip.name}].params"
    side = clip.params.get("side", "left")
    if side not in {"left", "right"}:
        findings.append(
            _clip_finding(
                "clip-strike-invalid",
                f"Clip {clip.name!r} strikes with side {side!r}.",
                recipe_label=recipe_label,
                path=f"{path}.side",
                expected="left or right",
                actual=side,
                remedy="Use side: left or side: right.",
            )
        )
    kind = clip.params.get("kind", "punch")
    if kind not in {"punch", "kick"}:
        findings.append(
            _clip_finding(
                "clip-strike-invalid",
                f"Clip {clip.name!r} strikes with kind {kind!r}.",
                recipe_label=recipe_label,
                path=f"{path}.kind",
                expected="punch or kick",
                actual=kind,
                remedy="Use kind: punch or kind: kick.",
            )
        )
    for window in ("windup", "strike", "recovery"):
        if window not in clip.params:
            continue
        value = clip.params[window]
        if not isinstance(value, (int, float)) or isinstance(value, bool) or float(value) <= 0.0:
            findings.append(
                _clip_finding(
                    "clip-strike-invalid",
                    f"Clip {clip.name!r} has a non-positive {window} window.",
                    recipe_label=recipe_label,
                    path=f"{path}.{window}",
                    expected="a positive duration in seconds",
                    actual=value,
                    remedy="Use a positive windup, strike, and recovery.",
                )
            )
    return findings


def _check_pose_track(
    clip: Clip,
    *,
    recipe_label: str,
    bone_names: set[str] | None,
) -> list[ValidationFinding]:
    """Deep-check the named pose library and its keyed times."""
    findings: list[ValidationFinding] = []
    path = f"clips[{clip.name}].params"
    poses = clip.params.get("poses")
    keys = clip.params.get("keys")
    if not isinstance(poses, dict) or not poses:
        findings.append(
            _clip_finding(
                "clip-pose-invalid",
                f"Clip {clip.name!r} has no pose library.",
                recipe_label=recipe_label,
                path=f"{path}.poses",
                expected="a non-empty mapping of pose name to joint deltas",
                actual=type(poses).__name__,
                remedy="Declare poses: {name: {bone: [x, y, z]}}.",
            )
        )
        poses = {}
    if not isinstance(keys, list) or not keys:
        findings.append(
            _clip_finding(
                "clip-pose-invalid",
                f"Clip {clip.name!r} has no pose keys.",
                recipe_label=recipe_label,
                path=f"{path}.keys",
                expected="a non-empty ordered list of {at, pose} keys",
                actual=type(keys).__name__,
                remedy="Declare keys: [{at: 0.0, pose: guard}, ...].",
            )
        )
        keys = []

    for pose_name, payload in poses.items():
        if not isinstance(payload, dict):
            findings.append(
                _clip_finding(
                    "clip-pose-invalid",
                    f"Pose {pose_name!r} in clip {clip.name!r} is not a mapping.",
                    recipe_label=recipe_label,
                    path=f"{path}.poses.{pose_name}",
                    expected="{bone: [x, y, z]}",
                    actual=type(payload).__name__,
                    remedy="Map each bone to three degrees, or to {rot, loc}.",
                )
            )
            continue
        for bone, value in payload.items():
            if bone_names is not None and bone not in bone_names:
                findings.append(
                    _clip_finding(
                        "clip-pose-bone-missing",
                        f"Pose {pose_name!r} in clip {clip.name!r} animates missing bone "
                        f"{bone!r}.",
                        recipe_label=recipe_label,
                        path=f"{path}.poses.{pose_name}.{bone}",
                        expected="an existing bone name",
                        actual=bone,
                        remedy="Correct the bone name; misspelled joints animate nothing.",
                    )
                )
            entry = value if isinstance(value, (list, tuple)) else (
                value.get("rot", [0.0, 0.0, 0.0]) if isinstance(value, dict) else None
            )
            if (
                not isinstance(entry, (list, tuple))
                or len(entry) != 3
                or any(
                    not isinstance(item, (int, float)) or isinstance(item, bool)
                    for item in entry
                )
            ):
                findings.append(
                    _clip_finding(
                        "clip-pose-invalid",
                        f"Pose {pose_name!r} in clip {clip.name!r} gives bone {bone!r} an "
                        "invalid rotation.",
                        recipe_label=recipe_label,
                        path=f"{path}.poses.{pose_name}.{bone}",
                        expected="three finite degrees, or {rot: [...], loc: [...]}",
                        actual=value,
                        remedy="Use [x, y, z] degrees for the joint.",
                    )
                )

    previous = -1.0
    for index, key in enumerate(keys):
        key_path = f"{path}.keys[{index}]"
        if not isinstance(key, dict) or "at" not in key or "pose" not in key:
            findings.append(
                _clip_finding(
                    "clip-pose-key-invalid",
                    f"Key {index} in clip {clip.name!r} needs both 'at' and 'pose'.",
                    recipe_label=recipe_label,
                    path=key_path,
                    expected="{at: seconds, pose: name}",
                    actual=key,
                    remedy="Give every key a time and a pose name.",
                )
            )
            continue
        at = key["at"]
        if not isinstance(at, (int, float)) or isinstance(at, bool) or float(at) < 0.0:
            findings.append(
                _clip_finding(
                    "clip-pose-key-invalid",
                    f"Key {index} in clip {clip.name!r} has an invalid time.",
                    recipe_label=recipe_label,
                    path=f"{key_path}.at",
                    expected="a non-negative time in seconds",
                    actual=at,
                    remedy="Use at: 0.0 for the first key.",
                )
            )
            continue
        if float(at) < previous:
            findings.append(
                _clip_finding(
                    "clip-pose-key-invalid",
                    f"Key {index} in clip {clip.name!r} moves backwards in time.",
                    recipe_label=recipe_label,
                    path=f"{key_path}.at",
                    expected="non-decreasing times",
                    actual=at,
                    remedy="Order keys from earliest to latest.",
                )
            )
        previous = float(at)
        if key["pose"] not in poses:
            findings.append(
                _clip_finding(
                    "clip-pose-missing",
                    f"Key {index} in clip {clip.name!r} selects unknown pose "
                    f"{key['pose']!r}.",
                    recipe_label=recipe_label,
                    path=f"{key_path}.pose",
                    expected=sorted(poses),
                    actual=key["pose"],
                    remedy="Add the pose to poses or correct the key.",
                )
            )
    return findings


def build_animation(
    recipe: Recipe,
    skeleton: BuiltSkeleton,
    clip: Clip,
    params: dict[str, Any],
    duration: float,
    loop: bool,
) -> dict[str, Callable[[float], Delta]]:
    """Build the per-joint time functions for one clip."""
    spec = REGISTRY[clip.generator]
    return spec.factory(recipe, skeleton, params, duration, loop)
