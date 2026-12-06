---

description: "Task list for the Composable Object Library feature"
---

# Tasks: Composable Object Library

**Input**: Design documents from `/specs/006-composable-object-library/`

**Prerequisites**: plan.md (required), spec.md (required), research.md, data-model.md,
contracts/, quickstart.md

**Tests**: REQUIRED for this feature. plan.md "Testing" enumerates unit, contract,
integration, determinism, defect-corpus, golden and viewer layers; FR-022 and SC-006
are only provable by those tests; quickstart.md is written as an executable
acceptance suite. Test tasks therefore precede the implementation task they
cover.

**Organization**: Tasks are grouped by user story so each story can be implemented
and verified independently. `[P]` marks tasks that touch different files and have
no incomplete-task dependency.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4, US5)
- Include exact file paths in descriptions

## Path Conventions

- Single Python package: `src/beastforge/`, tests under `tests/`, data under
  `library/`, docs under `docs/`.
- Versioned objects: `library/objects/<name>/<version>.yaml`.
- Viewer is buildless ES modules under `src/beastforge/viewer/static/`; no Node or
  bundler is introduced.
- Manifest schema: `specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Confirm the baseline is green and create the new subpackage shell.

- [ ] T001 Verify the baseline is green before changing code: run `uv sync --all-groups`, `uv run beastforge validate`, `uv run pytest`, `uv run ruff check .` and `uv run mypy src`, using `pyproject.toml` as the dependency, marker and version source of truth.
- [ ] T002 Create the `objects` subpackage shell at `src/beastforge/objects/__init__.py` with a module docstring and no logic yet (it will hold `registry.py`, `resolve.py`, `catalog.py`, `package.py`).
- [ ] T003 [P] Add the repository licence file `LICENSE` with the MIT text; `pyproject.toml` already declares `license = { text = "MIT" }`. Every package copies this file as `LICENCE`, and its absence is `package-licence-missing`.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The object-interface models, finding vocabulary, registry, library
path support and gate hooks that every user story depends on.

**⚠️ CRITICAL**: No user story may start until this phase is complete. US1 cannot
build a composed object without the interface models, the versioned registry and
the sub-object contract check.

- [ ] T004 [P] Create `src/beastforge/model/object.py` with the strict Pydantic models from data-model.md §2–§8: `ObjectRef` (`name`, `version`, `raw`), `ObjectInterface` (`origin` required, `up="Y"`, `forward="-Z"`, `unit="m"`, `bounds="auto"` or `{min, max}`, `subobjects: list[str]` required and possibly empty), `SubObject` (`id`, `primitive`), `InstanceTransform` (`translation=[0,0,0]` m, `rotation=[0,0,0]` deg X→Y→Z, `scale=[1,1,1]`, non-zero), `Attachment` (`mode: world|socket|bone`, optional `socket`, optional `bone`), `Motion` (`name`, `mode: spin|yaw|oscillate`, `axis`, `default_rate`, optional `amplitude`, `phase=0`), `Instance` (`name`, `object`, `attach`, `transform`, `overrides`, `motion`), and the resolved `MotionChannel` / `ResolvedInstance` shapes. All models use `extra="forbid"`.
- [ ] T005 [P] Extend `src/beastforge/model/findings.py` with the `objects`, `instances`, `catalog` and `package` groups and every code listed in `contracts/findings.md` §1–§4 (`object-interface-undeclared` … `package-incomplete`), keeping `FINDING_CODES` ordering and adding the codes to `ALL_FINDING_CODES`.
- [ ] T006 In `src/beastforge/model/recipe.py`, add `object: ObjectInterface | None = None`, `instances: list[Instance] = Field(default_factory=list)` and `Budgets.max_instance_depth: int = 4`; update the module docstring to state that `instances` counts as geometry.
- [ ] T007 In `src/beastforge/library.py`, extend `library_paths()` with an explicit `objects/*/*.yaml` branch (still excluding `parts/*/*.yaml`), and extend `resolve_recipe_path()` so a bare name resolves to the highest versioned object when one exists and `name@MAJOR.MINOR.PATCH` resolves to the exact versioned file; keep explicit-path precedence and `NotFoundError`/`ambiguous-name` behavior.
- [ ] T008 [P] Create `src/beastforge/objects/registry.py` as a filesystem adapter modelled on `src/beastforge/parts/registry.py`: `ObjectWarning`, `ObjectDocument` (name, version, path, sha256, recipe, document, versioned, declared) and `ObjectRegistry` scanning `library/objects/<name>/<version>.yaml` plus legacy `library/<category>/<name>.yaml`, sorted, deduplicating `(name, version)` with the versioned source winning, emitting `object-file-invalid` / `object-duplicate-name` / `object-name-shadowed` warnings (never crashing), and exposing `get(name, version)`, `versions(name)`, `names()`, `all_objects()`, `documents_for(instances)` and `declares_interface(name, version)`.
- [ ] T009 [P] Create `src/beastforge/validation/objects.py` with pure checks from contracts/object-grammar.md §2 and data-model.md §3–§4: origin finite and inside bounds (1e-4 m tolerance) → `object-origin-invalid` / `object-origin-outside-bounds`; `up`/`forward` → `object-orientation-unsupported`; `unit` → `object-unit-unsupported`; explicit bounds finite, `min <= max`, matching the computed AABB within 1e-4 m → `object-bounds-invalid` / `object-bounds-mismatch`; ordered `subobjects[]` versus built primitive names → one `subobject-mismatch` with `kind: missing|extra|duplicate|reordered` and the `{missing, extra, duplicates, reordered}` detail; and a `project_interface()` helper that produces the single published shape used by the manifest, `objects show` and `objects adopt`.
- [ ] T010 In `src/beastforge/validation/gate.py`, wire `check_object_interface()` and `check_subobjects()` into `run_gate()` (after metadata, before mesh checks), emit `object-interface-undeclared` as a warning when `recipe.object is None`, and extend `check_geometry_present()` so a recipe with only `instances[]` is valid geometry.
- [ ] T011 In `src/beastforge/rng.py`, extend `build_digest(document, preset_documents, object_documents=None)` so recursively pinned object documents are hashed in canonical order; keep the existing two-argument call byte-identical so no existing digest changes.
- [ ] T012 [P] Create `tests/fixtures/objects.py` with helpers that write temporary versioned object/legacy libraries and return minimal valid `wheel`, `crate` and `parent` documents (including sockets, boxes and a declared `object` block) for unit, contract and defect tests.
- [ ] T013 [P] Write `tests/unit/test_object_models.py`: defaults (`up=Y`, `forward=-Z`, `unit=m`, `bounds=auto`, identity transform, `phase=0`, empty `motion`), `extra="forbid"` at every level, strict `name@MAJOR.MINOR.PATCH` parsing (no ranges, no `latest`), and acceptance/rejection of the declared bounds forms.
- [ ] T014 [P] Write `tests/unit/test_subobjects.py`: the pass case, plus `subobject-mismatch` for missing, extra, duplicate and reordered entries, asserting the finding carries `kind` and the exact `{missing, extra, duplicates, reordered}` detail.
- [ ] T015 [P] Write `tests/contract/test_object_grammar.py`: `object:` and `instances:` are optional, unknown keys are rejected, a legacy recipe without `object:` validates with exactly `object-interface-undeclared` (warning, exit 0), and the full existing library still validates with no new error.

**Checkpoint**: Models, finding codes, registry, interface checks and digests are ready — every user story can now start as its phase is reached.

---

## Phase 3: User Story 1 - Compose an object from library objects (Priority: P1) 🎯 MVP

**Goal**: A creator composes a cart from a hull, four wheels and a crate by exact
reference; it validates, renders, and the children stay separately named and
individually addressable in the GLB and manifest.

**Independent Test**: quickstart.md §1.1–1.5 — `beastforge validate cart`, `beastforge render cart`, then inspect `cart.manifest.json` for `schemaVersion: "1.3"` and five instances, and parse `dist/cart.glb` for one skin per object, `wheel-front-left/...` node subtrees and no animation target on an instance node.

### Tests for User Story 1 ⚠️

> Write these first and confirm they fail before implementing.

- [ ] T016 [P] [US1] Write `tests/unit/test_instance_resolve.py`: exact-pin resolution, all three attach modes, transform composition, declared-only overrides with a nearest-name suggestion, duplicate instance names, interface mismatch, duplicate motion names, `instance-reference-invalid`, `instance-object-missing`, `instance-object-undeclared`, `instance-version-missing`, direct/indirect cycle and depth greater than `budgets.max_instance_depth` (default 4).
- [ ] T017 [P] [US1] Write `tests/contract/test_no_child_clips.py`: a child with declared clips and events contributes no `clips[]` or `events[]` entry to the parent manifest, and no child clip name leaks into the parent, for direct and nested instances.
- [ ] T018 [P] [US1] Write `tests/contract/test_manifest_v13.py`: `object` (origin/up/forward/unit/bounds/subobjects with primitive indices), `instances[]` (path, object, version, fingerprint, attach, transform, bounds, subobjects, sockets, nested `instances`) and top-level `bounds` including instance geometry; `read_manifest_compatible` still accepts 1.0, 1.1 and 1.2 payloads; `manifest_json` omission rules keep legacy manifests byte-identical.
- [ ] T019 [P] [US1] Write `tests/integration/test_composition_render.py`: build the three-object cart, validate and render it, assert the manifest lists four wheels and one crate, parse the GLB for one skin per object, namespaced `<path>/<bone>` nodes and no merged child mesh, and assert a missing version exits 3 with `instance-version-missing` while writing nothing.
- [ ] T020 [P] [US1] Write `tests/determinism/test_composition_determinism.py`: two renders of the composed object are byte-identical for GLB and manifest, and ten renders produce exactly one distinct GLB SHA-256 (SC-006).
- [ ] T021 [P] [US1] Write `tests/defect_corpus/test_instance_defects.py`: one case per code in quickstart.md §7 that belongs to composition (cycle, too deep, duplicate name, bad reference, unknown object, unknown version, undeclared target, bad attach, missing socket, unknown/type/range override), asserting the stable code, exit 3 and the absence of any output directory.

### Implementation for User Story 1

- [ ] T022 [US1] Implement `src/beastforge/objects/resolve.py` as a pure resolver: parse and look up `name@MAJOR.MINOR.PATCH`, resolve child params from declared `params[]` only, build each child through the existing `prepare()` with the child's own digest/seed, resolve `world`/`socket`/`bone` attachment to a rest world matrix, detect cycles on the path stack, enforce the depth cap, namespaces child sub-objects, sockets and volumes as `<path>/<id>`, and return a `ResolvedInstance` tree plus findings in documented order.
- [ ] T023 [US1] Extend `src/beastforge/pipeline.py`: add `resolved_instances` to `prepare()` and `BuiltCreature`, keep the child seed independent of the parent, and include the recursively pinned child documents in the parent's build digest; the single-object path must stay byte-identical when `instances` is empty.
- [ ] T024 [US1] Extend `src/beastforge/export/gltf.py` to emit multiple objects in place: parent bones keep bare names, each instance becomes a node subtree rooted at the child's root joint, its mesh/skin names are namespaced `<path>/...`, `world` parents under the parent root joint, `bone` under the named bone, `socket` under a socket node, and textures/materials are deduplicated by content hash and `(texture sha, metallic, roughness)`. Keep the empty-`instances` output byte-identical.
- [ ] T025 [US1] Extend `src/beastforge/model/manifest.py` with the 1.3 models (`ManifestObject`, `ManifestSubObject`, `ManifestInstance` with nested `instances`, `ManifestInstanceMotion`, `ManifestMotionChannel`) as defaulted optional fields on `Manifest`, and keep `read_manifest_compatible` major-strict/minor-tolerant.
- [ ] T026 [US1] Extend `src/beastforge/export/manifest.py`: bump `schemaVersion` to `"1.3"`, emit `object`, `instances[]` and `motionChannels[]` in the contract's field order, make the top-level `bounds` the world AABB including instance geometry, and apply the contract omission rules (omit `instances`/`motionChannels` when empty, omit `range` when null, omit unused `socket`/`bone`).
- [ ] T027 [P] [US1] Extend `specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json` additively with the `object` and `instances` properties from contracts/manifest-additions.md §2–§3, keeping every new field optional so 1.0–1.2 payloads still validate.
- [ ] T028 [US1] Extend `src/beastforge/render.py`: build the `ObjectRegistry`, resolve instances before `prepare()`, pass the resolved tree into the gate and the manifest/GLB writers, compute world bounds from instance geometry, and keep the existing "no partial artifact" staging and `output-exists` behavior unchanged.
- [ ] T029 [US1] Extend `src/beastforge/validation/gate.py` with instance checks: `instance-duplicate-name`, `instance-cycle`, `instance-depth-exceeded`, `instance-attach-invalid`/`instance-attach-missing`, `instance-interface-mismatch`, and override findings; do not re-count instance geometry against the parent's `budgets` (the child manifest owns its budget).
- [ ] T030 [US1] Update `tests/contract/test_manifest_v11.py` to the new 1.3 producer version while keeping its 1.0/1.1/1.2 compatibility assertions, so the existing suite stays honest.
- [ ] T031 [P] [US1] Author `library/objects/wheel/1.0.0.yaml`: a spoked wheel with a declared `object` block whose `origin` is the axle centre, `bounds: auto`, an ordered `subobjects[]` matching its primitives, declared `params[]` (`tyre-radius`, `spokes`), and sockets suitable for cart attachment.
- [ ] T032 [P] [US1] Author `library/objects/wooden-crate/1.1.0.yaml` by promoting `library/props/wooden-crate.yaml`: keep the boards as separate box primitives, add the declared `object` block with an ordered `subobjects[]` (one entry per board) and `origin` at the base centre, then remove the legacy `library/props/wooden-crate.yaml`.
- [ ] T033 [US1] Author `library/objects/cart/1.0.0.yaml`: hull boxes plus four `wheel@1.0.0` instances attached by socket and one `wooden-crate@1.1.0` instance attached by bone, with the `object` block, sources, and the reference geometry described in contracts/object-grammar.md §10.
- [ ] T034 [US1] Update `src/beastforge/library.py`'s `scan_with_warnings()` (and `src/beastforge/cli/library.py`) to deduplicate by `(name, version)` with the versioned source winning, so `beastforge list` never shows a promoted name twice while a legacy file still exists.
- [ ] T035 [US1] Update `src/beastforge/viewer/static/lib/stage.js` and `src/beastforge/viewer/static/app.js` to display composed GLBs: render each instance node subtree independently, compute the framed bounds over all subtrees, and keep the existing single-object path unchanged.

**Checkpoint**: User Story 1 is fully functional and independently testable; the cart validates, renders and inspects with separately named children.

---

## Phase 4: User Story 2 - Consume a catalogued object without the source repository (Priority: P1)

**Goal**: A consumer finds a crate by name and version in the committed catalog,
gets a self-contained package, verifies its fingerprint, and detaches a declared
board by primitive index.

**Independent Test**: quickstart.md §2.1-§2.5 and §6.2 — `beastforge catalog build`, `beastforge objects package wooden-crate@1.1.0 -o /tmp/bf-packages`, unzip in `/tmp`, verify `sha256(model.glb)` against `provenance.fingerprint`, read `manifest.object.subobjects[0]`, and confirm two package builds produce identical archive bytes.

### Tests for User Story 2 ⚠️

- [ ] T036 [P] [US2] Write `tests/contract/test_catalog_schema.py`: the generated `library/catalog.json` conforms to `contracts/catalog.schema.json`, `objects[]` is sorted by `(name, numeric semver)`, `warnings[]` is sorted, canonical JSON has no `-0.0`, and supersession is derived from the highest version per name.
- [ ] T037 [P] [US2] Write `tests/contract/test_package_layout.py`: a package contains exactly `recipe.yaml`, `model.glb`, `manifest.json`, `thumbnail.png`, `LICENCE` and `provenance.json`; each recorded hash matches its file; provenance has no clock, hostname, user or absolute path; `LICENCE` is the repository `LICENSE` verbatim.
- [ ] T038 [P] [US2] Write `tests/unit/test_package_archive.py`: two builds of the same package produce identical `.zip` bytes; entries are sorted, use `ZIP_STORED`, carry the `(1980, 1, 1, 0, 0, 0)` timestamp and mode `0644`, and have no extra fields or comment.
- [ ] T039 [P] [US2] Write `tests/integration/test_catalog_cli.py`: `catalog build` writes the catalog and packages, `catalog build --check` writes nothing and exits 0 when unchanged, and exits 3 on an edited geometry with `catalog-fingerprint-mismatch`; JSON shapes and exit codes follow `contracts/cli.md` §6.
- [ ] T040 [P] [US2] Write `tests/integration/test_objects_cli.py` for the discovery and packaging subset: `objects list` filters, `objects show NAME` and `objects show NAME@VERSION` (exit 4 when absent), and `objects package` success, `--dry-run`, existing-output refusal and unknown-object exit 4.

### Implementation for User Story 2

- [ ] T041 [US2] Implement `src/beastforge/objects/package.py`: build the six files from a fresh render, render the thumbnail, write `provenance.json` (`schemaVersion`, `object`, `fingerprint`, `manifestSha256`, `recipeSha256`, `buildDigest`, `toolVersion`, `texforgeVersion`, `licence`, sorted `instances[]`), verify every hash, stage under a sibling directory and `os.replace` into place, and write `<name>-<version>.zip` with configurable output root and `--force` semantics.
- [ ] T042 [P] [US2] Add a deterministic thumbnail entry point to `src/beastforge/showroom/raster.py` (fixed 512×512 RGBA three-quarter view, fixed rest pose, light and background, no PNG metadata chunks) and call it from `src/beastforge/objects/package.py`; two builds must produce identical PNG bytes.
- [ ] T043 [US2] Implement `src/beastforge/objects/catalog.py`: project each successfully built catalogued object into `CatalogEntry` (fingerprint = `sha256(model.glb)`, manifest/recipe hashes, category, sorted lowercase tags, bounds, origin, orientation, unit, sockets, own sub-objects, direct instances, flattened motion, release-relative thumbnail/package paths, package hash, licence), derive `status`/`supersededBy` from the version set, sort and emit canonical JSON with sorted warnings, and cache packages by fingerprint.
- [ ] T044 [US2] Implement `src/beastforge/cli/catalog.py`: `catalog build [--check] [--json]` and `catalog verify [NAME[@VERSION] ...] [--json]`, emitting one `catalog-fingerprint-mismatch` per differing object (never stopping at the first), writing tables/JSON to stdout and progress to stderr, with the exit codes in `contracts/cli.md` §8.
- [ ] T045 [US2] Implement `src/beastforge/cli/objects.py` with `objects list`, `objects show` and `objects package`, following the existing `src/beastforge/cli/parts.py` noun-first grammar and reusing `merge_state`/`settings_for`/`emit_json`; human output and `--json` shapes follow `contracts/cli.md` §1–§3.
- [ ] T046 [US2] Register both noun groups in `src/beastforge/cli/app.py` (`app.add_typer(objects_app, name="objects")`, `app.add_typer(catalog_app, name="catalog")`) and confirm the root `--help` lists them.
- [ ] T047 [US2] Extend `src/beastforge/viewer/catalog.py` to catalog schema 1.2 additively: one entry per name with `currentVersion` and a sorted `versions` list, so multiple object versions are discoverable without duplicate-name warnings; update `tests/contract/test_viewer_catalog.py` and `tests/unit/test_viewer_catalog.py` expectations while keeping 1.0–1.1 payloads readable.
- [ ] T048 [US2] Run `beastforge catalog build` to generate and commit `library/catalog.json`, and write `tests/golden/catalog.sha256` with the canonical catalog hash for the drift snapshot.
- [ ] T049 [US2] Add `.github/workflows/library.yml` (mirroring the style of `.github/workflows/pages.yml`) to run `uv sync`, `uv run beastforge validate`, `uv run beastforge catalog verify` and `uv run pytest` on push and pull request (FR-018).
- [ ] T050 [P] [US2] Write `tests/consumers/test_object_package.py` (marker `consumer`) that expands a built package and verifies all six files and hashes using only `hashlib`, `json` and `trimesh` — no beastforge imports — proving SC-003/SC-008.

**Checkpoint**: User Story 2 is independently consumable from the catalog and package alone.

---

## Phase 5: User Story 3 - Drive motion from the runtime (Priority: P2)

**Goal**: Declared wheel/propeller/turret motion is a named control channel on
global time, previewed at its default rate and overridable at run time without
re-baking.

**Independent Test**: quickstart.md §3.1–§3.5 — the cart's wheels turn at `default_rate` in the exported viewer, changing the channel rate leaves the GLB and manifest hashes unchanged, `showroom` shows no loop snap, authored phases differ, and no GLB animation targets a motion node.

### Tests for User Story 3 ⚠️

- [ ] T051 [P] [US3] Create `tests/fixtures/motion_vectors.json` with shared evaluation vectors: `spin` (including phase and large `t`), bounded `yaw`, and `oscillate` (amplitude, Hz rate, phase 0/90/180), covering continuity at loop boundaries and exact values at `t = 0`.
- [ ] T052 [P] [US3] Write `tests/unit/test_motion.py`: `spin` = `phase + default_rate·t`, `yaw` published as `[-180, 180]`, `oscillate` = `amplitude·sin(2π(default_rate·t + phase/360))`, global time starting at 0, continuity across the clip loop, and `instance-motion-axis-invalid` / `-rate-invalid` / `-amplitude-invalid` / `-phase-invalid` for the contract's edge values (axis length 1 ± 1e-6, `oscillate` Hz > 0, `amplitude` only for oscillate).
- [ ] T053 [P] [US3] Write `tests/contract/test_motion_channels.py`: `motionChannels[]` has `timebase: "global"`, `mode: "rotation"`, `unbounded`/`range` per mode, `default: 0.0`, `units: "deg"`, address `<path>/<name>`, the `node` equals the instance root joint, addresses are unique, and no GLB `animations[].channels[].target.node` names a channel node.
- [ ] T054 [P] [US3] Write `tests/viewer/test_motion_vectors.py` that evaluates `src/beastforge/viewer/static/lib/motion.js` against `tests/fixtures/motion_vectors.json`, skipping when no JS runtime is available (same opt-in gating as `tests/viewer/test_browser_smoke.py`), so Python and ES evaluation cannot drift.

### Implementation for User Story 3

- [ ] T055 [US3] Implement `src/beastforge/anim/motion.py` as a pure evaluator: `angle(channel, t)` for `spin`/`yaw`/`oscillate` on global seconds, plus a resolver that turns `instances[].motion[]` into `MotionChannel` entries with the published range/default/timebase; no filesystem or clock access.
- [ ] T056 [US3] Extend `src/beastforge/model/manifest.py` and `src/beastforge/export/manifest.py` to emit the flat `motionChannels[]` list in path order, one entry per declared motion, with the exact fields in contracts/manifest-additions.md §4 and no track in the GLB.
- [ ] T057 [P] [US3] Extend `specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json` with the optional `motionChannels` property (and the range object shape), additively to the US1 additions.
- [ ] T058 [US3] Implement `src/beastforge/viewer/static/lib/motion.js` as a buildless ES module with the same `angle(channel, t)` contract and the same vectors as `src/beastforge/anim/motion.py`.
- [ ] T059 [US3] Wire the motion clock in `src/beastforge/viewer/static/app.js`: start one global clock at stage load, read `motionChannels[]` from the manifest, apply each channel to its node on every frame, allow a per-channel rate override without reloading, and share the clock with the clip player so a looping clip shows no snap.
- [ ] T060 [US3] Extend `src/beastforge/showroom/runner.py` and `src/beastforge/showroom/raster.py` with an optional `motion` frame for channel-bearing objects and with instance transform placement in preview frames; keep the existing rest/extreme-bend frames and deterministic encoding unchanged.
- [ ] T061 [P] [US3] Author `library/objects/propeller/1.0.0.yaml`: a bladed propeller with `origin` at the hub and a declared `spin` motion entry on its local axis as the reference single-channel object.
- [ ] T062 [P] [US3] Author `library/objects/gun-turret/1.1.0.yaml`: a base with a dome instance declared as `yaw` and a barrel instance declared as `oscillate`, exercising both bounded modes.
- [ ] T063 [P] [US3] Author `library/objects/mech-drone/1.0.0.yaml`: a hull with multiple propeller instances at different phases, proving several placements of one object and exact authored phase offsets.
- [ ] T064 [US3] Extend `tests/integration/test_composition_render.py` with the motion examples: turret and drone validate and render, their manifests carry the expected channels, and two placements of one wheel differ only by `phase`.

**Checkpoint**: Declared motion animates in preview, is overridable at run time, and is provably absent from the GLB tracks.

---

## Phase 6: User Story 4 - Trust the library uniformly (Priority: P2)

**Goal**: Every catalogued object answers the same interface questions, and
migration remains incremental for legacy assets.

**Independent Test**: quickstart.md §4.1–§4.4 — `catalog build --check` exits 0, every catalogued entry declares origin/up/forward/unit/bounds/sockets/sub-objects, `objects adopt --dry-run` prints a reviewable block, a bad sub-object list fails with the right `kind`, and `validate library/props/riot-rod.yaml` (or any unadopted asset) warns rather than fails.

### Tests for User Story 4 ⚠️

- [ ] T065 [P] [US4] Write `tests/contract/test_interface_completeness.py`: every catalog entry declares origin, up, forward, unit, bounds, sockets and sub-objects; `origin` lies inside `bounds`; `up == "Y"`, `forward == "-Z"`, `unit == "m"`; no catalogued entry has `declared == false` (SC-002).
- [ ] T066 [P] [US4] Write `tests/integration/test_objects_adopt.py`: `objects adopt NAME --dry-run` prints the block and writes nothing; `objects adopt NAME` inserts the block after `meta` and before `skeleton` with the review comment; an already-declared recipe is refused with `object-interface-declared` exit 3; `--force` rewrites; adopt never bumps the version or edits geometry; an unknown name exits 4.
- [ ] T067 [P] [US4] Write `tests/defect_corpus/test_interface_defects.py`: `object-orientation-unsupported` (`up: Z`), `object-unit-unsupported` (`cm`), `object-origin-outside-bounds`, `object-bounds-mismatch`, `object-bounds-invalid`, and `--strict` promoting `object-interface-undeclared` to an error; each exits 3 and writes nothing except the documented warning case.

### Implementation for User Story 4

- [ ] T068 [US4] Implement `objects adopt` in `src/beastforge/cli/objects.py`: build the object, project its interface with `validation/objects.py::project_interface`, serialize the draft block in canonical YAML position with the `# drafted by beastforge objects adopt; review before committing` marker, support `--version`, `--dry-run`, `--force`, and refuse an already-declared recipe without ever touching geometry or the version.
- [ ] T069 [US4] Add `--strict` to `src/beastforge/cli/validate.py` and thread it through `src/beastforge/validation/runner.py` and `src/beastforge/validation/gate.py` so `object-interface-undeclared` becomes an error while the default run still exits 0 with warnings.
- [ ] T070 [US4] Extend `objects list` in `src/beastforge/cli/objects.py` with `--category` and repeatable `--tag` filters (AND) and surface per-file scan warnings on stderr, keeping `--json` undecorated.
- [ ] T071 [US4] Run `beastforge objects adopt riot-rod` and commit the reviewed `object:` block in `library/props/riot-rod.yaml`, then regenerate `library/catalog.json` so the migration path is demonstrated on a real legacy asset.

