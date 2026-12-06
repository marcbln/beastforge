# Contract — Manifest 1.3 additions

**Feature**: `006-composable-object-library` | **Status**: normative

The manifest is the shipped consumer contract (ADR 261114-1). This feature makes
it **1.3** with additive fields only. Every addition is optional to a reader;
payloads at 1.0, 1.1 and 1.2 remain readable by `read_manifest_compatible`.

The producer model is `model/manifest.py`; the assembler is
`export/manifest.py`. Unknown producer-side keys are rejected, so the model and
this contract must change together.

---

## 1. Version and compatibility

| Field | Value |
|-------|-------|
| `schemaVersion` | `"1.3"` |
| Consumer rule | major-strict (`1`), minor-tolerant (ignore unknown fields) |
| Required fields | unchanged from 1.2 |
| New fields | optional to a reader |

A 1.2 reader ignores `object`, `instances` and `motionChannels` and still gets a
valid, usable manifest: the parent mesh, skeleton, clips, sockets, volumes and
materials are unchanged in meaning.

The schema file at
`specs/001-procedural-creature-generator/contracts/schema/manifest.schema.json`
gains the new optional properties; it is extended additively, not replaced.

---

## 2. `object` (new, optional)

Declares the built object's interface. Present when the recipe declares
`object:`; absent for legacy assets.

```json
"object": {
  "origin": [0.0, 0.25, 0.0],
  "up": "Y",
  "forward": "-Z",
  "unit": "m",
  "bounds": {"min": [-0.7, 0.0, -0.5], "max": [0.7, 0.6, 0.5]},
  "subobjects": [
    {"id": "bed", "primitive": 0},
    {"id": "side-left", "primitive": 1}
  ]
}
```

| Field | Type | Notes |
|-------|------|-------|
| `origin` | `[x, y, z]` | metres; the placement/motion pivot |
| `up` | `"Y"` | |
| `forward` | `"-Z"` | |
| `unit` | `"m"` | |
| `bounds` | `{min, max}` | computed world AABB of this object at rest |
| `subobjects` | `{id, primitive}[]` | ordered; `primitive` indexes the object's mesh |

- `subobjects` describes **this object's own primitives only**. Spatial children
  are under `instances[]`.
- `primitive` is the index in the object's mesh `primitives[]`, so a consumer can
  detach by index without name parsing.
- Sockets are published by the existing top-level `sockets[]`; the interface
  includes them by projection and does not duplicate them.

---

## 3. `instances` (new, optional)

One entry per direct spatial child, in declaration order.

```json
"instances": [
  {
    "path": "wheel-front-left",
    "object": "wheel",
    "version": "1.0.0",
    "fingerprint": "3f2a…",
    "attach": {"mode": "socket", "socket": "axle-front-left"},
    "transform": {
      "translation": [0.0, 0.0, 0.0],
      "rotation": [0.0, 0.0, 0.0],
      "scale": [1.0, 1.0, 1.0]
    },
    "bounds": {"min": [-0.18, -0.18, -0.06], "max": [0.18, 0.18, 0.06]},
    "subobjects": [
      {"id": "wheel-front-left/tyre", "primitive": 0},
      {"id": "wheel-front-left/hub", "primitive": 1}
    ],
    "sockets": [],
    "motion": [
      {"address": "wheel-front-left/roll", "kind": "spin",
       "axis": [1.0, 0.0, 0.0], "defaultRate": 180.0, "phase": 0.0}
    ]
  }
]
```

| Field | Type | Notes |
|-------|------|-------|
| `path` | string | stable, unique; also the GLB node prefix |
| `object` | identifier | child name |
| `version` | semver | exact pin |
| `fingerprint` | sha256 | child GLB hash |
| `attach` | `{mode, socket?, bone?}` | resolved attachment |
| `transform` | `{translation, rotation, scale}` | rest transform |
| `bounds` | `{min, max}` | child AABB after `transform`, in the immediate parent's local space |
| `subobjects` | `{id, primitive}[]` | IDs namespaced `<path>/<id>` |
| `sockets` | `{name, target, offset}[]` | namespaced `<path>/<socket>` |
| `motion` | `{address, kind, axis, defaultRate, phase}[]` | see §4 |
| `instances` | `InstanceEntry[]` | nested spatial children, same shape (default `[]`) |

- Nested instances appear as nested `instances[]` under their parent entry (the
  same shape, recursively). The depth cap is 4. Each entry's `path` is relative to
  the root object, so it is unique across the whole tree and is also the GLB node
  prefix.
- `fingerprint` is the hash of the child package's GLB, so a consumer can verify
  that the embedded subtree is the published version.
- A child's clips and events are **not** present anywhere in the parent manifest.

---

## 4. `motionChannels` (new, optional)

A flat list of every motion channel in the composed object, in path order. This is
the surface a runtime reads; `instances[].motion` is the per-instance view.

