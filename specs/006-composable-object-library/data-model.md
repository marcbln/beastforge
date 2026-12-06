# Data Model — Composable Object Library

**Feature**: `006-composable-object-library` | **Date**: 2026-12-06

This document defines the entities, invariants and state transitions for
composable objects. It is the reference for `model/object.py`,
`objects/registry.py`, `objects/resolve.py`, `objects/catalog.py`,
`objects/package.py`, the manifest additions and the gate.

Normative grammar and finding codes live in
[`contracts/object-grammar.md`](./contracts/object-grammar.md) and
[`contracts/findings.md`](./contracts/findings.md); this file describes the
shapes and the relationships between them.

---

## 1. Entity overview

```mermaid
erDiagram
    OBJECT_DOCUMENT ||--|| OBJECT_INTERFACE : declares
    OBJECT_DOCUMENT ||--o{ SUBOBJECT : "ordered list"
    OBJECT_DOCUMENT ||--o{ SOCKET : declares
    OBJECT_DOCUMENT ||--o{ PART_INSTANCE : "structural"
    OBJECT_DOCUMENT ||--o{ INSTANCE : "spatial"
    INSTANCE ||--|| OBJECT_REF : pins
    OBJECT_REF }o--|| OBJECT_DOCUMENT : resolves
    INSTANCE ||--o{ MOTION : declares
    INSTANCE ||--o{ OVERRIDE : "patches params"
    OBJECT_DOCUMENT ||--o{ OBJECT_PACKAGE : builds
    OBJECT_PACKAGE ||--|| PROVENANCE : carries
    CATALOG_DOCUMENT ||--o{ CATALOG_ENTRY : lists
    CATALOG_ENTRY }o--|| OBJECT_PACKAGE : fingerprints
```

Two composition axes coexist on one recipe:

- `parts[]` — **structural**: a preset bound to bones of this object's skeleton,
  merged into this object's mesh and skin.
- `instances[]` — **spatial**: a whole referenced object, emitted as its own node
  subtree, mesh and skin.

**Version namespaces are independent.** The object recipe (`meta.version`), the
manifest (`schemaVersion`), the object catalog (`schemaVersion`), the provenance
document and the viewer catalog each version on their own schedule. A manifest
1.3 document can describe an object version `1.0.0` and appear in a catalog 1.0.

---

## 2. `ObjectRef`

A pinned pointer from one object to another.

| Field | Type | Rules |
|-------|------|-------|
| `name` | identifier | `^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$`, ≤ 64 chars |
| `version` | `MAJOR.MINOR.PATCH` | strict semver, no ranges, no `latest` |
| `raw` | string | authored form `name@version` |

**Invariants**

- `raw` parses as exactly one `@`; a missing `@` is `instance-reference-invalid`.
- `name` and `version` must resolve to exactly one `ObjectDocument`.
- Two different source files may never provide the same `(name, version)`.

---

## 3. `ObjectInterface`

The declared promises of an object version.

| Field | Type | Default | Rules |
|-------|------|---------|-------|
| `origin` | `[x, y, z]` metres | required | finite; inside `bounds` (inclusive, 1e-4 tolerance) |
| `up` | `"Y"` | `"Y"` | only `Y` is supported |
| `forward` | `"-Z"` | `"-Z"` | only `-Z` is supported |
| `unit` | `"m"` | `"m"` | only `m` is supported |
| `bounds` | `"auto"` or `{min, max}` | `auto` | explicit bounds must match the computed AABB within `1e-4 m` |
| `subobjects` | ordered `string[]` | required (may be `[]`) | unique identifiers; must equal the built primitive names in order |

**Sockets** are the existing `recipe.sockets[]` (`{name, bone, offset}`). The
interface **includes** them by projection; they are not duplicated inside
`object`. The manifest publishes the projected list.

**Invariants**

- `origin` is the pivot used by placement and motion. A wheel declares its axle
  centre, not its rim.
- `bounds: auto` is computed from this object's own primitives **plus** every
  instance's world AABB at rest.
- `subobjects` is authored, never derived at build time. Changing it is a
  deliberate contract change and requires a version bump.
- `up`/`forward`/`unit` must equal the manifest's `upAxis`/`forwardAxis`/`units`.

---

## 4. `SubObject`

One stable, detachable piece of an object.

| Field | Type | Source |
|-------|------|--------|
| `id` | identifier | `object.subobjects[i]`; equals the built `SurfaceRange.name` |
| `primitive` | integer | index in the object's `meshes[i].primitives` |