**Checkpoint**: The catalog is uniformly trustworthy and legacy assets warn until adopted.

---

## Phase 7: User Story 5 - Retire an object version safely (Priority: P3)

**Goal**: A corrected version supersedes the old one without breaking pins, and a
referenced version cannot be withdrawn.

**Independent Test**: quickstart.md §5.1–§5.3 — adding a temporary higher version makes the old one `superseded` with `supersededBy`, both remain resolvable and packageable, `objects withdraw wheel@1.0.0` is refused with `object-referenced` naming `cart@1.0.0`, and an unreferenced `--dry-run` succeeds without deleting.

### Tests for User Story 5 ⚠️

- [ ] T072 [P] [US5] Write `tests/integration/test_version_lifecycle.py`: publish a temporary `wooden-crate@1.2.0` in a scratch library, rebuild the catalog, assert `1.1.0` is `superseded` with `supersededBy: "1.2.0"`, `1.2.0` is `active`, and `objects show`/`objects package` for `1.1.0` still succeed.
- [ ] T073 [P] [US5] Write `tests/integration/test_objects_withdraw.py`: withdrawal of a referenced version is refused with `object-referenced` listing every referrer, withdrawal of the highest active version is refused while catalogued, `--dry-run` reports the plan without deleting, and an unreferenced withdrawal deletes the file and rebuilds the catalog.
- [ ] T074 [P] [US5] Write `tests/defect_corpus/test_catalog_defects.py`: `catalog-fingerprint-mismatch` on edited geometry with an unchanged version, `catalog-entry-missing`, `catalog-entry-extra`, `catalog-schema-unsupported` for a 2.x document, and that no partial catalog or package is written on failure.

