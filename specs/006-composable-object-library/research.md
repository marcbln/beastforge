# Research — Composable Object Library

**Feature**: `006-composable-object-library` | **Date**: 2026-12-06

The spec has no `NEEDS CLARIFICATION` markers. The open questions below are
technical, and each is resolved against the existing codebase, the accepted ADRs
(261114-1 … 261202-1, 261206-13/14/15), and the repository conventions.

Format per decision: **Decision** · **Rationale** · **Alternatives considered**.

---

## D1 — Unit of the library: versioned object package

**Decision**: The unit is `name@MAJOR.MINOR.PATCH`. Source lives at
`library/objects/<name>/<version>.yaml`; one immutable version per file. A
reference always pins the exact version. Legacy `library/<category>/<name>.yaml`
files stay valid as single-version, uncatalogued objects until adopted.

**Rationale**: Mirrors the immutable preset layout from ADR 261116-8, which the
codebase already scans and versions (`parts/registry.py`). It keeps old versions
on disk so an exact pin stays rebuildable offline, and it avoids a big-bang move
of ~40 recipes. ADR 261206-13 fixes the package and catalog shape.

**Alternatives considered**: (a) One file per object with `meta.version` only —
cannot keep old versions resolvable from source, so a pinned instance breaks on
the next release. (b) Semver ranges — rejected by the spec and by determinism.
(c) Move every recipe immediately — breaks `library_paths()`, the viewer and the
goldens for no functional gain; the spec explicitly allows incremental migration.

---

## D2 — Two composition axes, decided by the slot

**Decision**: Keep `parts[]` as the structural axis (bone-bound presets merged
into the parent skin) and add `instances[]` as the spatial axis (whole objects
placed relative to the parent). No inference from a bone bind.

**Rationale**: ADR 261206-14. The codebase already has structural composition
(`parts/resolve.py`, one `SurfaceRange` per part). Spatial composition needs a
different output shape (own root, own skeleton, own node subtree), so one
recursive list with inferred semantics would make a schema-invisible behaviour
change.

**Alternatives considered**: One recursive `children[]` with `bind` inference
(rejected: detachable-vs-welded becomes invisible); spatial only (loses
deformation); structural only (cannot place a crate on a cart); boolean union
(destroys the detachment contract).

---

## D3 — Spatial instances in the GLB

**Decision**: Each instance becomes its own node subtree with its own mesh and
skin. Parent bones keep bare names; instance nodes are namespaced `<path>/<bone>`.
Attachment is node parenting: `world` → child of the parent root joint; `bone` →
child of the named bone; `socket` → a socket node under the bone, then the child.

**Rationale**: glTF already represents a scene as a node graph; a separate subtree
is the only representation that keeps the child's identity, pivot and skin intact
and detachable. Parenting the child's **root joint** (not its skinned mesh node)
is required because glTF ignores the transform of a node containing a skinned
mesh; joint global transforms then carry the attachment. The current writer
(`export/gltf.py`) already emits one mesh, one skin and a joint hierarchy, so this
is an extension, not a second exporter.

**Alternatives considered**: Flatten child geometry into the parent mesh with
baked transforms (loses per-object identity and the child pivot); a second GLB per
instance referenced externally (breaks single-package distribution and adds
runtime loading); merge skins (invalid: one skin cannot span two independent
skeletons without re-weighting).

---

## D4 — Sub-object identity

**Decision**: `object.subobjects[]` is an authored, ordered list of IDs that must
equal the built primitive names exactly. Each published entry carries
`{id, primitive}` where `primitive` is the index in the object's mesh. Instance
sub-objects are namespaced `<instance path>/<id>` in the manifest.

**Rationale**: ADR 261202-1 makes one primitive per box the detachment contract;
ADR 261206-13 makes the list authored so adding a board cannot silently renumber a
consumer's indices. Comparing against the built order catches missing, extra,
duplicate and reordered entries (FR-011). Publishing the primitive index makes
"detach exactly the authored geometry" a lookup, not mesh surgery.

**Alternatives considered**: Derive the list from geometry (rejected: no version
boundary, and cannot group boards); hash-based IDs (stable but opaque to authors
and consumers); a separate binary index file (more surface for no benefit).

---

## D5 — Bounds and origin

