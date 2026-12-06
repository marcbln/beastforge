# Implementation Plan: Composable Object Library

**Branch**: `006-composable-object-library` | **Date**: 2026-12-06 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `specs/006-composable-object-library/spec.md`,
including its recorded assumptions and out-of-scope notes; existing contracts in
`specs/001-procedural-creature-generator/`, `specs/002-webgl-library-viewer/`, and
`specs/003-closed-part-library/`; accepted ADRs 261114-1 … 261202-1 and the three
ADRs written for this feature (261206-13, -14, -15); resolved conventions in
`_ai/conventions.md`.

## Summary

Turn the library from a flat set of finished recipes into a **composable,
versioned, distributable object library** without introducing a second generator.

1. **Object interface.** Every catalogued recipe gains an `object:` block:
   `origin` (the motion pivot), `up`, `forward`, `unit`, `bounds` (`auto` or
   explicit), and an authored, ordered `subobjects[]` list. The built primitives
   are checked against that list; a mismatch fails the gate. Pre-existing recipes
   without the block warn (`object-interface-undeclared`) so migration stays
   incremental.
2. **Two composition axes.** `parts[]` (from feature 003) stays the **structural**
   axis: bone-bound presets merged into the parent skin. A new `instances[]` is
   the **spatial** axis: `{name, object: "name@x.y.z", attach, transform,
   overrides, motion}`. A spatial child keeps its own root, skeleton, materials
   and sub-objects, and becomes its own node subtree in the GLB. It never
   contributes clips or events.
3. **Versioned object storage.** Objects that participate in composition and
   publishing live at `library/objects/<name>/<version>.yaml`, mirroring
   `library/parts/`. Exact pins resolve offline and old versions stay resolvable.
   Legacy `library/<category>/<name>.yaml` files keep working and are not
   catalogued until adopted.
4. **Motion channels.** `instances[].motion[]` declares `spin`, `yaw` or
   `oscillate` on an axis with a default rate and phase. It compiles to a manifest
   control channel evaluated on **global time**; the GLB carries no track. The
   viewer and showroom animate it at the default rate, and a runtime may override
   the rate without re-baking.
5. **Package, catalog, distribution.** Each object version builds a deterministic
   package (`recipe.yaml`, `model.glb`, `manifest.json`, `thumbnail.png`,
   `LICENCE`, `provenance.json`) archived as a `.zip`. A committed
   `library/catalog.json` records every published version with its GLB
   fingerprint, interface, category, tags, supersession and package path. CI
   rebuilds every catalogued object and fails on fingerprint drift. Old versions
   remain resolvable and are refused for withdrawal while referenced.

The existing library keeps rendering: the object block is additive, legacy files
still parse, and the GLB/manifest changes are additive within major 1.

## Technical Context

**Language/Version**: Python 3.12+ (`uv` managed). No new runtime language. The
viewer remains buildless ES2022 modules; no Node or bundler.

**Primary Dependencies**: Existing runtime dependencies only — `numpy`,
`pydantic` v2, `PyYAML`, `typer`, `rich`, `Pillow`, `texforge`. Deterministic
packaging uses the **stdlib** `zipfile` (`ZIP_STORED`) so no compression library
is added and archive bytes do not depend on a zlib version. `trimesh` stays a
dev-only independent consumer.

**Storage**: Filesystem only.
- Versioned objects: `library/objects/<name>/<version>.yaml` (one immutable
  version per file, name = directory, version = file stem).
- Legacy assets: `library/<category>/<name>.yaml` (unchanged; warns until
  adopted).
- Structural presets: `library/parts/<name>/<version>.yaml` (unchanged).
- Committed catalog: `library/catalog.json` (generated, never hand-edited).
- Build outputs: existing `dist/<name>/<name>.glb` + `.manifest.json` pair.
- Packages: `dist/packages/<name>/<version>/` tree plus
  `<name>-<version>.zip` (never committed).
- Viewer cache: existing content-addressed cache, keyed by the extended build
  digest.

**Testing**: `pytest` layers — unit (object models, instance resolver, cycle and
depth, sub-object matching, motion evaluation, material dedup, archive
determinism), contract (object grammar schema, manifest 1.3 additive
compatibility, catalog schema, package layout, no child clip leakage), integration
(cart/mech/turret validate-render-inspect, `objects`/`catalog` CLI, viewer
catalog and motion), determinism (two builds and two packages byte-identical;
ten rebuild fingerprints identical), defect corpus (missing version, cycle, depth,
bad attach, unknown override, subobject drift, fingerprint drift, withdrawal while
referenced), golden (regenerated hashes), and the existing opt-in viewer smoke
check. Default `pytest` stays offline and browser-free.