### Implementation for User Story 5

- [ ] T075 [US5] Extend `src/beastforge/objects/catalog.py` with a recursive referrer index over `instances[].object` pins and a `withdrawable(name, version)` predicate that refuses a target pinned by any catalogued object or still the highest active version for its name.
- [ ] T076 [US5] Implement `objects withdraw NAME@VERSION [--dry-run] [--json]` in `src/beastforge/cli/objects.py`: read the catalog, refuse with `object-referenced` and the referrer list, delete the source file and rebuild the catalog only when allowed, with no `--force` path and `--dry-run` writing nothing.
- [ ] T077 [US5] Extend `objects list --status active|superseded|all` and `objects show` in `src/beastforge/cli/objects.py` to read `status`/`supersededBy`/`versions` from `library/catalog.json` when it exists, falling back to a derived view when it does not.
- [ ] T078 [US5] Regenerate `library/catalog.json` and `tests/golden/catalog.sha256` after the supersession/withdrawal wiring, and confirm `catalog verify` exits 0.

**Checkpoint**: Old versions remain resolvable, supersession is derived and referenced versions cannot disappear.

---

## Phase 8: Polish & Cross-Cutting Concerns

**Purpose**: Documentation, release hygiene and the final proof across all stories.

- [ ] T079 [P] Update `README.md` and `SKILL.md` with composable objects, the two composition axes, versioned objects, motion channels, catalog and packages.
- [ ] T080 [P] Update `docs/architecture.md` with the object interface, instance resolution, GLB subtree emission, motion channels, catalog and package components.
- [ ] T081 [P] Update `docs/api.md` with manifest 1.3, the object catalog, package provenance and the new `objects`/`catalog` commands and exit codes.
- [ ] T082 [P] Update `docs/recipes.md` with the `object:` block, `instances[]`, attach modes, transforms, overrides and `motion[]`, including one worked cart example.
- [ ] T083 [P] Update `docs/development.md` with the publish/verify workflow, archive determinism rules, `objects adopt` migration and how to add an object version.
- [ ] T084 [P] Update `docs/cheatsheet-cli.md` with `## objects` and `## catalog` sections in the same style as `## parts` and `## validate`.
- [ ] T085 [P] Update `CHANGELOG.md` (Unreleased Added/Changed), `specs/README.md` (006 index row) and the three ADRs' related links.
- [ ] T086 [P] Add read-only `objects` and `catalog` tools to `src/beastforge/mcp/server.py`, following the existing JSON-RPC tool shape and returning catalog/interface data without building or writing.
- [ ] T087 Bump the single version source in `src/beastforge/__init__.py` to `0.6.0` and align `tested_with` in the new `library/objects/*/*.yaml` files.
- [ ] T088 Regenerate the committed goldens: `tests/golden/library.sha256` (only where the additive manifest/GLB change requires it) and `tests/golden/catalog.sha256`, then confirm `beastforge catalog verify` passes.
- [ ] T089 Run the full quality gate: `uv run beastforge validate`, `uv run pytest`, `uv run ruff check .`, `uv run mypy src`; confirm no new failures and SC-007 still holds.
- [ ] T090 Execute `specs/006-composable-object-library/quickstart.md` §0–§9 end to end and record any deviation as a follow-up ADR rather than silently diverging.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies.
- **Foundational (Phase 2)**: Depends on Setup; **blocks every user story**.
- **US1 (Phase 3)**: Depends on Phase 2.
- **US2 (Phase 4)**: Depends on Phase 2. Packaging a standalone object (crate) is independent of US1; catalog build and verification of **composed** objects additionally depend on US1's resolver and GLB writer (T022–T029).
- **US3 (Phase 5)**: Depends on US1 (instances and manifest 1.3) and on US2's catalog/viewer catalog for discovery.
- **US4 (Phase 6)**: Depends on Phase 2 (registry and interface projection) and on US2's `objects show`/catalog for completeness checks.
- **US5 (Phase 7)**: Depends on US1 (referrer graph) and US2 (catalog, supersession, packaging).
- **Polish (Phase 8)**: Depends on all desired stories.