**Decision**: `object.origin` is the pivot in metres in the object's local frame
(used by motion and placement). `object.bounds` is `auto` (computed from own
geometry plus instances, in world rest pose) or explicit `{min, max}`; explicit
bounds must match the computed AABB within `1e-4 m`. `up: Y`, `forward: "-Z"`,
`unit: m` are the only supported values and must match the manifest.

**Rationale**: The manifest already publishes `bounds`, `units`, `upAxis`,
`forwardAxis`; making them declared and checked turns them from output into a
contract. `auto` avoids hand-maintaining numbers while still asserting the
result. The origin is what makes a wheel spin about its axle instead of its rim,
so it must be declared, not guessed.

**Alternatives considered**: Require explicit bounds only (drift on every edit);
derive origin from the root bone (the root is often at hip height, not the pivot);
support arbitrary up axes/units now (would need a conversion layer the spec puts
out of scope).

---

## D6 — Instance transform and parameter overrides

**Decision**: `transform` uses `{translation: [m], rotation: [deg X→Y→Z], scale:
[ratio]}`, consistent with boxes and extruded surfaces. `overrides` may set only
the child's declared `params[]`; type, range and enum rules are the existing
`params.py` rules.

**Rationale**: Reuses the established authoring convention instead of introducing
quaternions or matrices in YAML. Restricting overrides to declared params keeps
the child's skeleton, parts and boxes private (ADR 261206-14) and makes an unknown
override a stable error with a nearest-name suggestion, exactly like `--set`.

**Alternatives considered**: Full child-document patching (turns a composition
into a second authoring language); quaternion transforms (hostile to hand
authoring); no overrides (forces duplicate object versions for small variants).

---

## D7 — Cycle and depth control

**Decision**: Resolve instances with a path stack. A repeated `name@version` on
the current stack is `instance-cycle`; nesting beyond
`budgets.max_instance_depth` (default 4) is `instance-depth-exceeded`. Repeated
sibling references to the same object are legal.

**Rationale**: The spec names self-reference and deep nesting as edge cases.
A path stack distinguishes "the same wheel used four times" from "a cart that
contains itself". A budget field matches the existing `budgets` pattern and is
checked before building.

**Alternatives considered**: A global visited set (would reject legitimate reuse);
a fixed constant (not tunable per asset); relying on Python recursion limits
(unstable error and no stable finding).

---

## D8 — Motion is a channel, not a track

**Decision**: `instances[].motion[]` compiles to a manifest control channel with
`timebase: "global"`, `node`, `axis`, `mode`, `default_rate`, `phase` and, for
`oscillate`, `amplitude`. The GLB carries no track. The viewer and showroom
evaluate `angle(t)`; a runtime may override the rate.

**Rationale**: ADR 261206-15. Baking a continuous spin into quaternion keys needs
keys every ≤90°, snaps on loop unless `rate × duration` is a multiple of 360°, and
freezes a rate that gameplay must own (wheel/ground-speed matching). A channel is
a closed-form function of time, so it is loop-safe, small and deterministic.

**Alternatives considered**: Bake tracks (bloat, snap, frozen rate); constrain
rates to 360°/duration (lets the file format dictate authoring); channel without
a default rate (dead wheels in every preview); runtime-only with no declaration
(invisible motion, undocumented contract).

---

## D9 — Motion semantics per mode

**Decision**: `spin` is unbounded rotation at `default_rate` deg/s. `yaw` is a
bounded rotation channel in `[-180, 180]` deg with `default_rate` deg/s and
default 0. `oscillate` is `amplitude · sin(2π(default_rate·t + phase/360))` with
`amplitude` in deg and `default_rate` in Hz. `phase` is degrees for all modes.
Global time starts at 0 at stage load.

