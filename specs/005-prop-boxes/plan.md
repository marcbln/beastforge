# Plan — Prop boxes

**Status:** implemented · **Depends on:** texforge `weathered-wood`,
`brushed-steel`, `leather`

## Implementation

1. `model/recipe.py`: add `Box` (`name`, `bone`, `center`, `size`, `rotation`,
   `material`) and `Recipe.boxes`; add `prop` to `Meta.category`.
2. `geometry/box.py`: six fixed, outward-wound faces; Euler X→Y→Z degrees; planar
   UVs in metres; every vertex weighted 1.0 to the bound bone.
3. `pipeline.build_mesh`: append boxes after surfaces and resolved parts.
4. `validation/boxes.py`: names, duplicate names, bone, positive sizes, finite
   centre/rotation, material reference. `check_geometry_present` accepts boxes;
   `check_skin` checks box weights; `check_closure` labels box ranges.
5. Materials/determinism/manifest references include boxes; `prop` is excluded
   from the core-clip requirement like `other`.
6. Schemas: `boxes`/`box` in the recipe schema, empty clips allowed, `prop` in
   recipe/manifest/catalog/library-list category enums.
7. Library: `wooden-crate` (25 boxes) and `riot-rod` (7 boxes); add a `rod`
   `strike` clip to all three fighters.
8. Viewer `CATEGORY_ORDER` includes `prop`.
9. Tests: box closure/volume/UV/weight unit tests; a prop contract test that
   validates every prop, checks mesh surface order, and validates a rendered prop
   manifest against the published schema.

## Why one primitive per box

A merged mesh would render the same but lose the only thing a destruction system
needs: the identity of a board. Keeping each box as its own primitive means the
GLB *is* the debris layout. This is a deliberate contract, documented in the
recipe grammar and ADR 261202-1.

## Verification

- `uv run beastforge validate` — clean for the library, including props.
- `uv run pytest` — box and prop contract tests, schemas, golden hashes.
- `uv run ruff check src tests`, `uv run mypy src`.
- Software showroom frames for both props inspected (crate reads as slatted
  boards; rod reads as a taped pipe).