### Within Each User Story

- Tests are written first and must fail before the implementation task lands.
- Models before services, services before CLI/export wiring, core before integration.
- An example recipe is authored after the model/gate task it exercises.
- Regenerate committed goldens only in Polish, never mid-story.

### Story Dependency Graph

```text
Setup -> Foundational -> US1 (compose)
                      -> US2 (catalog + package)  [standalone crate]
                      -> US4 (interface trust)    [after Foundational]
US1 + US2 -> US3 (motion)
US2 + US4 -> US5 (retirement)
US1..US5 -> Polish
```

---

## Parallel Opportunities

### Phase 2

```bash
Task: "Create src/beastforge/model/object.py"
Task: "Extend src/beastforge/model/findings.py"
Task: "Create src/beastforge/objects/registry.py"
Task: "Create src/beastforge/validation/objects.py"
Task: "Create tests/fixtures/objects.py"
Task: "Write tests/unit/test_object_models.py"
Task: "Write tests/unit/test_subobjects.py"
Task: "Write tests/contract/test_object_grammar.py"
```

### User Story 1

```bash
# Tests (all different files)
Task: "Write tests/unit/test_instance_resolve.py"
Task: "Write tests/contract/test_no_child_clips.py"
Task: "Write tests/contract/test_manifest_v13.py"
Task: "Write tests/integration/test_composition_render.py"
Task: "Write tests/determinism/test_composition_determinism.py"
Task: "Write tests/defect_corpus/test_instance_defects.py"

# Example object sources (different files)
Task: "Author library/objects/wheel/1.0.0.yaml"
Task: "Author library/objects/wooden-crate/1.1.0.yaml"
```