**Rationale**: Wheels and propellers need unbounded rotation; turrets need a
bounded angle a game can command; antennas and idle sway need periodic motion.
One axis per channel is enough (the spec's assumption); compound motion is several
channels. Degrees match every existing control and pose declaration.

**Alternatives considered**: Radians (inconsistent with the library); a single
"rotate" mode with optional bounds (ambiguous default and range semantics);
per-channel periods in seconds (less natural for a wheel rate).

---

## D10 — Determinism and caching across object boundaries

**Decision**: A child's geometry seed is derived from the child's own canonical
digest and resolved params, independent of the parent. The parent's build digest
includes the recursively pinned child documents (canonical JSON) in addition to
the parent document and preset documents. `fingerprint = sha256(model.glb)`.

**Rationale**: The child must be identical wherever it is placed (reuse and
caching), while the parent must invalidate when a child changes. This mirrors the
existing preset digest extension in `rng.build_digest`, so the viewer cache and
`provenance.recipeSha256` keep working.

**Alternatives considered**: Seed the child from the parent (same wheel differs per
cart, no cache reuse); omit children from the parent digest (stale parent artifact
after a child fix); hash the child GLB into the parent (circular and expensive).

---

## D11 — Material and texture merging

**Decision**: Collect materials from the parent and every instance in declaration
order. Deduplicate textures by PNG content SHA-256 and materials by
`(texture sha, metallic, roughness)`. Material names use the first namespaced
occurrence; primitives reference the merged index.

**Rationale**: Four wheels must not embed four identical PNGs. Content hashing is
already how the texture cache and manifest identify textures
(`texture/texforge_adapter.py`, `manifest.materials[].texture.sha256`), so it is
the natural key. Deterministic order is declaration order.

**Alternatives considered**: Namespace every child material (duplicate PNGs);
merge by name only (two different textures with the same material name collide);
re-render textures per instance (wasteful and unnecessary).

---

## D12 — Catalog shape, location and supersession

**Decision**: `library/catalog.json` (committed) is a canonical document with
`schemaVersion`, `toolVersion`, `generatedBy`, `objects[]` and `warnings[]`. Each
entry records name, version, status (`active`/`superseded`), `supersededBy`,
fingerprint, manifest/recipe hashes, category, tags, bounds, origin, orientation,
unit, sockets, sub-objects, instances, motion, thumbnail, package, package hash and
licence. Supersession is derived from the highest version per name.

**Rationale**: FR-017 lists exactly these facts. Deriving supersession avoids a
second hand-maintained field and cannot disagree with the version list. Keeping the
catalog next to the library makes it discoverable and lets the viewer read one
file; it is metadata only, so committing it does not violate the no-binaries rule.

**Alternatives considered**: A separate catalog repository (deferred by the spec);
a hand-written index (drifts); storing fingerprints in each recipe (couples source
to output and forces a source edit on every build).

---

## D13 — Package format and determinism

**Decision**: A package is a directory tree plus one archive:
`recipe.yaml`, `model.glb`, `manifest.json`, `thumbnail.png`, `LICENCE`,
`provenance.json`, archived as `<name>-<version>.zip` using stdlib `zipfile` with
`ZIP_STORED`, sorted entries, fixed `(1980, 1, 1, 0, 0, 0)` timestamps and mode
`0644`. No compression, because the GLB already embeds compressed PNGs and
`ZIP_STORED` removes any dependency on a zlib build.

**Rationale**: The spec requires a package a consumer can download without the
source repo, and SC-006 requires ten identical rebuilds. `ZIP_STORED` is
byte-deterministic with fixed metadata, works on every OS without extra tooling,
and adds no dependency. `zstd` is the repository's compression preference, but
Python 3.12 has no stdlib zstd writer; adding a dependency for a marginal size win
is not justified.

**Alternatives considered**: `.tar.zst` (needs a new dependency or a shell-out;
less friendly on Windows); `.tar.gz` (gzip timestamp/header issues, and the repo
prefers zstd over gzip); plain directory only (not a single download); deflated
ZIP (deflate output can vary across zlib versions).

---

## D14 — Thumbnail generation

**Decision**: Render the package thumbnail with the existing CPU rasterizer
(`showroom/raster.py`) at a fixed size, three-quarter view, rest pose, fixed light
and background. The PNG is a pure function of the built object.

**Rationale**: The showroom already renders deterministic frames without a GPU or
display server (`docs/architecture.md`), so it is the right tool and needs no new
dependency. A fixed view makes the thumbnail reproducible and catalog-diffable.

**Alternatives considered**: The browser renderer (not available offline in CI);
a screenshot of the viewer (non-deterministic); no thumbnail (the spec requires
one).

---

## D15 — Manifest version and additive fields

**Decision**: Manifest becomes `1.3`. Add `object` (origin, up, forward, unit,
bounds, subobjects), `instances[]` (path, object, version, fingerprint, attach,
transform, bounds, subobjects, motion) and `motionChannels[]`. Existing fields keep
their meaning; top-level `bounds` becomes the world AABB including instances.
Readers stay major-strict/minor-tolerant; 1.0–1.2 payloads still parse.

**Rationale**: ADR 261114-1 makes the manifest the consumer contract and requires
additive evolution within major 1. The current writer already emits `1.2`
(`export/manifest.py`), so 1.3 is the next minor. Publishing the child subtree and
the channels is what lets a consumer place, detach and drive the object without
reading the generator source (SC-008).

**Alternatives considered**: A separate per-object manifest only (forces a
consumer to chase references); a breaking 2.0 (unnecessary; every addition is
optional); embedding channels in `parts[].controls` (those target joints in one
skeleton; instances target nodes).

---

## D16 — CLI grammar

**Decision**: Noun-first commands consistent with `list`/`params`/`parts`:
`beastforge objects list|show|package|adopt|withdraw` and
`beastforge catalog build|verify`. Global flags keep their meaning; `--json`,
`--dry-run`, `--force`, `-o` are reused.

**Rationale**: `cli:command-grammar` requires one grammar, and the existing
commands are noun-first. A noun group (`objects`, `catalog`) keeps the primary
subject positional and everything else behind flags.

**Alternatives considered**: Verb-first (`beastforge publish`, `beastforge pack`) —
mixes grammars; a single `library` command with modes — hides the subject and
makes help poor.

---

## D17 — Migration path for pre-existing assets

**Decision**: `object` and `instances` are optional. A recipe without `object`
validates and renders as today and emits `object-interface-undeclared` (warning).
Catalog commands include only declared objects; `--strict` promotes the warning to
an error. `beastforge objects adopt <name>` writes a draft `object` block from the
current build for the author to review and commit.

**Rationale**: FR-020 and SC-007 require zero new failures while the catalog is
incomplete. An adopted block is authored (written once, reviewed, committed), not
derived at build time, so the version boundary is preserved. The command removes
the tedium without making the build the source of truth.

**Alternatives considered**: Require the block immediately (breaks every existing
asset); derive it at build time (no version boundary); hand-author every block
(slow and error-prone for 25-board props).

---

## D18 — Cross-language motion evaluation

**Decision**: One normative evaluation table in
`contracts/object-grammar.md`, implemented in Python (`anim/motion.py`) and in a
buildless ES module (`viewer/static/lib/motion.js`). A shared JSON test-vector
file (`tests/fixtures/motion_vectors.json`) is asserted by both the Python unit
test and a viewer contract test.

**Rationale**: The showroom and the browser must agree, and the viewer has no
build step or shared runtime with Python. A small shared vector file is the
cheapest way to prevent drift without a code generator.

**Alternatives considered**: Evaluate only in JS (showroom cannot preview motion);
evaluate only in Python and bake (contradicts ADR 261206-15); a WASM bridge (adds a
toolchain and a binary artifact).

---

## Resolved dependencies and integrations

| Area | Existing code | Integration |
|------|---------------|-------------|
| Recipe parsing | `model/loader.py`, `model/recipe.py` | `object`/`instances` are new optional sections on `Recipe` |
| Presets | `parts/registry.py`, `parts/resolve.py` | Child build reuses the same `PresetRegistry`; no change to preset grammar |
| Geometry | `pipeline.py`, `geometry/*` | Child build calls the same `prepare`/`build_mesh`; no new primitive |
| GLB | `export/gltf.py` | Extend to multiple meshes/skins/nodes; keep the single-object path byte-identical |
| Manifest | `export/manifest.py`, `model/manifest.py` | Additive 1.3 fields; `manifest_json` omission rules extended |
| Gate | `validation/gate.py` | New `validation/objects.py` group; instance resolution before mesh checks |
| Library scan | `library.py`, `config.py` | `library_paths()` adds `objects/*/*.yaml`; registry reuses `--library` |
| Viewer | `viewer/catalog.py`, `viewer/static/` | Catalog 1.2; stage reads `instances[]`/`motionChannels[]` |
| Showroom | `showroom/runner.py`, `showroom/raster.py` | Optional `motion` frame; instance transforms in preview |
| CI | `.github/workflows/pages.yml` | New `library.yml` runs `validate` + `catalog verify` |
| Docs | `docs/*`, README, SKILL | One owner document per new surface |

## Outstanding unknowns

None. Every spec requirement maps to a decision above. The only deferred items
(a separate catalog repository, package signing, LOD, CSG) are explicitly out of
scope in the spec.