**Invariants**

- `subobjects[i].id` equals the name of the built `SurfaceRange` at the same
  index, for an own object.
- The order of `subobjects` equals the built primitive order:
  `surfaces[]`, then resolved `parts[]`, then `boxes[]`, then instances are
  separate subtrees (not entries here).
- For an instance, the published ID is `<instance path>/<id>` and `primitive`
  indexes the child's mesh.

**Detachment contract**: a consumer reads `subobjects[]` from the manifest and
takes the referenced primitive. No mesh surgery, no name guessing.

---

## 5. `Instance` (declared)

One spatial placement of a referenced object.

| Field | Type | Default | Rules |
|-------|------|---------|-------|
| `name` | identifier | required | unique among instances of the parent |
| `object` | string | required | `name@MAJOR.MINOR.PATCH` |
| `attach` | `Attachment` | `{mode: world}` | see §6 |
| `transform` | `Transform` | identity | see §7 |
| `overrides` | `map<string, scalar>` | `{}` | only child `params[]`; type/range/enum checked |
| `motion` | `Motion[]` | `[]` | see §8; unique names per instance |

**Invariants**

- A child referenced by `instances[]` must declare an `object` interface; otherwise
  `instance-object-undeclared`.
- A child referenced by `instances[]` contributes geometry, manifest subtree,
  sockets and volumes — **never** clips or events.
- A parent with only `instances[]` and no `surfaces`/`parts`/`boxes` is valid
  geometry (`instances` counts as geometry).
- Instance names are unique within one parent, across nesting levels they are
  distinguished by their path.

---

## 6. `Attachment`

| Field | Type | Applies to | Rules |
|-------|------|------------|-------|
| `mode` | `world` \| `socket` \| `bone` | all | required |
| `socket` | identifier | `socket` only | must exist in the parent's `sockets[]` |
| `bone` | identifier | `bone` only | must exist in the parent's skeleton |

**Semantics**

- `world` — fixed to the parent as a whole; the child root follows the parent's
  root joint.
- `socket` — the child root follows a declared socket (bone + offset).
- `bone` — the child root rigidly follows a declared bone.

`world` forbids `socket`/`bone`; `socket` requires `socket` and forbids `bone`;
`bone` requires `bone` and forbids `socket`. Violations are
`instance-attach-invalid`; a missing target is `instance-attach-missing`.

---

## 7. `Transform`

| Field | Type | Default | Rules |
|-------|------|---------|-------|
| `translation` | `[x, y, z]` metres | `[0, 0, 0]` | finite |
| `rotation` | `[x, y, z]` degrees | `[0, 0, 0]` | applied X, then Y, then Z |
| `scale` | `[x, y, z]` ratio | `[1, 1, 1]` | finite, non-zero |

**Invariants**

- The transform is applied in the attachment frame, after the attach offset.
- It is a rest transform: motion channels compose on top of it at run time.

---

## 8. `Motion` (declared) and `MotionChannel` (resolved)

### 8.1 Declared

| Field | Type | Applies to | Rules |
|-------|------|------------|-------|
| `name` | identifier | all | unique within the instance |
| `mode` | `spin` \| `yaw` \| `oscillate` | all | required |
| `axis` | unit `[x, y, z]` | all | finite, length 1 ± 1e-6 |
| `default_rate` | float | all | `spin`/`yaw`: deg/s, finite non-zero; `oscillate`: Hz, finite > 0 |
| `amplitude` | float | `oscillate` only | deg, finite > 0; forbidden otherwise |
| `phase` | float | all | deg, finite; default 0 |

### 8.2 Resolved channel

| Field | Type | Source |
|-------|------|--------|
| `address` | string | `<instance path>/<motion name>` |
| `node` | string | the instance's root joint node name in the GLB |
| `kind` | `spin` \| `yaw` \| `oscillate` | `mode` |
| `mode` | `rotation` | constant (all motion is rotational) |
| `axis` | `[x, y, z]` | declared |
| `unbounded` | bool | `true` for `spin`, `false` for `yaw`/`oscillate` |
| `range` | `{min, max}` or null | `[-180, 180]` for `yaw`, `[-amplitude, amplitude]` for `oscillate`, null for `spin` |
| `default` | float | `0.0` |
| `default_rate` | float | declared |
| `phase` | float | declared |
| `units` | `"deg"` | constant |
| `timebase` | `"global"` | constant |

