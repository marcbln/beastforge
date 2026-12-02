---
title: "A face is closed-solid geometry on facial bones, not a painted texture"
status: accepted
date: 2026-12-02
documentType: ADR
tags: [fighters, anatomy, faces, parts, textures, uv]
---

# ADR 261202-12: A face is geometry, not a texture

## Context

The first fighters shipped with a featureless head. At the camera distance
`belt-riot` uses — roughly 8 m, a 40° FOV, a 1.9 m figure around 200 px tall —
an empty head reads as a mannequin, and the whole cast looks unfinished. Faces
had to arrive without breaking the two core constraints: closed swept solids
bound to bones, and recipes that are inert data.

Painting a face was the cheap option and it fails for a structural reason: the
head is a swept cylinder, so its UV seam runs **down the front of the face**. Any
painted eye or mouth straddles the seam, and the two halves sample opposite ends
of the texture — at a side camera the seam is directly in view. Fixing it means
re-authoring the head's UV layout, which changes every existing head surface.

Faces also need to move: a jaw that does not open makes a roar clip pointless, and
the two fighters that already had `roar`/`hurt`/`death` clips would gain nothing.

## Decision

**Facial features are ordinary closed-solid parts — the same contract as limbs —
placed on facial bones, with five new versioned part presets.**

1. Five presets ship: `humanoid-eye`, `humanoid-brow`, `humanoid-nose`,
   `humanoid-mouth`, `humanoid-ear`, each `1.0.0` and immutable like the rest.
   They are small swept solids/capsules, so they inherit construction-bound
   skinning, closed-solid validation, and material assignment for free.
2. A **facial bone vocabulary** is the contract, not a schema rule:
   `eye-l`, `eye-r`, `brow-l`, `brow-r`, `nose`, `jaw`, `mouth`, `ear-l`,
   `ear-r` — children of `head`, except `mouth`, which is a child of `jaw`. Recipes
   address the same names, so a face is portable between fighters.
3. The jam: `mouth` on the `jaw` bone means opens/closes are ordinary joint
   rotations, already supported by `pose-track` and the `roar` generator. No new
   animation machinery, no morph targets, no shape keys.
4. Eyes are two parts: a socket/dome preset plus a texforge `eye-iris` material.
   The iris recipe samples the cap-disc UV radius (`1/(2π) ≈ 0.159`) so it lands
   on the spherical cap rather than wrapping the whole part.
5. Skin uses a texforge `skin-face` recipe at a material level — still procedural,
   still baked into the GLB, still no image files.
6. The three fighters were patched rather than regenerated from a new template,
   and each bumped to recipe `1.1.0`; goldens and showroom references were
   regenerated and re-verified.

## Consequences

- Faces cost a handful of extra parts and bones, not a new pipeline. A new fighter
  gets a face by including the same preset block.
- Facial animation is free: the jaw already animates, so `roar` and the death
  clip read as expression instead of a tilting head.
- Silhouette is unchanged; the features are inset and sized to read at brawler
  distance. Close-up inspection is not a goal — a 200 px head cannot carry fine
  detail, and the camera never gets closer.
- UV pressure moves off the head: the iris material must live inside the cap-disc
  radius, which is a texforge recipe constraint, documented in the recipe.
- The head remains a single closed solid, so we did not have to touch its UVs or
  its existing surfaces — the reason the texture route was rejected.
- Versioning debt: five more presets to keep stable. They are tiny and unlikely to
  need revision, but a change to any of them invalidates fighter recipes that pin
  `1.0.0`, exactly like the biped presets.

## Alternatives considered

- **Paint the face into the head texture.** Rejected: the cylinder UV seam runs
  down the front; every feature would be split at the exact place the camera
  looks.
- **Re-author the head's UVs and then paint.** Rejected: touches every head
  surface and every existing head material, and still gives no jaw articulation.
- **Morph targets / blend shapes for expression.** Rejected: glTF morphs would
  need a new export path, and the rig already has a jaw joint.
- **A single baked "face mesh" part.** Rejected: one part bound to one bone
  cannot open a mouth, and it would need its own validation carve-out.
- **Skip faces; imply them with shadow and hair.** Rejected: at 200 px the head
  is mostly flat shading, and the cast read as unfinished.

## Related

- [ADR 261116-7](ADR__261116-7__closed-solid-part-contract.md) — the part contract
  the facial presets inherit.
- [ADR 261116-8](ADR__261116-8__versioned-anatomy-neutral-presets.md) — presets are
  immutable, versioned, and anatomy-neutral.
- [ADR 261130-10](ADR__261130-10__biped-anatomy-and-fighter-moves.md) — the biped
  joint vocabulary and `pose-track` that animate the jaw.