**Target Platform**: Same as 001/002/003: Linux/macOS/Windows, Python 3.12,
offline authoring; desktop browsers with WebGL for the viewer.

**Project Type**: Single Python package (`src/beastforge/`) with an in-repo
versioned object library, a buildless static viewer, and a Spec Kit artifact set.

**Performance Goals**:
- Catalog scan of ~50 object versions stays under 1 s (one registry scan, no
  geometry build).
- One object build (with its instance tree) stays within the existing render
  envelope; instances reuse child geometry seeds, so a wheel is built once per
  distinct `(child digest, resolved params)`.
- `catalog verify` rebuilds every catalogued object in under two minutes on a
  developer machine; CI runs it once per push.
- Viewer stage renders a composed object at 60 fps on the existing WebGL path.

**Constraints**:
- **Determinism**: identical recipe, pinned presets, pinned instance documents,
  resolved parameters and tool version produce byte-identical GLB, manifest,
  package and catalog entry. No wall clock, locale, hostname, or unordered
  iteration may reach geometry, JSON, archive metadata or thumbnails.
- **Offline**: authoring, validation, composition and rebuild require no network.
- **Exact pins**: `name@MAJOR.MINOR.PATCH` only; no ranges, no implicit latest.
- **No binaries in source control**: packages and catalog thumbnails are release
  artifacts; only `library/catalog.json` (metadata) is committed.
- **Additive compatibility**: recipes without `object`/`instances` remain valid;
  manifest 1.0–1.2 documents stay readable; viewer catalog 1.0–1.1 stays readable.
- **No mesh surgery**: spatial children stay separate node subtrees; structural
  parts stay merged; no boolean union.
- **Animation boundary**: child clips/events never merge into the parent.
- **Migration**: warnings first (`object-interface-undeclared`), errors only for
  objects that opt in or are catalogued.

**Scale/Scope**: ~40 existing recipes, ~10 catalogued object versions at first,
~5 new example objects (wheel, cart, crate promotion, propeller, turret dome),
nesting depth capped at 4. In scope: object interface, sub-object contract,
versioned storage, spatial instances, motion channels, manifest/catalog/package
contracts, viewer/showroom motion, CLI, tests, docs, ADRs, migration tooling. Out
of scope: scene editor, LOD/bevel/decimation, mesh import, boolean/CSG, merged
child animation, reference-image fidelity, a separate catalog repository, network
resolution at build time, and a package signing/registry service.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

> **Finding (surfaced, not silently passed):** `.specify/memory/constitution.md`
> is still the unfilled `[PRINCIPLE_*]` template. As with features 001–005, this
> gate is evaluated against the repository's authoritative resolved conventions
> (`_ai/conventions.md`, generated by `ruleman export`) and the accepted ADRs.
> Filling `constitution.md` remains a repo-hygiene follow-up and does not block
> this feature. No design choice conflicts with the example principles
> (Library-First, CLI Interface, Test-First, Integration Testing, Observability,
> Versioning, Simplicity).

