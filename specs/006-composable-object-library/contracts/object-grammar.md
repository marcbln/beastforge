# Contract — Object grammar and composition

**Feature**: `006-composable-object-library` | **Status**: normative

This contract defines the authored surface of a composable object: the `object:`
block, `instances[]`, attachment, transforms, parameter overrides, motion
channels and the sub-object list. It extends the recipe grammar in
`specs/001-procedural-creature-generator/contracts/recipe-grammar.md` and the
parts grammar in `specs/003-closed-part-library/contracts/parts-grammar.md`.

Every key is inert data (`yaml.safe_load` only). Unknown keys are rejected at every
level.

---

## 1. Storage and identity

```text
library/objects/<name>/<version>.yaml      # versioned, catalogued
library/<category>/<name>.yaml             # legacy, single-version, uncatalogued
```

- `meta.name` MUST equal the directory name.
- `meta.version` MUST equal the file stem for a versioned object.
- `meta.version` MUST match `^\d+\.\d+\.\d+$`.
- A `(name, version)` pair MUST be unique across the whole library
  (`object-duplicate-name`).
- A name MAY exist both under `library/objects/` and in a flat category directory
  during migration; the versioned store wins and the legacy file emits
  `object-name-shadowed`. Remove the flat file once the name is fully promoted.
- A version file is immutable once published. Editing geometry or the interface
  requires a new version file.

Legacy files remain valid and render as today. They are not catalogued until they
declare an `object:` block (see §9).

---

## 2. The `object:` block

Optional. When present, it declares the object interface.

```yaml
object:
  origin: [0.0, 0.42, 0.0]      # metres, pivot for placement and motion
  up: Y                          # only Y
  forward: "-Z"                  # only -Z
  unit: m                        # only m
  bounds: auto                   # or {min: [x, y, z], max: [x, y, z]}
  subobjects:                    # authored, ordered, unique
    - hull
    - bed-01
    - bed-02
```

| Key | Required | Type | Rules |
|-----|----------|------|-------|
| `origin` | yes | `[x, y, z]` | finite; inside `bounds` |
| `up` | no (`Y`) | `"Y"` | any other value is `object-orientation-unsupported` |
| `forward` | no (`"-Z"`) | `"-Z"` | any other value is `object-orientation-unsupported` |
| `unit` | no (`m`) | `"m"` | any other value is `object-unit-unsupported` |
| `bounds` | no (`auto`) | `auto` or `{min, max}` | explicit must match computed AABB within `1e-4 m` |
| `subobjects` | yes | `string[]` | unique identifiers; may be `[]` when the object has no own primitives |

### 2.1 Origin

`origin` is the pivot a consumer places the object by and the point motion rotates
about. It is expressed in the object's local frame (the same frame as `bounds`).

- A wheel declares its axle centre, so `spin` turns the wheel about the axle.
- A crate declares its base centre, so it rests on the ground.
- A turret dome declares its yaw axis base.

`origin` MUST lie inside the computed or declared `bounds`
(`object-origin-outside-bounds`).

### 2.2 Bounds

- `bounds: auto` computes the AABB from this object's own primitives **and** every
  instance's world AABB at rest.
- Explicit `{min, max}` must be finite, have `min <= max` per axis, and match the
  computed AABB within `1e-4 m` (`object-bounds-mismatch`).
- The published manifest `bounds` is always the computed world AABB.

### 2.3 Sub-objects

`subobjects[]` is an **ordered list of primitive names**. It must equal the built
primitive order exactly:

```text
surfaces[]  →  resolved parts[]  →  boxes[]
```

- Each entry must be a valid identifier and unique.
- The set and order must match the built `SurfaceRange` list exactly.
  - missing built primitive → `subobject-mismatch` (`kind: missing`)
  - extra declared entry → `subobject-mismatch` (`kind: extra`)
  - duplicate entry → `subobject-mismatch` (`kind: duplicate`)
  - same set, different order → `subobject-mismatch` (`kind: reordered`)
- Instances are **not** entries in the parent's `subobjects[]`; they are published
  under `instances[].subobjects[]` with namespaced IDs.
- Changing the list is a contract change and requires a version bump.

