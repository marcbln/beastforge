---
title: "A creature declares its medium, and the manifest derives gravity and locomotion"
status: accepted
date: 2026-12-02
documentType: ADR
tags: [manifest, physics, animation, medium, schema]
---

# ADR 261202-11: A creature declares its medium; the manifest derives physics

## Context

Consumers kept re-deriving the same three facts per creature: does gravity apply,
what drag, and which locomotion clip to play when it moves. The first consumer
(`r-type`) hard-coded enemy drift. The second (`belt-riot`) needed human fighters
that fall, and a `reef-courser` that swims — the same manifest feeding both. A
game should not need to know that "fish" means "no gravity".

There was also a modelling problem: the animation registry had `gait` and `hover`
but no swimming clip, so a water creature could only be authored as a hovering
thing that happened to be in water.

Constraints from the existing contract:

- Recipes are inert data; no code, no per-recipe behaviour hooks.
- The manifest is the engine contract and is versioned.
- Output must be byte-identical for the same input (goldens).

## Decision

**`meta.medium` is a required-by-default declaration with four closed values —
`land`, `water`, `air`, `space` — and the manifest publishes the derived
`environment { medium, gravity, drag, locomotion }`.**

1. One table maps medium to a `MediumProfile`:

   | medium | gravity (m/s²) | drag | locomotion |
   | --- | --- | --- | --- |
   | `land` | `(0, -9.81, 0)` | 0.0 | `gait` |
   | `water` | `(0, -2.0, 0)` | 2.4 | `swim` |
   | `air` | `(0, -9.81, 0)` | 0.35 | `hover` |
   | `space` | `(0, 0, 0)` | 0.0 | `hover` |

   These are *gameplay* numbers: water is buoyancy-reduced and heavily damped so a
   fish holds a depth band instead of sinking; space has no down vector at all.
2. The mapping is a closed table with a `land` fallback. No per-recipe override,
   no expression language. A creature that needs different physics needs a new
   medium, which is a deliberate cost.
3. A `swim` clip generator joins the closed generator registry: an undulating
   spine with a lateral tail sweep, parameterised like the other locomotion
   generators, so water creatures do not need hand-authored clips.
4. Validation warns (`clip-medium-locomotion-mismatch`) when a recipe's clips
   contradict its medium — a `water` creature with only a gait and no `swim`, for
   example. A warning, not an error: a floating corpse in a lake is legitimate.
5. `schemaVersion` becomes `1.2`. The block is additive: `1.1` consumers ignore
   `environment` and keep working.

## Consequences

- A game reads `environment.locomotion` to choose a clip and
  `environment.gravity` to integrate, instead of branching on creature names.
  `belt-riot` uses `gait` + `land`; a water stage would need no new manifest field.
- Determinism is preserved: the table is pure, and goldens were regenerated once
  with the new block.
- `medium` is close to a *category* but must not become one. `meta.category`
  (`fighter`, `beast`, `machine`) describes anatomy; `medium` describes the
  environment. A biped can swim.
- The four values are a hard ceiling. A creature that should be "water with Earth
  gravity" is not expressible, and that is intentional: it is the case where a
  per-recipe override would start to grow into a scripting language.
- The warning is advisory, so a project that ignores it still gets byte-identical
  output; it costs a line in the report, not a failure.

## Alternatives considered

- **Per-recipe `physics:` block.** Rejected: every recipe becomes a place to
  disagree, and the manifest stops being a contract.
- **No manifest field; let each engine hard-code it.** Rejected: that is the
  status quo this replaces, and it puts the same table in every consumer.
- **Derive the medium from `meta.category`.** Rejected: a fish and a submarine are
  both `machine`/`beast`-ambiguous; environment is orthogonal to anatomy.
- **Add `swim` as a per-recipe authored clip only.** Rejected: every water
  creature would hand-author a wave cycle, and the registry exists to avoid that.

## Related

- [ADR 261114-1](ADR__261114-1__gltf-manifest-contract.md) — the manifest is the
  engine contract; `environment` is a new, additive block in it.
- [ADR 261114-4](ADR__261114-4__baked-joint-clips-and-event-frames.md) — `swim`
  is a baked generator like every other clip.
- `docs/recipes.md` — the recipe grammar documents `meta.medium`.
