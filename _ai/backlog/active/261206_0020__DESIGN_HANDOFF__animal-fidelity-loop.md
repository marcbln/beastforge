---
filename: "_ai/backlog/active/261206_0020__DESIGN_HANDOFF__animal-fidelity-loop.md"
title: "Design Handoff: reference-photo fidelity loop for the animal library"
createdAt: 2026-12-06 00:20
updatedAt: 2026-12-06 00:20
status: draft
tags: [design, fidelity, animals, reference, authoring, determinism]
documentType: DESIGN_HANDOFF
project: beastforge
priority: low
adrs:
  - "_ai/technical_decisions/ADR__261114-2__offline-deterministic-generator.md"
  - "_ai/technical_decisions/ADR__261116-7__closed-solid-part-contract.md"
  - "_ai/technical_decisions/ADR__261206-13__object-package-contract.md"
relatedSpecs:
  - "specs/004-character-studio/spec.md"
  - "specs/006-composable-object-library/spec.md"
---

# Design Handoff: reference-photo fidelity loop for the animal library

## Context

While designing the composable object library (`specs/006-composable-object-library/spec.md`)
the question of *quality* came up, and with it the idea of driving an animal's
proportions from reference photographs — "a giraffe, and the AI iterates until
the model looks awesome". The design conversation settled the shape of that loop:
what it optimizes, what it is allowed to produce, and where it must not go. It was
deliberately **not** turned into a spec, because the library contract has to land
first and this may never be worth building. This handoff exists so the idea and
its reasoning survive; it is referenced from no ADR and no plan.

## Decisions

1. **The loop's only output is an ordinary recipe.**
   *Rationale:* the library's promise is "a recipe, not a solver run, produced the
   output" (`_ai/technical_decisions/ADR__261114-2__offline-deterministic-generator.md`).
   An authoring tool may search; the committed artifact must stay a deterministic
   document that rebuilds byte-identically.
   *Rules out:* any search, sampling or model call inside `render`/`validate`/CI;
   any asset whose geometry cannot be reproduced from the committed recipe.

2. **Reference photos are measurement inputs, never textures.**
   *Rationale:* what transfers from a photo is proportion and silhouette. Sampling
   its pixels brings licensing exposure and a texture pipeline the engine does not
   have; it also contradicts the "design the grammar, not the IP" line already held
   for the fighter roster (`_ai/backlog/active/261130_1030__DESIGN_HANDOFF__fighter-roster.md`).
   *Rules out:* photo projection, image-based texturing, baking a photogrammetry
   mesh into the library.

3. **Fidelity is a number, and it is measured before anything aesthetic happens.**
   *Rationale:* a vision model asked "does this look better?" answers yes
   indefinitely; a fixed score is the only way to tell improvement from churn. The
   loop must be able to declare convergence.
   *Rules out:* an open-ended "iterate until awesome" loop; subjective judgement as
   the primary signal.

4. **Measurement is silhouette overlap plus proportion error, on orthographic
   views.**
   *Rationale:* the showroom already renders orthographic frames on a CPU
   rasterizer (`src/beastforge/showroom/raster.py`), and an animal's read is its
   outline. Perspective and lighting differences would swamp the signal.
   *Rules out:* comparing beauty renders to photographs; per-pixel texture
   similarity as a fidelity metric.

5. **Landmarks are committed as a measurement document per animal, not as photos.**
   *Rationale:* the durable artifact is "shoulder height 3.0 m, neck 1.8 m of it".
   A table is reviewable in a diff and raises no licensing question.
   *Rules out:* committing reference imagery to the repository as a build input.

6. **The loop searches the closed slider vocabulary, not the geometry.**
   *Rationale:* the character studio already exposes 22 validated sliders, 8 of
   them facial (`specs/004-character-studio/spec.md`), and `height`,
   `neck_length`, `head_size`, `leg_length` are exactly a giraffe's proportion
   knobs. A closed vocabulary keeps every proposed candidate valid by construction.
   *Rules out:* free-form bone or surface editing by the loop; a second, unvalidated
   authoring path beside the studio.

7. **Art polish is a second, capped phase on the converged candidate.**
   *Rationale:* fidelity and appeal are different objectives; running them together
   lets appeal drag the silhouette away from the reference. Phase two exists but is
   bounded (a small number of rounds) and cannot modify proportions.
   *Rules out:* taste edits that move the measured score backwards.

## Rejected Alternatives

- **Neural mesh generation or photogrammetry import.** It would produce better-looking
  animals and destroy everything the repository is built on: no sweep vocabulary, no
  construction-bound weights, no closure gate, no rig or clip provenance, and no
  deterministic rebuild from a document. The whole validation stack would have to be
  bypassed for imported assets.
- **Vision-model judgement from round one.** Cheap to build and impossible to stop.
  The judge sees its own renders, has no baseline, and flatters iteration. Without a
  numeric floor there is no definition of done and no way to review the result later.
- **Comparing full-colour renders against photographs.** Lighting, material and
  background dominate the difference, so the score measures the renderer rather than
  the anatomy. It also creates pressure to copy the photo's texture.
- **Storing reference photos in the repository.** Expands the licence surface of the
  project for an input that only needs to yield a dozen numbers.
- **Human eyeballing with no score.** Does not scale past a handful of animals, leaves
  no reviewable evidence, and conflicts with a repository whose quality gates are all
  numeric.