Sockets are declared by the existing top-level `sockets[]`; the interface includes
them by projection. Do not duplicate sockets inside `object`.

---

## 3. Two composition axes

| Axis | Slot | Child is | Deforms with parent | Merged into parent skin | Contributes clips |
|------|------|----------|---------------------|--------------------------|-------------------|
| Structural | `parts[]` | a preset bound to bones | yes | yes | n/a |
| Spatial | `instances[]` | a whole object | no | no (own subtree) | no |

The slot decides. A bone bind never turns a spatial instance into a structural
part, and a preset never becomes a detachable object.

---

## 4. `instances[]`

Optional. Places whole referenced objects relative to this one.

```yaml
instances:
  - name: wheel-front-left
    object: "wheel@1.0.0"
    attach: {mode: socket, socket: axle-front-left}
    transform:
      translation: [0.0, 0.0, 0.0]
      rotation: [0.0, 0.0, 0.0]     # degrees, X then Y then Z
      scale: [1.0, 1.0, 1.0]
    overrides:
      tyre-radius: 0.34
    motion:
      - {name: roll, mode: spin, axis: [1, 0, 0], default_rate: 180.0, phase: 0.0}
```

| Key | Required | Type | Rules |
|-----|----------|------|-------|
| `name` | yes | identifier | unique within this recipe's `instances[]` |
| `object` | yes | `name@MAJOR.MINOR.PATCH` | exact pin; the target must declare an `object:` block |
| `attach` | no (`world`) | `Attachment` | §5 |
| `transform` | no (identity) | `Transform` | §6 |
| `overrides` | no (`{}`) | map | §7 |
| `motion` | no (`[]`) | `Motion[]` | §8; unique names |

**Rules**

- An `instances[]`-only recipe is valid geometry. `recipe-empty-geometry` accepts
  any of `surfaces`, `parts`, `boxes`, `instances`.
- The target object MUST declare an `object:` block
  (`instance-object-undeclared`).
- The target's `up`, `forward` and `unit` MUST equal the parent's
  (`instance-interface-mismatch`).
- Direct and indirect self-reference is rejected (`instance-cycle`).
- Nesting depth is limited by `budgets.max_instance_depth` (default `4`,
  `instance-depth-exceeded`).
- The child keeps its own root, skeleton, materials and sub-objects.
- The child's clips and events are never merged into the parent. There is no
  warning: this is the contract.

---

## 5. Attachment

```yaml
attach: {mode: world}
attach: {mode: socket, socket: axle-front-left}
attach: {mode: bone, bone: hand-l}
```

| Mode | Meaning | Required | Forbidden |
|------|---------|----------|-----------|
| `world` | fixed to the parent as a whole; follows the parent root | — | `socket`, `bone` |
| `socket` | follows a declared socket | `socket` | `bone` |
| `bone` | rigidly follows a declared bone | `bone` | `socket` |

- `socket` must name an entry in the parent's `sockets[]`
  (`instance-attach-missing`).
- `bone` must name an entry in the parent's `skeleton.bones`
  (`instance-attach-missing`).
- A mode/value mismatch is `instance-attach-invalid`.

Attachment is resolved at build time to a world matrix at rest:
`parent bone world matrix × socket offset × instance transform`.

---

## 6. Transform

```yaml
transform:
  translation: [0.0, 0.0, 0.0]   # metres, in the attachment frame
  rotation: [0.0, 0.0, 0.0]      # degrees, applied X then Y then Z
  scale: [1.0, 1.0, 1.0]         # ratio, non-zero
```

- All components must be finite.
- `scale` components must be non-zero.
- The transform is a rest transform; motion composes on top at run time.
- The transform is applied after the attach offset.

---

## 7. Parameter overrides

```yaml
overrides:
  tyre-radius: 0.34
  spokes: 8
```

- A key MUST be a declared `params[].name` of the referenced object
  (`instance-override-unknown`, with a nearest-name suggestion).
- The value MUST satisfy the declared `type`, `min`/`max` and `enum` values
  (`instance-override-type`, `instance-override-range`).
- An override may not reach into the child's skeleton, surfaces, parts, boxes or
  materials. There is no syntax for that.
- Omitted parameters keep their defaults.

---

## 8. Motion channels

