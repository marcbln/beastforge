# Feature 005 — Prop boxes

**Status:** implemented · **Type:** generator extension · **Consumers:** belt-riot,
viewer, any runtime that needs a static asset

## Problem

beastforge can make creatures and mechanical assemblies, but it cannot make a
useful **static prop**: a crate of planks, a bench, a barricade, a weapon. The
existing surface kinds are tubes and capsules; `rigid-part` is a capped capsule
bound to one bone. Hand-building props inside the game would duplicate the
material, closure, texture, and provenance pipeline, and would make the crate's
debris a second, drifting copy of its geometry.

A crate also needs a shape that a runtime can take apart: the boards must remain
identifiable, not be merged into one anonymous mesh.

## Requirements

- **FR-001** A recipe may declare `boxes[]` entries with `name`, `bone`,
  `center`, `size`, optional `rotation` (degrees X→Y→Z), and `material`.
- **FR-002** A box is a closed, outward-wound solid with positive signed volume,
  planar UVs at one texture tile per metre, and weight 1.0 on exactly one bone.
- **FR-003** Every box is appended as its own `SurfaceRange` and glTF primitive;
  box order and names are stable, deterministic contract.
- **FR-004** `meta.category: prop` is accepted by recipe, manifest, catalog, and
  library-list schemas. Props require a skeleton and a hit volume, and do not
  require the core creature clips.
- **FR-005** `surfaces`, `parts`, and `boxes` are all optional, but at least one
  must be present (`recipe-empty-geometry`).
- **FR-006** The closure, weight, material, budget, and determinism gates cover
  boxes with stable finding codes.
- **FR-007** Two worked recipes ship: `wooden-crate` (25 boards) and `riot-rod`
  (shaft, grip, bands, collar, head).
- **FR-008** The shipped fighter recipes gain a fast right-hand `rod` strike clip
  with an `impact` event, so a carried weapon has frame data from the manifest.

## Scenarios

```gherkin
Scenario: A crate is a pile of boards
  Given library/props/wooden-crate.yaml
  When it is rendered
  Then the mesh contains one surface range per box
  And every range passes the closed-solid gate

Scenario: A prop is valid without creature clips
  Given a category prop recipe with boxes and a hit volume
  When beastforge validate runs
  Then it reports no clip-missing-core error

Scenario: A box follows exactly one bone
  Given a box bound to root
  When the skinned mesh is inspected
  Then every vertex has weight 1.0 on root
```

## Out of scope

- Arbitrary mesh import, CSG, bevels, or boolean operations.
- A prop animation editor; props may use the existing clip generators.
- Multi-bone deforming boxes.