| Gate (source) | Requirement | Status | How the design satisfies it |
|---------------|-------------|--------|-----------------------------|
| `architecture:separation` / `architecture:solid` | Core logic separated from IO/UI; modular | ✅ PASS | Object/instance models are inert; `objects/registry.py`, `objects/package.py`, `objects/catalog.py` are adapters; `objects/resolve.py`, `anim/motion.py`, `validation/objects.py` are pure; CLI/viewer are thin boundaries |
| `code:robustness` | Edge cases, errors, assertions | ✅ PASS | Stable findings for every edge case in the spec: missing version, cycle, depth, duplicate instance, bad attach, unknown override, subobject drift, interface mismatch, fingerprint drift, referenced withdrawal |
| `testing:unit` | New features have tests | ✅ PASS | Unit, contract, integration, defect, determinism and golden layers are enumerated in Project Structure |
| `docs:minimum-set` / `docs:readme` / `docs:architecture` / `docs:development` / `docs:api` / `docs:adr` / `docs:changelog` / `docs:style` / `docs:code-reference` / `docs:maintenance` / `docs:code-docstrings` / `docs:code-comments` / `docs:code-examples` | Documentation set linked and current | ✅ PASS | README/SKILL, `docs/architecture.md`, `docs/api.md`, `docs/recipes.md`, `docs/development.md`, `docs/cheatsheet-cli.md`, `CHANGELOG.md`, `specs/README.md` and the three ADRs are updated in the same change; new modules carry docstrings, runnable examples and a reference entry. `docs:operations` and `docs:environment-variables` are not triggered: this is not a deployable service and it adds no environment variable. |
| `maintenance:compatibility` | Backwards compatibility or migration path | ✅ PASS | `object`/`instances` are optional; legacy flat recipes keep loading; manifest 1.3 is additive; viewer catalog 1.2 is additive; `objects adopt` writes a reviewable draft block |
| `cli:command-grammar` / `cli:flag-vocabulary` | One grammar; canonical flags | ✅ PASS | Noun-first `beastforge objects …` and `beastforge catalog …`, matching `list`/`params`/`parts`; uses `--json`, `--quiet`, `--no-color`, `--dry-run`, `--force`, `-o` with existing meanings |
| `cli:streams` / `cli:exit-codes` / `cli:errors` | Results stdout, diagnostics stderr; stable exits/errors | ✅ PASS | Tables/JSON to stdout; warnings/progress to stderr; reuses `0/1/2/3/4`; not-found exits 4, validation/fingerprint drift exits 3 |
| `cli:cheatsheet` / `cli:help` / `cli:presentation` / `cli:accessibility` | Discoverable, themed, accessible output | ✅ PASS | New `## objects` / `## catalog` cheat-sheet sections; help and human output use the existing theme; `--json` stays undecorated |
| `release:semver` / `release:git-tags` | SemVer, one version source | ✅ PASS | Feature is a minor release; `beastforge.__version__` remains the single source; package tags use `objects/<name>@<version>` |
| ADR 261114-1 (manifest contract) | glTF + sidecar; major-strict/minor-tolerant | ✅ PASS | Manifest becomes 1.3 with additive `object`, `instances`, `motionChannels`; 1.0–1.2 payloads still parse |
| ADR 261114-2 (offline determinism) | Deterministic, offline, no hidden inputs | ✅ PASS | Exact pins, canonical JSON, sorted scans, fixed archive metadata, stdlib `ZIP_STORED`, no clock/locale |
| ADR 261114-3 (construction-bound skinning) | Weights at construction; 1–2 influences | ✅ PASS | Instances keep their own construction-bound skin; structural parts still expand to the same builders; no new skinning solver |
| ADR 261114-4 (baked clips/events) | Animation baked at generation; manifest timing authoritative | ✅ PASS | Parent clips remain baked; instance motion is deliberately **not** animation data and is documented as a control channel with a global timebase |
| ADR 261202-1 (box primitives) | One primitive per box; detachable | ✅ PASS | `subobjects[]` publishes the ordered primitive contract; boxes keep one primitive each; detach-by-primitive is tested |
| ADR 261206-13 (object package) | Versioned package with declared interface | ✅ PASS | `object` block, exact pins, package layout, catalog, CI fingerprint gate |
| ADR 261206-14 (two axes) | Slot, never inference, decides semantics | ✅ PASS | `parts[]` structural vs `instances[]` spatial; separate models, separate output paths, no bone-bind inference |
| ADR 261206-15 (motion channels) | Instance motion is a control channel on global time | ✅ PASS | `motion[]` → manifest channel, no GLB track, global time, default rate for previews |
| FR-003 / SC-007 (no regressions) | Existing assets still validate and render | ✅ PASS | Object block optional; legacy path unchanged; golden hashes regenerated only where additive output changes |

**Verdict**: **PASS** — no unjustified violations; no entries required in
Complexity Tracking. The constitution-template gap is a documented repo-hygiene
follow-up, not a design violation.

### Post-design re-check (after Phase 0 research + Phase 1 design)

Re-ran the gate against the concrete artifacts now written —
[research.md](./research.md), [data-model.md](./data-model.md),
[contracts/object-grammar.md](./contracts/object-grammar.md),
[contracts/manifest-additions.md](./contracts/manifest-additions.md),
[contracts/catalog.md](./contracts/catalog.md),
[contracts/catalog.schema.json](./contracts/catalog.schema.json),
[contracts/package.md](./contracts/package.md),
[contracts/findings.md](./contracts/findings.md),
[contracts/cli.md](./contracts/cli.md), and [quickstart.md](./quickstart.md):

