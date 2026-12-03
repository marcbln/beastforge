---
title: "Closed box primitives and a prop category"
status: accepted
date: 2026-12-03
documentType: ADR
tags: [geometry, props, schema, determinism, gltf]
---

# ADR 261202-1: Closed box primitives and a prop category

## Context

`beastforge` describes creatures: every asset has a skeleton, swept or shell
anatomy, and a gameplay manifest. `belt-riot` needed two non-creature assets:

- a **wooden crate** that reads as posts and planks, and that a game can break
  into the actual boards rather than faking debris; and
- a **riot rod** with a shaft, taped grip, bands, and a striking head.

The existing surface kinds cannot express either well. `swept-solid` and `shell`
are capsules/tubes; `rigid-part` is a capped capsule bound to one bone. A crate
made of capsules is the wrong silhouette, and hand-modelling the props inside the
game would duplicate the art pipeline, textures, provenance, and closure rules.
`category: other` still implies a creature-shaped asset and the schema required
five clips, which a static prop does not have.

## Decision

**Add a `boxes[]` section of closed, axis-aligned box primitives and a
`meta.category: prop`.**

1. A `Box` is `{name, bone, center, size, rotation, material}`. `center` and
   `size` are metres in the bound bone's local space; `rotation` is degrees
   applied X, then Y, then Z. Every vertex has weight 1.0 on that bone, so a box
   follows the rig and never deforms.
2. Boxes are authored as separate entries, not merged. Each becomes its own
   `SurfaceRange`, and therefore its own glTF primitive. This is the contract a
   runtime uses to detach a crate's boards; it is why the crate recipe lists 25
   boxes instead of one mesh.
3. Box UVs are planar per face at one texture tile per metre, so texforge wood
   and metal grain keeps a physical scale across long and short boards.
4. `prop` is a category, not a second pipeline. A prop is still a normal recipe:
   one root bone, at least one hit volume, materials by texforge name, the same
   closure/weight/budget gate. Props may attach clips, but `prop` (like `other`)
   does not require the five core creature clips.
5. The recipe and manifest schemas accept `boxes` and `prop`; the manifest still
   publishes `creature.category`, so a consumer can branch without a new field.

The box is deliberately un-beveled. A bevel would add faces and a parameter
surface that the destruction contract does not need; wear is carried by the
texture, and the closure gate proves the primitive is watertight.

## Consequences

- `wooden-crate` is 600 vertices / 300 triangles and `riot-rod` is 168 / 84;
  both are tiny compared with a fighter, and both pass the same gate.
- A game can use one GLB for the intact prop and the same primitive geometries
  for debris. Belt Riot's crate explosion has no second board list.
- The glTF primitive order is now observable behaviour. It is deterministic
  because recipe order is canonical; changing the order of `boxes[]` changes the
  GLB bytes and the runtime's board order.
- Props are skinned assets, not static meshes: they carry a one-joint skeleton.
  That keeps one export path, and attaching a rod to a hand is just parenting the
  scene to a bone, but it means a prop pays for a skin and inverse-bind matrix.
- `category: prop` adds a value to a previously closed enum. Consumers that
  validate against the old schema will reject it; that is a minor-version schema
  change, documented in the manifest and catalog schemas.
- Box rotation is Euler degrees, not a quaternion. It is readable in YAML and
  deterministic, but it cannot express a shape that needs more than one box; that
  is a modelling limit, not a runtime one.

## Alternatives considered

- **Build the props in the game with Three.js `BoxGeometry`.** Rejected: loses
  beastforge provenance, texforge textures, closure validation, and the shared
  bake; the crate would drift from the library.
- **Use `rigid-part` capsules.** Rejected on silhouette: a crate is flat boards.
- **Add a general mesh importer.** Rejected: out of scope, and it would let
  arbitrary open geometry into a gate whose value is closed solids.
- **One merged crate mesh plus a hand-written debris list.** Rejected: the game
  would maintain a second copy of the board layout, which is exactly the drift
  this pipeline exists to prevent.
- **A separate `prop` command/pipeline.** Rejected: a prop is a recipe; a second
  command would duplicate render, validate, cache, and viewer behaviour.

## Related

- `library/props/wooden-crate.yaml`, `library/props/riot-rod.yaml`.
- `src/beastforge/geometry/box.py`, `validation/boxes.py`.
- `specs/001-procedural-creature-generator/contracts/schema/recipe.schema.json`
  and `manifest.schema.json`.
- belt-riot [ADR 261202-3](../../../belt-riot/_ai/technical_decisions/ADR__261202-3__source-modules-esbuild-external-assets.md)
  — how those props are baked and loaded.