## Constraints Discovered

- The showroom rasterizer is CPU-only and orthographic with four fixed views: front,
  three-quarter, side, rear (`src/beastforge/showroom/raster.py`, `ViewSpec` entries at
  lines 36-41). Side is the profile view that matters for a quadruped.
- Frame comparison already exists and is tolerance-based: `per_pixel_threshold` 8 and
  `changed_pixel_ratio` 0.001 (`src/beastforge/showroom/compare.py`,
  `docs/showroom.md:89`). It compares against beastforge's **own** previous output
  (`src/beastforge/showroom/reference.py` stores frames plus `structural.json`), never
  against an external image — the comparison primitive is reusable, the baseline concept
  is not.
- The showroom already measures bounds, vertices and triangles
  (`src/beastforge/showroom/structural.py`), and `manifest.bounds` is part of the
  published contract (`src/beastforge/model/manifest.py:177`). Size is machine-readable
  today.
- A giraffe already exists as a working base: four-bone neck chain
  (`neck-01`, `neck-02`, `neck-03`, `head`), ossicones as `rigid-part`, `torso-shell`
  body, `limb-tube` legs (`library/quadruped/giraffe.yaml`). A refit target exists
  without authoring new anatomy.
- texforge already ships `creature/giraffe`, `creature/leopard` and `creature/zebra`
  texture recipes (`../texforge/library/creature/`), so coat pattern is a parameter
  problem, not a texture-authoring problem.
- The library has 22 non-part assets and 29 part presets, so the loop has real bases to
  refit rather than a blank vocabulary.
- The character studio's catalog is 22 sliders with 8 face controls
  (`uv run beastforge character schema`; spec 004), and slider names map onto animal
  proportions without a second vocabulary.
- Surfaces are limited to `swept-solid`/`shell`/`rigid-part`, boxes and extruded
  silhouettes (`specs/003-closed-part-library/contracts/parts-grammar.md`, spec 005).
  There is no fur, no fine facial topology, and no bevel. The loop can converge on
  proportions and outline; it cannot converge on photorealism.
- Closure is mandatory per part with no escape hatch (`ADR 261116-7`). A photo-fit loop
  cannot hide a hole or an open seam with a texture or a two-sided material.
- Showroom goldens are committed, so changing a refit animal's geometry changes goldens
  and derived assets — the same regeneration cost recorded for the 0.4.0 release
  (`CHANGELOG.md`).
- Silhouette arithmetic can stay in dev tooling: `numpy` and `Pillow` are runtime
  dependencies, `trimesh` is already a dev dependency (`pyproject.toml`).

## Open Questions

1. **Where do reference photographs live if they are never committed?** Owner: repository
   owner. Options are a git-ignored local folder, an external path outside the repo, or
   no stored image at all — only the landmark table, with the photo cited by URL.
2. **Who produces the landmark table — a person tracing the photo, or a vision model
   proposing proportions that a person confirms?** Owner: the authoring-tool design.
   Automatic extraction without confirmation would put an unaudited number into the
   fidelity score.
3. **Is scoring done on the existing four orthographic views, or on a dedicated
   side-only profile render at a higher resolution?** Owner: whoever writes the feature.
   The giraffe argues for a dedicated profile view; a fighter would argue otherwise.
4. **Which animal is the first target?** Owner: content. The giraffe is the cheapest
   honest test (already modelled, proportion-driven, brutal on neck length), but refitting
   an existing asset changes goldens and derived recipes.
5. **Does a refit animal keep its slug, or become a new version of the object?** Owner:
   library catalog. This is now a contract question under
   `_ai/technical_decisions/ADR__261206-13__object-package-contract.md`, not a detail:
   a geometry change without a version bump fails the catalog check.
6. **What is the cost ceiling for the art phase?** Owner: whoever operates the loop.
   A capped round count needs a per-run image budget, otherwise "capped" only means
   "until someone notices".

## Scope Boundary

**In scope**

- A committed landmark/proportion document per animal, in metres and ratios.
- A side-profile silhouette and proportion score against that document.
- A refit operation that proposes slider deltas on the character catalog until the
  score passes, with a maximum iteration count.
- A capped art phase that may adjust materials, colour and non-proportional detail, and
  may not move the measured score backwards.
- Committing the winning recipe together with its measured score and the landmark
  document it was fitted against.
- Documentation of the loop as an authoring tool, with an explicit statement that it
  never runs in the build.

**Out of scope**

- Neural mesh generation, photogrammetry, or any imported geometry.
- Photo-derived textures or image projection of any kind.
- Rig, clip, socket or volume changes to the animal; the loop fits proportions, not
  anatomy.
- Multi-view 3D reconstruction from photographs.
- Automatic landmark extraction from arbitrary photos with no human confirmation.
- Any network access from `render`, `validate`, `showroom` or CI.
- Refitting humans, fighters or props; the objective is animal proportion fidelity.
- Publishing refitted assets as catalog objects; that belongs to the object-package
  feature, not to this loop.

## Next Artifact

A spec (`/speckit.specify`, next free number) only if and when the loop is actually
wanted; until then this document is the sole record. The first thing that spec must
resolve is Open Question 2, because an unconfirmed landmark table makes the fidelity
score unauditable.