```yaml
motion:
  - {name: roll, mode: spin, axis: [1, 0, 0], default_rate: 180.0, phase: 0.0}
  - {name: aim, mode: yaw, axis: [0, 1, 0], default_rate: 30.0}
  - {name: sway, mode: oscillate, axis: [0, 1, 0], default_rate: 0.5,
     amplitude: 12.0, phase: 90.0}
```

| Key | Required | Applies to | Rules |
|-----|----------|------------|-------|
| `name` | yes | all | identifier; unique per instance |
| `mode` | yes | all | `spin`, `yaw`, `oscillate` |
| `axis` | yes | all | finite unit vector, length 1 ± 1e-6 |
| `default_rate` | yes | all | `spin`/`yaw`: deg/s, finite non-zero; `oscillate`: Hz, finite > 0 |
| `amplitude` | `oscillate` only | `oscillate` | deg, finite > 0; forbidden for `spin`/`yaw` |
| `phase` | no (`0`) | all | deg, finite |

### 8.1 Semantics

| Mode | Motion | Published channel |
|------|--------|-------------------|
| `spin` | unbounded constant rotation | `unbounded: true`, `range: null` |
| `yaw` | bounded rotation | `unbounded: false`, `range: {min: -180, max: 180}` |
| `oscillate` | periodic rotation | `unbounded: false`, `range: {min: -amplitude, max: amplitude}` |

### 8.2 Evaluation (normative)

`t` is **global** seconds since stage load, not clip time.

| Mode | Angle in degrees |
|------|------------------|
| `spin` | `phase + default_rate · t` |
| `yaw` | `phase + default_rate · t` (the consumer may clamp/command it) |
| `oscillate` | `amplitude · sin(2π · (default_rate · t + phase / 360))` |

- The value is continuous for all `t`. There is no loop boundary and no snap.
- The GLB MUST NOT contain an animation channel targeting a motion node.
- A consumer that ignores channels shows the child at its rest transform.
- The viewer and showroom animate at `default_rate`; a runtime may override the
  rate because the channel is a control, not baked data.

### 8.3 Address

`<instance path>/<motion name>`, for example `wheel-front-left/roll`. Addresses are
unique across the whole composed object. The manifest also publishes the node name
so a consumer can bind without parsing the address.

---

## 9. Migration and strictness

- `object:` and `instances:` are optional.
- A recipe without `object:` validates and renders as today, with
  `object-interface-undeclared` (warning).
- Catalog commands include only objects that declare `object:`.
- `--strict` (used by CI) promotes `object-interface-undeclared` to an error once
  migration is complete.
- `beastforge objects adopt <name>` writes a draft `object:` block from the
  current build for review. The committed block is authored, not derived at build
  time.

---

## 10. Worked example

```yaml
meta:
  name: cart
  description: "A flat-bed cart with four spoked wheels and a crate."
  category: prop
  tested_with: beastforge 0.6.0
  version: 1.0.0

object:
  origin: [0.0, 0.25, 0.0]
  bounds: auto
  subobjects: [bed, side-left, side-right, axle-front, axle-rear]

skeleton:
  root: root
  bones:
    - {name: root, parent: null, rest: {translation: [0, 0.25, 0], rotation: [0, 0, 0, 1], scale: [1, 1, 1]}}
    # ...

boxes:
  - {name: bed, bone: root, center: [0, 0.05, 0], size: [1.4, 0.08, 0.8], material: wood}
  # ...

sockets:
  - {name: axle-front-left, bone: root, offset: [-0.6, 0.0, -0.35]}
  # ...

instances:
  - name: wheel-front-left
    object: "wheel@1.0.0"
    attach: {mode: socket, socket: axle-front-left}
    motion:
      - {name: roll, mode: spin, axis: [1, 0, 0], default_rate: 180.0}
  # ... three more wheels ...
  - name: crate
    object: "wooden-crate@1.1.0"
    attach: {mode: bone, bone: root}
    transform: {translation: [0.0, 0.09, 0.0], rotation: [0.0, 18.0, 0.0]}
```

The cart is an ordinary object: `render`, `validate`, `list` and the viewer accept
it without special cases. Its GLB contains the cart mesh plus five instance
subtrees; its manifest publishes the interface, the instances and five motion
channels.
