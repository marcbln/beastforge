---
title: "Instance motion is a control channel on global time, not a baked track"
status: accepted
date: 2026-12-06
documentType: ADR
tags: [animation, controls, composition, gltf, determinism]
---

# ADR 261206-15: Instance motion as control channels

## Context

`ADR 261116-9` established control contracts and baked automatic motion:
`src/beastforge/anim/auto.py` evaluates `RotateAuto`, `SwayAuto` and `BobAuto` at
fixed sample times and bakes the result into clips. `specs/003-closed-part-library/
contracts/controls.md` already declares an unbounded rotation channel (`mode:
rotation, unbounded: true`), and the manifest publishes `controls[]`.

Those behaviours target a joint inside one skeleton. A wheel on a cart, or a
propeller on a mech, is a *spatial instance* — a separate object with its own
node. It needs to turn, and three facts point away from baking:

1. glTF rotations are quaternions, so a continuous spin needs keyframes every
   ≤ 90° to avoid shortest-path interpolation. A three-second wheel is dozens of
   keys per wheel per clip.
2. A baked spin snaps on clip loop unless `rate × duration` is a multiple of 360°
   — an authoring constraint invented by the file format.
3. A rolling wheel's angular speed must match ground speed or it skates. Baking
   freezes the rate; gameplay owns it.

## Decision

**Motion on an instance compiles to a control channel, not to animation data.**

1. `instances[].motion[]` declares `{name, axis, mode, default_rate, phase}`, with
   `mode` one of `spin`, `yaw`, `oscillate`.
2. The compiler emits a manifest control channel (`unbounded` for spin) plus a
   `default_rate`. The GLB carries **no** motion track.
3. Channels are evaluated on **global time**, not clip time, so the value is
   continuous across clip boundaries and across clips of different lengths.
4. Viewers and the showroom animate instances at `default_rate` by reading the
   channel, so a preview never looks dead. A runtime may override the rate; the
   channel is unbounded.
5. Joint-level automatic motion keeps its existing baked semantics. This ADR
   governs instance motion only.

## Consequences

- Artifacts stay small and the motion stays a closed-form function of time: no
  sampling, no simulation, no drift, still byte-deterministic.
- Loop snap cannot occur because there is no track to loop.
- Wheels, propellers and turrets are driver-controlled, which is what gameplay
  needs; a consumer that ignores controls sees a static wheel rather than a wrong
  one.
- A viewer that does not understand channels shows no motion, so the channel set
  becomes part of the object contract and must be documented with the package.
- Two placements of the same wheel differ only by `phase` when a visual offset is
  wanted; nothing is duplicated.

## Alternatives Considered

- **Bake tracks for instances.** Rejected: file bloat, loop snap, and a frozen
  rate that gameplay cannot correct.
- **Constrain baked rates to 360°/clip-duration.** Rejected: lets the file format
  dictate authoring, and breaks the moment a clip is re-timed.
- **Channel only, no default rate.** Rejected: every preview, showroom sheet and
  dumb consumer would show a dead wheel.
- **Runtime-only animation with no declaration.** Rejected: the motion then lives
  in game code, invisible to the library and undocumented in the manifest.

## Related

- `ADR 261116-9` (control contracts and baked automatic motion)
- `specs/003-closed-part-library/contracts/controls.md`
- `ADR 261206-14` (structural parts and spatial instances)
- `specs/006-composable-object-library/spec.md`