### 8.3 Evaluation

Let `t` be **global** seconds since stage load (not clip time).

| Mode | Angle |
|------|-------|
| `spin` | `phase + default_rate · t` |
| `yaw` | `phase + default_rate · t`, published as bounded; consumers may clamp or command it |
| `oscillate` | `amplitude · sin(2π · (default_rate · t + phase / 360))` |

**Invariants**

- No GLB animation channel targets a motion node.
- The function is continuous for all `t`; there is no loop boundary.
- Two instances of one object differ only by `phase` when a visual offset is
  wanted.

---

## 9. `ResolvedInstance` (build-time)

| Field | Type | Notes |
|-------|------|-------|
| `path` | string | `parent`-relative, dotted or slash-joined; stable |
| `name` | identifier | declared name |
| `object` | `ObjectRef` | pinned |
| `fingerprint` | sha256 | child GLB fingerprint (computed after build) |
| `built` | `BuiltCreature` | child skeleton, mesh, clips (clips discarded) |
| `attach` | `Attachment` | resolved target |
| `world_matrix` | 4×4 | attachment × transform, rest pose |
| `transform` | `Transform` | declared |
| `motion` | `MotionChannel[]` | resolved |
| `subobjects` | `SubObject[]` | namespaced `<path>/<id>` |
| `sockets` | `ManifestSocket[]` | namespaced `<path>/<socket>` |
| `volumes` | `ManifestVolume[]` | namespaced `<path>/<volume>` |
| `children` | `ResolvedInstance[]` | nested spatial children, same shape |

**Invariants**

- The child's clips and events are dropped; `built.clips` is never read into the
  parent manifest.
- The child's build seed is independent of the parent.
- `world_matrix` is used for the parent's world AABB and for preview placement.

---

## 10. `ObjectDocument` (registry entry)

| Field | Type | Notes |
|-------|------|-------|
| `name` | identifier | directory name |
| `version` | semver | file stem |
| `path` | string | project-relative source path |
| `sha256` | sha256 | canonical document hash (excludes `path`) |
| `recipe` | `Recipe` | parsed model |
| `document` | map | raw canonical YAML mapping |
| `versioned` | bool | `true` for `library/objects/...`, `false` for legacy |
| `declared` | bool | whether `object` is present |

**Invariants**

- `recipe.meta.name == name` and `recipe.meta.version == version`.
- Duplicate `(name, version)` is rejected; the second file becomes a scan warning.
- A malformed file is a warning, never a crash, so one bad object cannot hide the
  rest of the library.
- A name present both in `library/objects/` and in a flat category directory is a
  migration state: the versioned store wins and the legacy file emits
  `object-name-shadowed` (warning).

---

## 11. `ObjectPackage`

| Field | Type | Notes |
|-------|------|-------|
| `name` | identifier | object name |
| `version` | semver | object version |
| `fingerprint` | sha256 | `sha256(model.glb)` |
| `manifest_sha256` | sha256 | `sha256(manifest.json)` |
| `recipe_sha256` | sha256 | canonical recipe digest |
| `package_sha256` | sha256 | `sha256(<name>-<version>.zip)` |
| `files` | `PackageFile[]` | `{path, sha256, bytes}` |
| `provenance` | `Provenance` | see §12 |

**Contents** (exactly, no extras):

```text
recipe.yaml
model.glb
manifest.json
thumbnail.png
LICENCE
provenance.json
```

---

## 12. `Provenance`

| Field | Type | Notes |
|-------|------|-------|
| `schemaVersion` | `"1.0"` | |
| `object` | string | `name@version` |
| `fingerprint` | sha256 | GLB hash |
| `recipeSha256` | sha256 | canonical digest |
| `buildDigest` | sha256 | recipe + presets + instance documents |
| `toolVersion` | semver | `beastforge.__version__` |
| `texforgeVersion` | string | `texforge_version()` |
| `licence` | string | `MIT` |
| `instances` | `ProvenanceInstance[]` | `{path, object, fingerprint, recipeSha256}` in path order |

**Invariants**

- No wall clock, hostname or user is recorded.
- The provenance is a pure function of the build inputs and the toolchain.

---

## 13. `CatalogDocument` and `CatalogEntry`

See [`contracts/catalog.schema.json`](./contracts/catalog.schema.json) for the
structural schema.

### `CatalogDocument`