```json
"motionChannels": [
  {
    "address": "wheel-front-left/roll",
    "name": "roll",
    "node": "wheel-front-left/root",
    "kind": "spin",
    "mode": "rotation",
    "axis": [1.0, 0.0, 0.0],
    "unbounded": true,
    "range": null,
    "default": 0.0,
    "defaultRate": 180.0,
    "phase": 0.0,
    "units": "deg",
    "timebase": "global"
  }
]
```

| Field | Type | Notes |
|-------|------|-------|
| `address` | string | `<instance path>/<motion name>`; unique |
| `name` | identifier | motion name |
| `node` | string | GLB node name to rotate |
| `kind` | `spin` \| `yaw` \| `oscillate` | |
| `mode` | `"rotation"` | all motion is rotational |
| `axis` | `[x, y, z]` | unit vector |
| `unbounded` | bool | `true` only for `spin` |
| `range` | `{min, max}` or null | see below |
| `default` | number | `0.0` |
| `defaultRate` | number | deg/s for spin/yaw, Hz for oscillate |
| `phase` | number | degrees |
| `units` | `"deg"` | |
| `timebase` | `"global"` | never clip time |

Range:

- `spin` → `null`
- `yaw` → `{"min": -180.0, "max": 180.0}`
- `oscillate` → `{"min": -amplitude, "max": amplitude}`

**Invariant**: no GLB animation channel targets a `motionChannels[].node`. A
contract test parses the GLB and asserts this.

---

## 5. Changed meaning (not shape)

- `bounds` remains `{min, max}` but is now the world AABB **including every
  instance's transformed geometry**, not just the parent mesh.
- `budgets.vertices`, `triangles` and `bones` count the parent's own geometry and
  skeleton. Instance geometry is budgeted by the child's own manifest; the parent
  does not re-count it. (Rationale: a cart with four wheels must not fail because
  the wheels are counted four times; the child package is the budget owner.)
- `skeleton.joints` describes the parent skeleton only. Child joints are internal
  to their subtree and are not published as parent joints.
- `parts[]` remains the structural axis and is unchanged.

---

## 6. Omission rules

The producer emits fields in this order of preference:

- `range` is omitted when `null` (matching the existing control omission rule).
- `socket`/`bone` are omitted when the attach mode does not use them.
- `instances` and `motionChannels` are omitted when empty (an empty array is
  allowed but not emitted, keeping legacy manifests byte-identical).
- `object` is omitted when the recipe does not declare it.
- `subobjects` is always present inside `object` and each instance (it may be
  `[]`).

`manifest_json` applies these omissions; the strict `Manifest` model defaults them
so old payloads still parse.

---

## 7. Example: composed cart (excerpt)

```json
{
  "schemaVersion": "1.3",
  "creature": {"name": "cart", "category": "prop", "description": "…"},
  "bounds": {"min": [-0.7, 0.0, -0.55], "max": [0.7, 0.62, 0.55]},
  "object": {
    "origin": [0.0, 0.25, 0.0],
    "up": "Y",
    "forward": "-Z",
    "unit": "m",
    "bounds": {"min": [-0.7, 0.0, -0.55], "max": [0.7, 0.62, 0.55]},
    "subobjects": [
      {"id": "bed", "primitive": 0},
      {"id": "side-left", "primitive": 1},
      {"id": "side-right", "primitive": 2}
    ]
  },
  "instances": [
    {"path": "wheel-front-left", "object": "wheel", "version": "1.0.0",
     "fingerprint": "…", "attach": {"mode": "socket", "socket": "axle-front-left"},
     "transform": {"translation": [0, 0, 0], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
     "bounds": {"min": [-0.18, -0.18, -0.06], "max": [0.18, 0.18, 0.06]},
     "subobjects": [{"id": "wheel-front-left/tyre", "primitive": 0}],
     "sockets": [],
     "motion": [{"address": "wheel-front-left/roll", "kind": "spin",
                 "axis": [1, 0, 0], "defaultRate": 180.0, "phase": 0.0}]}
  ],
  "motionChannels": [
    {"address": "wheel-front-left/roll", "name": "roll",
     "node": "wheel-front-left/root", "kind": "spin", "mode": "rotation",
     "axis": [1, 0, 0], "unbounded": true, "range": null, "default": 0.0,
     "defaultRate": 180.0, "phase": 0.0, "units": "deg", "timebase": "global"}
  ]
}
```

---

## 8. Consumer checklist

A consumer that understands 1.3 can:

1. Place the object by `object.origin`.
2. Read the world AABB from `bounds`.
3. Detach any own sub-object by `object.subobjects[].primitive`.
4. Walk `instances[]` recursively and place child node subtrees by `attach` and
   `transform`.
5. Detach a child sub-object by its namespaced `id` and `primitive`.
6. Drive motion by reading `motionChannels[]` and evaluating `angle(t)` on global
   time, or command `yaw` directly.
7. Verify the embedded child against `fingerprint`.

A consumer that understands only 1.2 still loads the parent mesh, skeleton,
clips, sockets, volumes and materials and shows a static composed object.