### User Story 2

```bash
Task: "Write tests/contract/test_catalog_schema.py"
Task: "Write tests/contract/test_package_layout.py"
Task: "Write tests/unit/test_package_archive.py"
Task: "Write tests/integration/test_catalog_cli.py"
Task: "Write tests/integration/test_objects_cli.py"
Task: "Add the deterministic thumbnail entry point to src/beastforge/showroom/raster.py"
Task: "Write tests/consumers/test_object_package.py"
```

### User Story 3

```bash
Task: "Create tests/fixtures/motion_vectors.json"
Task: "Write tests/unit/test_motion.py"
Task: "Write tests/contract/test_motion_channels.py"
Task: "Write tests/viewer/test_motion_vectors.py"
Task: "Author library/objects/propeller/1.0.0.yaml"
Task: "Author library/objects/gun-turret/1.1.0.yaml"
Task: "Author library/objects/mech-drone/1.0.0.yaml"
```

### User Story 4

```bash
Task: "Write tests/contract/test_interface_completeness.py"
Task: "Write tests/integration/test_objects_adopt.py"
Task: "Write tests/defect_corpus/test_interface_defects.py"
```

### User Story 5

```bash
Task: "Write tests/integration/test_version_lifecycle.py"
Task: "Write tests/integration/test_objects_withdraw.py"
Task: "Write tests/defect_corpus/test_catalog_defects.py"
```