| Field | Type | Notes |
|-------|------|-------|
| `schemaVersion` | `"1.0"` | |
| `generatedBy` | `"beastforge"` | |
| `toolVersion` | semver | |
| `objects` | `CatalogEntry[]` | sorted by `(name, version)` |
| `warnings` | `{path, message}[]` | sorted by `(path, message)` |

### `CatalogEntry`

| Field | Type | Notes |
|-------|------|-------|
| `name`, `version` | identifier, semver | identity |
| `status` | `active` \| `superseded` | derived |
| `supersededBy` | semver or null | next higher version |
| `fingerprint` | sha256 | GLB hash |
| `manifestSha256` | sha256 | |
| `recipeSha256` | sha256 | |
| `category` | existing category enum | |
| `tags` | string[] | lowercase, sorted |
| `bounds` | `{min, max}` | world AABB at rest |
| `origin` | `[x, y, z]` | pivot |
| `up`, `forward`, `unit` | literals | interface |
| `sockets` | `{name, target, offset}[]` | projected |
| `subobjects` | `{id, primitive}[]` | own primitives |
| `instances` | `{name, object}[]` | direct spatial children |
| `motion` | `{address, kind, axis, defaultRate}[]` | flattened |
| `thumbnail` | string | catalog-relative path |
| `package` | string | catalog-relative path |
| `packageSha256` | sha256 | |
| `licence` | string | |

**Invariants**

- The entry is a projection of a successful build; it is never hand-edited.
- `fingerprint` equals `sha256` of the GLB bytes that `render` produces from the
  same source, presets and instance documents.
- `status` and `supersededBy` are derived from the set of versions for `name`.
- A `superseded` entry remains resolvable and is never removed while referenced.

---

## 14. Relationships to existing entities

| New entity | Existing entity | Relationship |
|------------|-----------------|--------------|
| `ObjectDocument` | `Recipe`, `PresetRegistry` | one recipe + its pinned presets |
| `Instance` | `PartInstance` | sibling composition axis; never merged |
| `MotionChannel` | `ControlChannel` | same address discipline; different target (node, global time) |
| `SubObject` | `SurfaceRange` | one primitive per entry, in built order |
| `ObjectPackage` | `RenderOutcome` | package wraps the rendered GLB + manifest |
| `CatalogEntry` | `viewer.catalog.CatalogEntry` | library catalog (published facts) vs viewer catalog (discovery) |

---

## 15. State transitions

### 15.1 Object version lifecycle

```mermaid
stateDiagram-v2
    [*] --> Draft: recipe authored
    Draft --> Validated: gate passes
    Validated --> Published: catalog build + package
    Published --> Superseded: a higher version is published
    Superseded --> [*]: withdraw (only if unreferenced)
    Published --> [*]: withdraw (only if unreferenced)
    Draft --> Rejected: gate fails
    Rejected --> Draft: fix and re-validate
```

Rules:

- **Draft → Validated**: the object declares its interface and passes the gate.
- **Validated → Published**: a package exists and the catalog entry records its
  fingerprint.
- **Published → Superseded**: automatic when a higher version for the same name is
  published; the old version stays resolvable.
- **Withdraw**: allowed only when no catalogued object references that exact
  version (recursively); otherwise `object-referenced`.
- A published version is immutable: editing geometry requires a new version file.

### 15.2 Instance resolution state (per reference)

```mermaid
stateDiagram-v2
    [*] --> Unresolved
    Unresolved --> Resolved: exact pin found
    Unresolved --> Missing: name/version absent
    Resolved --> Cyclic: ref on the current path
    Resolved --> TooDeep: depth > max_instance_depth
    Resolved --> Built: child prepare succeeds
    Built --> [*]
```

---

## 16. Invariants summary

1. Every catalogued object declares origin, up, forward, unit, bounds, sockets and
   sub-objects (FR-002, SC-002).
2. Every reference pins an exact version and resolves offline (FR-001, FR-019).
3. Structural children deform with the parent; spatial children keep their own
   root and stay detachable (FR-005, FR-004).
4. A spatial child contributes no clips or events to the parent (FR-009).
5. The declared sub-object set equals the built primitive set, in order
   (FR-010, FR-011).
6. Motion is a named channel on global time, with no GLB track (FR-012–FR-014).
7. Every failure is a stable finding and no partial artifact is written (FR-022).
8. Rebuilding the same inputs produces byte-identical GLB, manifest, package and
   catalog entry (FR-021, SC-006).
