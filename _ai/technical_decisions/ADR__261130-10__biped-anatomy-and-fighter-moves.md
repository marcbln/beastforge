---
title: "A biped anatomy and two data-first move generators"
status: accepted
date: 2026-11-30
documentType: ADR
tags: [fighters, biped, animation, generators, parts, roster]
---

# ADR 261130-10: Biped anatomy and fighter moves

## Context

beastforge could generate quadrupeds, swarms, bosses, and machinery, but nothing
humanoid. A roster of human fighters is the cheapest way to make the library
readable as a cast: people recognise bodies long before they recognise
creatures. Adding humans could have meant a second pipeline, a separate rig
grammar, or hand-built models. All three would split the product.

The engine's existing constraints shaped the answer:

- Skeleton-first recipes, one root, named bones, contiguous chains.
- Geometry is closed swept solids and capsules bound to one or two joints.
- Clips come from a **closed** generator registry and are baked at 60 Hz.
- Recipes are inert data; no code, no runtime procedural animation.
- Parts are immutable, versioned presets with `@slot` bone roles.

## Decision

**One rig grammar, a convention for the joints, two new generators.**

1. `meta.category` gains `fighter`. It changes nothing structural; it marks a
   humanoid and turns on the core-clip requirement.
2. A **shared biped joint vocabulary** is the contract, not a schema rule:
   `hips`, `spine-01`, `spine-02`, `chest`, `neck`, `head`, `crown`,
   `upper-arm-<l|r>`, `forearm-<l|r>`, `hand-<l|r>`, `thigh-<l|r>`,
   `shin-<l|r>`, `foot-<l|r>`. Generators resolve limbs from these names, and
   poses are portable between fighters because they address the same joints.
3. The rest pose is an **A-pose**: arms hanging with a small outward rest
   rotation about Z. Every joint then swings about local X — shoulder forward,
   elbow forward, knee backward — so one sign convention drives arms, kicks, and
   torso twist.
4. `strike` is procedural: a chamber → extension → recovery curve with a torso
   counter-rotation and a root lunge, parameterised by `side`, `kind`, three
   timing windows, `reach`, and `twist`.
5. `pose-track` is data: a named pose library (`bone → degrees`, deltas from
   rest, composed X→Y→Z) interpolated over keyed times. Signature moves,
   stances, taunts, and victories are authored without adding a generator per
   move, which keeps the registry closed.
6. Twelve `humanoid-*`/`cloth-strip` presets ship as the anatomy, and three
   fighters ship as a vertical slice: a lean striker, a heavy grappler, and a
   horned brute that reuses beast parts.
7. `showroom --sheet` composes front frames into a labelled contact sheet: the
   roster is a deliverable, not an afterthought.

## Consequences

- A new fighter is a recipe plus overrides, not a new subsystem. The full cast
  shares one skeleton vocabulary, one pose library, and one move grammar.
- `attack.impact` already existed; with a real strike curve the manifest carries
  the impact time and the clip length — startup and total recovery — which is
  what a fighting-game consumer needs. The published control addresses
  (`arm-l/swing`, `leg-r/knee`, …) also let an engine drive a fighter
  procedurally without a single new animation file.
- The recipe schema had to be corrected: `parts[]` was never published in
  `recipe.schema.json`, and `surfaces` required at least one entry even though
  the parts contract allows a body assembled entirely from presets. Both are
  fixed additively (surfaces `minItems: 0`, clip `params` is an open generator
  bag validated by the registry).
- Known limits, accepted deliberately: no IK, so a pose can slide a foot off the
  floor; no finger or face rig; cloth has no simulation, so it is authored as
  stiff chains and flat panels; and a rigid capsule cannot be a short band,
  which is why belts and cuffs are short *swept* parts between two bones.
- Popping: `strike` and `pose-track` are baked like every other clip, so engines
  still only need a standard glTF animation player.

## Alternatives considered

- **A second humanoid pipeline.** Rejected: two rigs, two validators, two
  manifests, and a viewer with a mode switch.
- **One generator per move** (`punch`, `kick`, `grab`, `taunt`, ...). Rejected:
  an unbounded registry and a code change per move.
- **A pose library as a shared file referenced by recipes.** Rejected: recipes
  must not reference files outside themselves and the texforge library; the pose
  block stays inline and inert.
- **Importing a mesh or a mocap clip.** Rejected: no external binaries, no
  non-deterministic input, no two-sided materials.

## Related

- [ADR 261114-3](ADR__261114-3__construction-bound-skinning.md) — weights fall
  out of construction; the limb bridge segment is invariant under X rotation.
- [ADR 261114-4](ADR__261114-4__baked-joint-clips-and-event-frames.md) — clips
  are baked, events are authoritative.
- [ADR 261116-8](ADR__261116-8__versioned-anatomy-neutral-presets.md) — presets
  are anatomy-neutral and versioned; the biped presets are the first humanoid
  family.
- [ADR 261116-9](ADR__261116-9__control-contracts-and-baked-auto-motion.md) —
  controls and automatic motion compose with authored generators.