- **Interface** — `origin`, orientation, unit, bounds, sockets and sub-objects are
  normative in `contracts/object-grammar.md`; the built primitive order is the
  check, and the finding is stable. ✅
- **Composition** — two axes, attach modes, overrides, cycle/depth and the
  no-clip-leak rule are normative in `contracts/object-grammar.md`; ownership is
  unambiguous from the slot. ✅
- **Manifest** — every addition is additive within major 1; 1.0–1.2 stay readable;
  `subobjects` publish primitive indices; motion channels publish a global
  timebase. ✅
- **Catalog/package** — fingerprint definition, supersession, withdrawal refusal,
  package contents and deterministic archive rules are normative in
  `contracts/catalog.md` and `contracts/package.md`. ✅
- **CLI/docs** — grammar, streams, JSON shapes and exit codes are normative in
  `contracts/cli.md`; every new surface has an owner document in Project
  Structure. ✅
- **Determinism** — the build digest includes recursively pinned object
  documents; child seeds are independent; two-build and ten-rebuild tests are
  planned. ✅
- **ADR gates** — no Node toolchain, no CDN, no committed binaries, no boolean
  union, no child animation merge, no two-sided rendering. ✅

**Post-design verdict**: **PASS**.

## Project Structure

### Documentation (this feature)

```text
specs/006-composable-object-library/
├── plan.md                          # This file
├── spec.md                          # Feature specification
├── research.md                      # Phase 0 decisions (D1–D18)
├── data-model.md                    # Phase 1 entities, invariants, state
├── quickstart.md                    # Phase 1 runnable validation guide
├── checklists/
│   └── requirements.md              # Spec quality gate (already present)
└── contracts/
    ├── object-grammar.md            # object block, instances[], motion[], attach, overrides
    ├── manifest-additions.md        # Manifest 1.3 additive fields and compatibility
    ├── catalog.md                   # catalog.json semantics, fingerprint, supersession
    ├── catalog.schema.json          # catalog.json structural schema
    ├── package.md                   # package contents, archive determinism, provenance
    ├── findings.md                  # new stable finding codes and severities
    └── cli.md                       # `objects` / `catalog` grammar, flags, JSON, exits
```

### Source Code (repository root)

