---
title: "Structural parts and spatial instances are two explicit composition axes"
status: accepted
date: 2026-12-06
documentType: ADR
tags: [composition, schema, skinning, determinism, gltf]
---

# ADR 261206-14: Two composition axes

## Context

`specs/003-closed-part-library` gives recipes a `parts[]` slot: preset instances
bound to bones inside one skeleton, merged into one skinned mesh. That is
*structural* composition — a hand is palm plus fingers, and it must deform with
the hand bone.

It cannot express *spatial* composition — a crate resting on a cart, a rod held
in a fist, armour bolted to a shoulder. Those are whole objects with their own
root and their own pivot, and they must stay detachable. `ADR 261202-1` already
treats per-board primitives as a runtime contract for exactly this reason.

The design question was whether one recursive `children[]` list should cover
both, inferring from a bone bind whether the child is structural or spatial.

## Decision

**Two slots, and the slot — never an inference — decides the semantics.**

1. `parts[]` is structural: bone-bound presets, weighted to this object's
   skeleton, merged into its skin, one `SurfaceRange` chain per part. It deforms.
2. `instances[]` is spatial: `{name, object: "name@x.y.z", attach, transform,
   overrides}`. The child keeps its own root, skeleton and materials, and becomes
   its own node subtree in the artifact. It does not merge into the skin.
3. `attach` is one of `world` (static under the parent root), `socket` (follows a
   declared socket) or `bone` (rigid-follows a bone).
4. `overrides` may only patch the child's declared `params[]`. An instance can
   never reach into the child's skeleton, parts or boxes.
5. Instances contribute geometry, manifest data, sockets and volumes — **never
   clips or events**. Animation is not merged across an object boundary.
6. `instances[]` may nest. Self-reference and cycles are rejected with a stable
   finding; nesting is capped by depth.

## Consequences

- Ownership of skinning is unambiguous from the schema alone: anything in
  `parts[]` is geometry of this object, anything in `instances[]` is another
  object with its own identity.
- A hand cannot be an instance (it must deform), and a crate cannot be a part (it
  must detach). The two vocabularies make that explicit instead of leaving it to
  judgement.
- Manifests grow a subtree per instance, and primitive IDs are namespaced by
  object path (`cart/wheel-fl/board-3`).
- Two grammars must be documented and validated, and a newcomer must learn which
  one to reach for. That is the deliberate cost of not inferring.
- Every future composition feature has to answer "which axis?" before it can be
  designed, which keeps the two failure modes from bleeding into each other.

## Alternatives Considered

- **One recursive graph with inference.** Rejected: adding a bone bind to a child
  would silently change it from detachable to welded — a behaviour change with no
  visible schema diff, and exactly the class of bug the closure ADR was written to
  eliminate.
- **Spatial instancing only.** Rejected: a hand or a fused limb could then never
  be reused as an object, which is half of the stated goal.
- **Structural only (status quo).** Rejected: it cannot place a crate on a cart or
  a rod in a fist, so the library would stay non-composable.
- **Boolean union of instances into the parent mesh.** Rejected: destroys the
  detachment contract and the construction-bound weights (`ADR 261114-3`).

## Related

- `ADR 261114-3` (construction-bound skinning)
- `ADR 261202-1` (closed box primitives and the prop category)
- `specs/003-closed-part-library/contracts/parts-grammar.md`
- `specs/006-composable-object-library/spec.md`
