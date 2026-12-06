---
title: "An object is a versioned package with a declared interface"
status: accepted
date: 2026-12-06
documentType: ADR
tags: [library, packaging, catalog, versioning, determinism, gltf]
---

# ADR 261206-13: Object package contract

## Context

`library/` holds source recipes only. `showroom/` builds artifacts locally, on
demand, into a cache. Nothing in the repository is addressable by another program:
there is no way to ask for "the crate, version 1.2.0" and receive geometry,
materials, sockets and provenance without cloning this repository and running the
generator.

That was acceptable while beastforge was the only consumer. It stops being
acceptable once the library is meant to be *reusable* — by games, by other
generators, by tools that place objects in a scene. Reuse across a program
boundary needs an identity, a fixed set of promises, and a download.

Two contracts already point at the same shape. `ADR 261202-1` makes every box its
own primitive so a game can detach a crate's boards instead of simulating debris.
`ADR 261116-8` pins part presets by name and exact version. Both say: stable
identity beats convenience derivation.

## Decision

**The unit of the library is a versioned object package, and its interface is
declared in the recipe.**

1. Identity is `name@semver`. References pin an **exact** version, as presets do.
   There is no range resolution, no "latest".
2. An object declares an `object` block: `origin` (pivot), `up`, `forward`,
   `unit`, `bounds` (`auto` computes and asserts against `budgets`), `sockets[]`,
   and `subobjects[]`.
3. `subobjects[]` is **authored**, not derived, and is verified: a
   `subobject-mismatch` finding compares the declared IDs against the built
   primitives and fails on any missing, extra, duplicate or reordered entry. The
   declaration is the runtime detachment contract, so silently renumbering
   primitives when geometry is edited is forbidden. Changing the list requires a
   version bump.
4. A package artifact is `recipe.yaml + model.glb + manifest.json + thumbnail.png
   + LICENCE + provenance.json`. It is published as a release asset tagged
   `objects/<name>@<version>`.
5. A generated `catalog.json` (digest, bounds, sockets, subobjects, category,
   tags, thumbnail) is committed. CI rebuilds every catalogued object and fails on
   digest drift.
6. Binary artifacts are **not** committed to this repository.

## Consequences

- Consumers resolve `name@version` over the network and never run the generator.
  The repository stays source-sized instead of accumulating a binary asset store.
- The primitive list and subobject IDs become observable behaviour. Editing
  geometry without reconciling `subobjects[]` fails the build, which is the point.
- Two validation eras exist during migration: recipes without an `object` block
  warn (`subobjects-undeclared`), and the warning becomes an error once the
  catalog is clean.
- Publishing now depends on CI having a release step, so a broken release
  workflow blocks distribution but not local authoring.
- The sidecar manifest is now an external contract, not just an internal output.
  Additive fields are safe; reshaping requires an object version bump.

## Alternatives Considered

- **Derive `subobjects[]` from geometry.** Rejected: a derived list has no version
  boundary, so adding a board silently breaks every consumer that indexes boards.
  It also cannot express "these three boards are one detachable object".
- **Commit packages to the repository.** Rejected: binary churn, review noise on
  every re-bake, and unbounded growth in a repository that already regenerates
  goldens.
- **A separate catalog/artifact repository now.** Deferred: it buys a clean
  consumer boundary but needs a second CI pipeline and release coordination. It
  becomes correct once objects have external consumers; the package contract is
  the prerequisite either way, and it does not change when the artifacts move.
- **Semver ranges in references.** Rejected: undermines the byte-determinism
  promise and makes a rebuild depend on release timing.

## Related

- `ADR 261114-2` (offline deterministic generator)
- `ADR 261116-8` (versioned, anatomy-neutral part presets)
- `ADR 261202-1` (box primitives and the prop category)
- `specs/006-composable-object-library/spec.md`