```text
src/beastforge/
├── model/
│   ├── object.py                   # NEW ObjectInterface, Instance, Attachment,
│   │                               #     Motion, Transform, ObjectRef, ResolvedInstance
│   ├── recipe.py                   # + object, instances; instances count as geometry
│   ├── manifest.py                 # + object/instances/motionChannels, schema 1.3
│   └── findings.py                 # + objects/catalog finding groups
├── objects/                        # NEW composition subsystem
│   ├── __init__.py
│   ├── registry.py                 # adapter: versioned + legacy object scan, exact pins
│   ├── resolve.py                  # pure: instances -> ResolvedInstance tree + findings
│   ├── catalog.py                  # pure projection + adapter: build/verify catalog
│   └── package.py                  # adapter: deterministic package tree + ZIP_STORED
├── anim/
│   └── motion.py                   # NEW pure channel evaluation on global time
├── export/
│   ├── gltf.py                     # + multi-object nodes/skins/meshes, material dedup
│   └── manifest.py                 # + object/instances/subobjects/motionChannels
├── validation/
│   ├── objects.py                  # NEW interface, subobject, instance, motion checks
│   └── gate.py                     # + object/instance resolution and checks
├── pipeline.py                     # + object/instance composition, child seeds, digest
├── render.py                       # + recursive instance build, instance inventory
├── library.py                      # + versioned object paths, build digest over instances
├── rng.py                          # + object document set in build_digest
├── cli/
│   ├── app.py                      # + objects/catalog registration
│   ├── objects.py                  # NEW `beastforge objects ...`
│   └── catalog.py                  # NEW `beastforge catalog ...`
├── viewer/
│   ├── catalog.py                  # + currentVersion/versions, catalog 1.2
│   └── static/
│       ├── app.js                  # + instance subtrees and motion clock
│       └── lib/motion.js           # NEW channel evaluator (global time)
├── showroom/
│   ├── runner.py                   # + optional `motion` frame for channel-bearing objects
│   └── raster.py                   # + instance transforms for preview frames
└── mcp/server.py                   # + objects/catalog read-only tools (optional phase)

library/
├── objects/                        # NEW versioned object store
│   ├── wheel/1.0.0.yaml            # origin at the axle; no motion of its own
│   ├── propeller/1.0.0.yaml
│   ├── wooden-crate/1.1.0.yaml     # promoted from library/props/
│   ├── cart/1.0.0.yaml             # hull boxes + 4 wheels + 1 crate (US1)
│   ├── mech-drone/1.0.0.yaml       # propellers (spin)
│   └── gun-turret/1.1.0.yaml       # dome instance (yaw) + barrel (oscillate)
├── catalog.json                    # NEW generated, committed metadata
├── props/wooden-crate.yaml         # REMOVED after promotion
└── … existing recipes unchanged until adopted …

tests/
├── fixtures/
│   └── motion_vectors.json         # NEW shared Python/JS evaluation vectors
├── unit/
│   ├── test_object_models.py       # NEW interface/instance/motion validation
│   ├── test_instance_resolve.py    # NEW refs, attach, overrides, cycles, depth
│   ├── test_subobjects.py          # NEW missing/extra/duplicate/reordered
│   ├── test_motion.py              # NEW evaluation on global time, loop continuity
│   └── test_package_archive.py     # NEW deterministic ZIP bytes
├── contract/
│   ├── test_object_grammar.py      # NEW shipped objects conform
│   ├── test_manifest_v13.py        # NEW additive fields + 1.0–1.2 tolerance
│   ├── test_catalog_schema.py      # NEW catalog document conforms
│   ├── test_package_layout.py      # NEW package contents and hashes
│   └── test_no_child_clips.py      # NEW instances never contribute clips/events
├── integration/
│   ├── test_composition_render.py  # NEW cart/mech/turret validate + render + inspect
│   ├── test_objects_cli.py         # NEW human/JSON/exit-code behavior
│   └── test_catalog_cli.py         # NEW build/verify and drift detection
├── determinism/
│   └── test_composition_determinism.py  # NEW two builds + ten fingerprints
├── viewer/
│   └── test_motion_vectors.py      # NEW ES evaluator agrees with the shared vectors
├── defect_corpus/
│   └── test_defects.py             # + instance/interface/catalog defects
└── golden/
    ├── library.sha256              # regenerated
    └── catalog.sha256              # NEW catalog fingerprint snapshot

.github/workflows/library.yml       # NEW: validate + catalog verify on push
docs/
├── architecture.md                 # + object/instance/motion/catalog/package
├── api.md                          # + manifest 1.3, catalog, package provenance
├── recipes.md                      # + object block, instances, attach, motion, overrides
├── development.md                  # + publish/verify workflow, archive determinism
└── cheatsheet-cli.md               # + `## objects`, `## catalog`
README.md, SKILL.md                 # + composable objects and packages
CHANGELOG.md                        # + Unreleased Added/Changed
specs/README.md                     # + 006 index row
LICENSE                             # NEW MIT text, included in every package as LICENCE
```

**Structure Decision**: Feature 006 extends the existing single-package layout.
A new `src/beastforge/objects/` subpackage keeps the filesystem adapter
(`registry.py`), the package/archive writer (`package.py`) and the catalog
projection (`catalog.py`) separate from the pure resolver (`resolve.py`), matching
the `parts/` split. Versioned objects live under `library/objects/<name>/<version>`
next to the flat recipes so `--library` and `BEASTFORGE_LIBRARY` locate them with
no new configuration surface; `library_paths()` grows an explicit
`objects/*/*.yaml` branch and keeps excluding `parts/*/*.yaml`. `scan_with_warnings`
deduplicates by `(name, version)` with the versioned source winning, so `list`
never shows a promoted name twice while a legacy file is still present. The GLB
writer gains multi-object emission in place rather than a second exporter, so byte
determinism stays owned by one module. Motion evaluation lives in `anim/` because
the showroom and tests need it in Python, with a mirrored ES module for the
buildless viewer; the two are kept in lockstep by a shared contract table and a
cross-language test vector file.

## Design Overview

### Two composition axes

```text
recipe
├── surfaces[] / parts[] / boxes[]     structural geometry of THIS object
│     └── merged into one skinned Mesh, one SurfaceRange per entry
├── instances[]                        spatial composition (whole objects)
│     └── resolved recursively to a child BuiltObject
│           └── emitted as its own node subtree + mesh + skin
└── object.subobjects[]                ordered contract over THIS object's primitives
```

A child referenced by `instances[]` is never merged into the parent mesh, never
weighted to the parent skeleton, and never contributes clips or events. A child
referenced by `parts[]` is the opposite. The slot decides; nothing is inferred
from a bone bind.

### Object resolution

```text
library/objects/<name>/<version>.yaml        (ObjectRegistry, sorted scan)
        │
        ▼