### Polish

```bash
Task: "Update README.md and SKILL.md"
Task: "Update docs/architecture.md"
Task: "Update docs/api.md"
Task: "Update docs/recipes.md"
Task: "Update docs/development.md"
Task: "Update docs/cheatsheet-cli.md"
Task: "Update CHANGELOG.md, specs/README.md and ADR links"
Task: "Add read-only tools to src/beastforge/mcp/server.py"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1 (Setup).
2. Complete Phase 2 (Foundational) — the interface, registry and sub-object
   contract are prerequisites for composition itself.
3. Complete Phase 3 (US1).
4. **STOP and VALIDATE**: `beastforge validate cart`, `beastforge render cart`,
   inspect `cart.manifest.json` and `dist/cart.glb`, then run
   `uv run pytest tests/unit/test_instance_resolve.py tests/contract/test_manifest_v13.py tests/integration/test_composition_render.py tests/determinism/test_composition_determinism.py tests/defect_corpus/test_instance_defects.py -q`.
5. Deploy/demo a composed cart that validates, renders and inspects.

### Incremental Delivery

1. Setup + Foundational → object vocabulary and versioned registry ready.
2. US1 → composition and the cart (MVP); library still validates.
3. US2 → catalog, packages and CI fingerprint gate; a consumer can work without the repo.
4. US3 → motion channels in viewer and showroom; wheels stop looking dead.
5. US4 → uniform interface, `objects adopt`, `--strict`; catalog becomes trustworthy.
6. US5 → supersession and safe withdrawal.
7. Polish → docs, ADRs, version bump, goldens, full validation.

### Parallel Team Strategy

With multiple developers, complete Setup + Foundational together, then:

- Developer A: US1 resolver, pipeline and multi-object GLB.
- Developer B: US2 catalog, package writer and deterministic archive.
- Developer C: US3 motion evaluator, viewer clock and showroom frame (after US1).
- Developer D: US4 adopt/strict/migration, then US5 supersession/withdrawal (after US2).

---

## Notes

- `[P]` tasks touch different files and have no incomplete-task dependency.
- `[Story]` labels map every story-phase task to its user story for traceability.
- Tests are mandatory here because plan.md "Testing", FR-022 and SC-006 define them
  as the proof of the feature, and quickstart.md is the acceptance suite.
- Verbatim constraints that must not be relaxed during implementation:
  - `origin` inside `bounds` within `1e-4 m`; explicit bounds match the computed
    AABB within `1e-4 m`.
  - Motion axis length `1 ± 1e-6`; `oscillate` rate in Hz `> 0`; `amplitude` only
    for `oscillate`; `spin`/`yaw` rate in deg/s and non-zero.
  - Nesting depth cap `budgets.max_instance_depth = 4`.
  - Archive: `ZIP_STORED`, entries sorted, timestamp `(1980, 1, 1, 0, 0, 0)`, mode
    `0644`, no extra fields, no comment.
  - Fingerprint is exactly `sha256(model.glb)`.
- Commit after each task or logical group; never commit packages, thumbnails or any
  other generated binary — only `library/catalog.json` (metadata) is committed.
- The worktree may contain unrelated uncommitted extrusion work and the three 006
  ADRs; treat them as user work, do not revert them, and re-read any modified file
  before editing.
- Stop at every checkpoint to validate the story independently before moving on.