recipe.instances[] {name, object, attach, transform, overrides, motion}
        │  resolve_instances (pure; registry + preset registry supplied)
        ├── parse name@MAJOR.MINOR.PATCH; exact lookup
        ├── resolve child params (declared only) with the existing params rules
        ├── build child via prepare() with the child's own digest/seed
        ├── validate attach target (socket/bone exists on the parent)
        ├── detect direct/indirect cycles on the path stack; enforce depth
        └── produce ResolvedInstance {path, built, attach, transform, motion, ...}
        ▼
pipeline.prepare(parent) + instance tree
        ▼
skeleton → parent mesh → child meshes → world bounds → manifest → GLB → gate → commit
```

Child geometry uses the child's own build digest, not the parent's, so the same
wheel is byte-identical in every parent. The **parent's** build digest includes
the recursively pinned child documents, so editing a child invalidates the
parent's cache and fingerprint.

### GLB emission

- Parent bones keep their bare node names (backward compatible).
- Each instance becomes a node subtree rooted at the child's root joint, named
  `<path>/<bone>`; its mesh node and skin are namespaced too.
- Attachment is a node-parenting decision:
  - `world` → child root is a child of the parent's root joint (follows the parent
    as a whole).
  - `bone` → child root is a child of the named parent bone.
  - `socket` → a socket node (`<bone>` + offset) is created under the bone and the
    child root is its child.
- Materials are deduplicated by texture content hash and PBR tuple, so four wheels
  share one embedded PNG; names use the first namespaced occurrence.
- Animations contain only the parent's clips.

### Motion channels

```yaml
motion:
  - {name: roll, mode: spin, axis: [1, 0, 0], default_rate: 180.0, phase: 0.0}
  - {name: sway, mode: oscillate, axis: [0, 1, 0], default_rate: 0.5,
     amplitude: 12.0, phase: 90.0}
```

- `spin`: unbounded constant rotation, `default_rate` deg/s.
- `yaw`: bounded rotation in `[-180, 180]`, `default_rate` deg/s, default angle 0.
- `oscillate`: `amplitude` deg, `default_rate` Hz, `phase` deg.
- Evaluation is `angle(t)` on **global time**; no keys, no loop boundary, no snap.
- The manifest publishes one channel per motion entry with `timebase: "global"`,
  `node`, `axis`, `mode`, `unbounded`, `range`, `default`, `defaultRate`, `kind`,
  and optional `amplitude`/`phase`.
- The GLB has no motion track. A consumer that ignores channels shows a static
  child (acceptable, per the spec).

### Catalog and packages

- `beastforge catalog build` rebuilds each catalogued object, computes
  `fingerprint = sha256(model.glb)`, and writes canonical `library/catalog.json`.
- `beastforge catalog verify` rebuilds and compares the whole document; drift is
  exit 3 with `catalog-fingerprint-mismatch`.
- Supersession is derived: for each name, every version except the highest is
  `status: superseded` with `supersededBy` set to the next higher version.
- `beastforge objects package <name>@<version>` writes the package tree and a
  deterministic `.zip` (`ZIP_STORED`, sorted entries, fixed 1980-01-01 timestamp,
  mode 0644).
- `beastforge objects withdraw <name>@<version>` refuses while any catalogued
  object references that version (`object-referenced`).

## Implementation Phases

1. **Interface and sub-objects (US4, FR-002/010/011/020/022).** Add
   `model/object.py`, the optional `object` block, `validation/objects.py`, the
   `subobject-*` findings, and the `object-interface-undeclared` warning. Prove
   the existing library still validates.
2. **Versioned store and registry (US2/US5, FR-001/019).** Add
   `objects/registry.py` for `library/objects/<name>/<version>.yaml` plus legacy
   files, duplicate detection, and exact-pin lookup. Add `objects adopt` to write
   a reviewable draft block.
3. **Spatial instances (US1, FR-003–009).** Add `instances[]` to the recipe model,
   `objects/resolve.py`, recursive `prepare`, world-bounds computation, and the
   multi-object GLB writer. Publish `instances[]` and `subobjects[]` in manifest
   1.3 and extend the 001 manifest schema additively. Add the cart example.
4. **Motion channels (US3, FR-012–015).** Add `motion[]`, `anim/motion.py`, the
   manifest `motionChannels[]`, showroom `motion` frame, and the viewer motion
   clock. Add the propeller and turret examples.
5. **Catalog and fingerprints (US2/US5, FR-017/018/019).** Add
   `objects/catalog.py`, `beastforge catalog build|verify`, the committed
   `library/catalog.json`, supersession, withdrawal refusal, and the CI workflow.
6. **Packages (US2, FR-016/021).** Add `objects/package.py`, `LICENCE`,
   `provenance.json`, the deterministic archive, and `beastforge objects package`.
   Add `LICENSE` to the repo.
7. **Migration and proof.** Promote `wooden-crate`; add `object` blocks where
   needed; regenerate goldens; add unit/contract/integration/determinism/defect
   tests; run `validate`, `pytest`, `ruff`, `mypy`.
8. **Documentation.** Update README/SKILL, `docs/architecture.md`, `docs/api.md`,
   `docs/recipes.md`, `docs/development.md`, `docs/cheatsheet-cli.md`,
   `CHANGELOG.md`, `specs/README.md`, and the three ADRs' related links.

## Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| Multi-skin GLB emission changes the single-mesh writer and can break determinism | Add a `test_manifest_v13`/`test_composition_render` pair that parses the GLB, asserts one skin per object, and compares two builds byte-for-byte; keep the parent-only path byte-identical when `instances` is empty |
| Attaching a skinned child under a parent bone is misread as a node transform | glTF ignores the transform of a node containing a skinned mesh; parent the child's **root joint** under the attach node, never the skinned mesh node. Contract test inspects the node hierarchy |
| Material/texture duplication across four wheels bloats the GLB | Deduplicate textures by content hash and materials by `(texture sha, metallic, roughness)`; a test renders a four-wheel cart and asserts one wheel texture |
| Old versions become unresolvable when a file is overwritten | One immutable version per file under `library/objects/<name>/<version>.yaml`; exact pins; missing-version finding lists available versions |
| Catalog fingerprints drift with a toolchain or texforge change | Fingerprint is `sha256(model.glb)`; CI pins the toolchain and texforge revision; `catalog verify` reports the exact object and expected/actual |
| `subobjects[]` is tedious to author and drifts on every edit | `objects adopt` writes a draft from the current build for review; the gate fails loudly with missing/extra/duplicate/reordered detail; the list is the deliberate version boundary |
| Legacy recipes without `object` silently enter the catalog | Catalog only includes objects with a declared interface; `object-interface-undeclared` warns; `--strict` (CI) promotes it to an error once migration completes |
| Instance cycles or runaway nesting hang the build | Depth-first path-stack detection with a hard depth cap (`budgets.max_instance_depth`, default 4); defect tests cover self, two-node and deep chains |
| Motion channels and baked `auto: rotate` are confused | ADR 261206-15 scopes channels to `instances[]` only; joint-level `auto` keeps baked semantics; a contract test asserts no `animations` entry exists for instance nodes |
| The worktree already contains unrelated uncommitted extrusion work and the three 006 ADRs | Treat them as user work: do not revert; build on the ADRs; re-read modified files before editing; keep extrusion changes untouched |
| `zipfile` output varies across Python/zlib versions | Use `ZIP_STORED` (no deflate), fixed timestamps and modes, sorted entries; a unit test asserts identical bytes across two builds |

## Complexity Tracking

No constitution or convention violations require justification. The feature adds
an object/instance subsystem, a catalog projection and a package writer to the
existing package. It introduces no new toolchain, no new runtime dependency, and
no second source of truth for object facts: the recipe remains the source, the
manifest remains the consumer contract, and the catalog remains a generated
projection.

## ADRs

The three ADRs for this feature are already written and accepted in
`_ai/technical_decisions/`:

- `ADR__261206-13__object-package-contract.md`
- `ADR__261206-14__structural-parts-and-spatial-instances.md`
- `ADR__261206-15__instance-motion-as-control-channels.md`

No new ADR is required by this plan. If implementation adds a fourth decision
(e.g. deterministic archive format), record it as a follow-up ADR rather than
silently diverging.
