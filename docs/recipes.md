# Authoring creatures

A recipe is one YAML file at `library/<category>/<name>.yaml`. It is inert data:
`yaml.safe_load` only, no executable content, and every unknown key is rejected.
The skeleton is declared first; surfaces bind to its bones.

The normative grammar and the shipped examples are
[contracts/recipe-grammar.md](../specs/001-procedural-creature-generator/contracts/recipe-grammar.md)
and `library/`. The structural schema is
[recipe.schema.json](../specs/001-procedural-creature-generator/contracts/schema/recipe.schema.json).

## Sections

```yaml
meta:        # catalog identity (required)
params:      # declared knobs (required, may be [])
budgets:     # measured-value ceilings (required)
skeleton:    # bones + chains — declared first (required)
surfaces:    # hand-authored skinned regions (optional, may be [])
parts:       # reusable preset instances (optional, may be [])
boxes:       # closed box primitives for props (optional, may be [])
materials:   # texforge texture references (required, may be [])
clips:       # clip generators + events (optional, may be [])
sockets:     # attachment points (optional)
volumes:     # hit / weak-point / collision proxies (required; >=1 hit)
phases:      # boss phase thresholds (required for category boss)
```

At least one of `surfaces` / `parts` / `boxes` must produce geometry.

## Props and boxes

A prop is a normal recipe with `meta.category: prop`. It uses one root bone,
declares at least one hit volume, and usually has no clips. Boxes are the
hard-surface primitive: a closed rectangular solid bound to exactly one bone.

```yaml
meta:
  name: wooden-crate
  category: prop
  # ...
skeleton:
  root: root
  bones:
    - {name: root, parent: null, rest: {translation: [0, 0, 0], rotation: [0, 0, 0, 1], scale: [1, 1, 1]}}
boxes:
  - {name: lid-left, bone: root, center: [0, 0.895, -0.29], size: [0.86, 0.035, 0.25], material: wood}
  - {name: brace-front, bone: root, center: [0, 0.455, -0.474], size: [1.04, 0.085, 0.028], rotation: [0, 0, 45], material: wood}
```

- `center` and `size` are metres in the bound bone's local space; every value in
  `size` must be positive.
- `rotation` is degrees applied X, then Y, then Z.
- Every box is watertight, gets one joint at weight 1.0, and emits planar UVs at
  one texture tile per metre.
- Boxes are appended after surfaces/parts and remain **separate glTF
  primitives**. That is deliberate: a consumer can detach the boards of a crate
  and throw them. Do not merge them into one mesh.
- `prop` (like `other`) does not require the core creature clips. A prop may
  still declare clips and sockets if it needs them.

## Identifiers

`meta.name`, bones, chains, surfaces, materials, clips, sockets, volumes, and
phases match `^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$` and are at most 64 chars.
`meta.name` must equal the file stem. Names are a public contract once shipped.

## Parameters

Declare every knob used by the build. `--set key=value` overrides a declared
parameter; an unknown key is a `recipe-unknown-param` error with a nearest-name
suggestion. The declared `seed` parameter is part of the run seed, so changing
it changes seeded variation.

```yaml
params:
  - {name: body-length, type: float, default: 2.4, min: 1.2, max: 4.0, unit: m,
     description: "Tip-to-tail body length."}
  - {name: seed, type: int, default: 1717, min: 0, max: 1000000,
     description: "Deterministic noise seed."}
```

Types: `int`, `float`, `bool`, `enum` (requires `values`), `string`.

## Skeleton

```yaml
skeleton:
  root: root
  bones:
    - {name: root, parent: null, rest: {translation: [0, 0.9, 0], rotation: [0, 0, 0, 1], scale: [1, 1, 1]}}
    - {name: spine-01, parent: root, rest: {translation: [0, 0, 0.55], rotation: [0, 0, 0, 1], scale: [1, 1, 1]}}
    # ...
  chains:
    - {name: front-left-leg, bones: [upper-fl, lower-fl, foot-fl]}
```

- Exactly one bone has `parent: null` and it equals `skeleton.root`.
- `rest` is relative to the parent: metres, a unit quaternion `[x, y, z, w]`,
  and positive non-zero scale.
- A chain is an ordered, contiguous parent→child run. Its first bone's parent is
  the attachment (torso, shoulder, hip, ...).
- Limb bones must have positive rest length. Cycles, duplicates, unreachable
  bones, and degenerate/inverted transforms fail validation.

## Surfaces

Surfaces have two modes. `sweep` turns a cross-section into a tube along a bone
chain; `extrude` turns a closed 2D outline into a shaped solid. Swept kinds are
`swept-solid`, `shell`, and `rigid-part`; extruded surfaces use
`extruded-solid`. `limb-tube` and `torso-shell` remain accepted aliases. Every
kind is capped and therefore closed.

```yaml
surfaces:
  - name: body
    mode: sweep
    kind: torso-shell
    bones: [spine-01, spine-02, spine-03]
    rings: 12
    segments: 16
    radius: {start: 0.42, end: 0.30}
    blend: 0.25
    modifiers:
      taper: {start: 1.0, end: 0.85}
      twist: 0.0
      radial_noise: {amplitude: 0.03, frequency: 4.0, seed: 7}
      squash: [1.0, 0.9, 1.0]
      scale: [1.0, 1.0, 1.0]
    material: hide

  - name: head-plate
    mode: sweep
    kind: rigid-part
    bones: [head]
    rigid_bone: head
    rings: 4
    segments: 6
    radius: {start: 0.22, end: 0.22}
    material: chitin

  - name: winglet
    mode: extrude
    kind: extruded-solid
    bones: [wing-tip]
    rigid_bone: wing-tip
    depth: 0.07
    rotation: [0, 0, -12]
    outline:
      plane: YZ
      path: "M 0 -0.18 L 0 0.12 L 0.10 0.14 Q 0.24 0.16 0.30 0.10 L 0.32 -0.04 L 0.18 -0.16 Z"
    material: trim
```

Or as a point list, optionally smoothed as a closed spline:

```yaml
    outline:
      plane: YZ
      samples: 16
      points: [[0, -0.18], [0, 0.12], [0.10, 0.14], [0.30, 0.10], [0.32, -0.04], [0.18, -0.16]]
```

A silhouette may carry holes, morph from one shape to another, scale across the
extrusion, and follow a curved axis:

```yaml
  - name: blade
    mode: extrude
    kind: extruded-solid
    bones: [blade-tip]
    rigid_bone: blade-tip
    outline:
      plane: XZ
      path: "M -0.5 -0.2 L 0.5 -0.2 L 0.5 0.2 L -0.5 0.2 Z M -0.1 -0.05 L 0.1 -0.05 L 0.1 0.05 L -0.1 0.05 Z"
    outline_end:
      path: "M -0.3 -0.1 L 0.3 -0.1 L 0.3 0.1 L -0.3 0.1 Z M -0.05 -0.02 L 0.05 -0.02 L 0.05 0.02 L -0.05 0.02 Z"
    scale: {start: [1.0, 1.0], end: [0.6, 0.5]}
    axis:
      points: [[0, 0, -0.05], [0.1, 0.02, 0.15], [0.25, 0.05, 0.35]]
      samples: 12
```

For three or more sections, replace `outline_end` and `scale` with explicit
stations (they are mutually exclusive):

```yaml
    outline: {plane: XZ, path: "..."}
    stations:
      - {at: 0.0, scale: [1.0, 1.0]}
      - {at: 0.5, outline: {path: "..."}, scale: [0.8, 0.9]}
      - {at: 1.0, scale: [0.35, 0.5]}
```

- A limb/torso is a continuous sweep along its bone chain. Skin weights are
  assigned at construction: 1–2 influences, blended across joints with a
  clamped smoothstep, normalized to 1.0.
- `blend` is a joint-band fraction; it is clamped to at most `0.35 * bone_length`.
- `radius` is a `{start, end}` linear profile or a per-position list; it is
  required by `sweep` and ignored by `extrude`.
- `rings` is the number of cross-sections; `segments` is the number of radial
  samples. Both must be positive (rings ≥ 2, segments ≥ 3). `rings`, `segments`,
  `blend`, and `modifiers` apply to `sweep` only.
- UVs are emitted by the sweep: `U` along the sweep and `V` around it. The
  closing radial column is duplicated at `V = 1`, so the last quad wraps
  forward; caps project a small texture disc rather than collapsing the rim
  onto one texel column.
- Silhouette modifiers are seeded and deterministic: `taper`, `twist`,
  `radial_noise`, `squash`, `scale`.
- A rigid part binds to exactly one bone with weight 1.0 and is capped.
- An extruded surface is the shaped alternative: author the silhouette you want
  in a plane and give it a thickness. `outline` is either `points` (metres,
  closed implicitly) or an SVG-style `path`; `plane` is `XY`, `XZ`, or `YZ`.
  `depth` is the straight thickness along the plane normal, centred on the bone.
- `path` accepts `M`/`L`/`H`/`V`/`C`/`S`/`Q`/`T`/`A`/`Z`, absolute or relative,
  with implicit repeated linetos after `M`. It may contain any number of closed
  subpaths; `Z` is optional because a fill closes implicitly. Curves flatten at
  `samples` steps per segment (`0` → 12).
- Subpath nesting is decided by containment, not by order: a ring inside an odd
  number of other rings is a hole, and an island inside a hole is solid again.
  Holes may be any shape; the gate rejects rings that cross or leave no island
  area. Ear-clipping bridges each hole into its island, so a perforated outline
  stays one closed, outward-wound solid.
- `points` with `samples > 0` are resampled as a closed centripetal
  Catmull-Rom spline; `samples: 0` keeps the authored polygon crisp.
- `outline_end` morphs the section from `outline` to the end silhouette. Both
  must contain the same islands and holes, but may list them in **any order**:
  rings are matched by nesting depth and nearest centroid. The builder resamples
  them by arc length only when the silhouettes differ, keeping the authored
  first point as the seam. A plain extrusion therefore keeps its crisp corners.
- `scale: {start: [su, sv], end: [su, sv]}` scales every section linearly.
  Scaling is applied in the outline plane before the axis frame, about the
  outline origin `(0, 0)`; use `center` to move the pivot.
- Use `stations` instead of `outline_end`/`scale` for three or more sections.
  A station may override `outline` and `scale`; an omitted field inherits.
  `at` is the normalised arc-length position along the axis; omitted positions
  are evenly spaced. A station silhouette has no `plane`; it uses the surface
  outline's plane.
- `axis` replaces `depth` (setting both is rejected) with a curved extrusion
  path. Points are `[u, v, w]` in the outline frame — `u`/`v` lie in the plane
  and `w` runs along its normal. The first point is the centre of the start
  cap. `samples > 0`
  resamples the waypoints as a Catmull-Rom path with that many cross-sections.
  Cross-sections use rotation-minimising frames, so a curved axis does not spin
  the silhouette. The gate rejects a bend tight enough to fold one cross-section
  through an earlier one (`surface-self-intersection`); distribute the curve
  over more samples or reduce the section size instead of fixing it in render.
- `center` and `rotation` (degrees, X then Y then Z) offset the finished
  extrusion in bone space, like a box. `rotation` is applied after the axis.
- Extruded caps are ear-clipped with hole bridging, so concave and perforated
  outlines stay one closed solid. Extruded surfaces are rigid: exactly one bone,
  weight 1.0. A wing, fin, blade, armour plate, or panel is a shape, not a
  deformed tube.
- Any `mode` other than `sweep` or `extrude` is rejected with
  `surface-unsupported-mode`.
- Every surface must be a closed solid. Caps are unconditional; there is no
  `open` or `two-sided` option.

## Part instances

A recipe may assemble reusable presets instead of, or alongside, hand-authored
surfaces. Presets live at `library/parts/<preset>/<MAJOR.MINOR.PATCH>.yaml` and
are immutable once published.

```yaml
parts:
  - name: front-left-leg
    preset: organic-leg
    preset_version: "1.0.0"
    bind: {upper: upper-fl, lower: lower-fl, foot: foot-fl}
    overrides: {radius-end: 0.045}
    material: hide
```

- `name` is unique across surfaces, parts, and boxes.
- `preset_version` is an exact pin, never a range. Missing names/versions fail
  with `part-preset-missing` / `part-preset-version-missing`.
- `bind` maps every `@slot` used by the preset (surface, controls, auto) to an
  existing bone. Extras and unbound slots are errors.
- `overrides` use the closed vocabulary `radius-start`, `radius-end`, `rings`,
  `segments`, `blend`, `taper-start`, `taper-end`, `twist`, `noise-amplitude`,
  `noise-frequency`, `noise-seed`, `squash-x/y/z`, and `scale-x/y/z`. Omitted keys
  keep the preset value; nested objects are never replaced wholesale.
- `material` overrides the preset surface material and must be declared in
  `materials[]`.
- A recipe with neither `surfaces` nor `parts` nor `boxes` fails with
  `recipe-empty-geometry`.

## Controls and automatic motion

Controls and automatic behaviours may be declared on a preset or overridden by
name on an instance. Control joints may be `@slots`; they resolve to concrete
bones and publish an address of `<part>/<control>` in manifest 1.1.

```yaml
controls:
  - {name: swing, joint: "@upper", axis: [1, 0, 0], mode: rotation,
     range: {min: -35, max: 35}, default: 0, units: deg}

auto:
  - {name: breathe, kind: breathe, joint: "@spine-2",
     amplitude: 0.03, period: 2.0, phase: 0}
```

- Rotation controls use `units: deg`; translation controls use `units: m`.
- `unbounded: true` forbids a `range`; a range without `unbounded` means bounded.
- Automatic kinds are `breathe`, `bob`, `sway`, and `rotate`. They are baked into
  every authored clip, but an explicit generator wins for any joint it animates.
- If `clips` is empty and automatic behaviours exist, one `baseline` clip is
  synthesized with `source: "automatic"`.
- Core clips are required only when `meta.category != "other"` and at least one
  clip is authored.

## Materials

```yaml
materials:
  - {name: hide, texture: granite, params: {scale: 9, seed: 12}, size: 512x512,
     metallic: 0.0, roughness: 0.85}
  - {name: chitin, texture: brushed-steel, params: {seed: 3}, size: 512x512,
     metallic: 0.3, roughness: 0.4}
```

`texture` is a texforge recipe **name**, never a path. beastforge implements no
texture synthesis; the texforge adapter renders the PNG at generation time and
embeds it in the `.glb`. A missing recipe or invalid parameter fails generation
before anything is staged. v1 supports the `baseColor` slot only.

## Medium

`meta.medium` declares where the creature moves: `land` (default), `water`,
`air`, or `space`. The manifest publishes the derived physics profile as
`environment`, so a game runtime reads gravity instead of assuming it:

```json
"environment": {"medium": "water", "gravity": [0, -2.0, 0], "drag": 2.4,
                "locomotion": "swim"}
```

| Medium | Gravity (m/s²) | Drag | Locomotion |
|---|---|---|---|
| `land` | −9.81 | 0 | `gait` |
| `water` | −2.0 | 2.4 | `swim` |
| `air` | −9.81 | 0.35 | `hover` |
| `space` | 0 | 0 | `hover` |

Pair the medium with the generator it implies. `land` + `hover-bob`, or
`water` + `gait`, still generates but warns with
`clip-medium-locomotion-mismatch`. `library/quadruped/reef-courser.yaml` is the
worked `water` example.

## Clips and events

```yaml
clips:
  - {name: idle, generator: breathe, duration: 2.0, loop: true,
     params: {amplitude: 0.04, cycles: 1}}
  - {name: locomotion, generator: gait, duration: 1.0, loop: true,
     params: {stride: 0.35, duty: 0.6, bob: 0.02,
              legs: [front-left-leg, front-right-leg, rear-left-leg, rear-right-leg]}}
  - name: attack
    generator: telegraph-attack
    ticks: 50
    loop: false
    params: {windup: 0.4, strike: 0.15, recovery: 0.35, reach: 1.2}
    events:
      - {name: impact, ticks: 38}
  - {name: hurt, generator: recoil, duration: 0.5, loop: false,
     params: {amplitude: 0.18, decay: 8.0}}
  - {name: death, generator: death-collapse, duration: 1.5, loop: false,
     params: {collapse: 0.9}}
```

- Required core clips: `idle`, `locomotion`, `attack`, `hurt`, `death`. Extra
  clip names are allowed (the shipped fighters add `stance`, `kick`, `heavy`,
  `rod`, and `taunt`). Categories `other` and `prop` do not require the core
  clips.
- Closed generator registry: `breathe`, `gait`, `swim`, `hover-bob`, `recoil`,
  `telegraph-attack`, `strike`, `pose-track`, `death-collapse`.
- Declare exactly one of `duration` (seconds) or `ticks` (integer at 60 Hz).
  `duration = ticks / 60` exactly.
- Events use the same time/ticks rule and must satisfy `0 <= time < duration`.
  The `attack` clip must declare an event named `impact`.
- Clips are baked at 60 Hz at generation time. Loop clips include a closing key
  at `t == duration`. There is no runtime procedural animation in the asset.
- The manifest's `events[]` is the authoritative gameplay timing.

## Sockets, volumes, phases

```yaml
sockets:
  - {name: maw, bone: head, offset: [0, -0.05, -0.6]}

volumes:
  - {name: body-hull, role: hit, center: [0, 0.9, 0], extents: [0.5, 0.45, 1.2]}
  - {name: skull-weak, role: weak-point, center: [0, 1.15, -0.85],
     extents: [0.2, 0.2, 0.25], bone: head}

phases:
  - {name: enraged, threshold: 0.66}
  - {name: desperate, threshold: 0.33}
```

- Sockets may be omitted. Every target must exist.
- At least one `hit` volume is required. `weak-point` and `collision` are
  optional. `bone` makes the volume follow a joint in-engine.
- Phases are required for `category: boss`; thresholds are strictly inside
  `(0, 1)`. Other categories may declare them.

## Composable objects

An optional `object:` block declares the object interface. `origin` is the pivot
for placement and motion; `bounds` is `auto` or `{min, max}`; `subobjects[]` is
the authored, ordered primitive list and must equal the built order
(`surfaces[]`, then resolved `parts[]`, then `boxes[]`).

```yaml
object:
  origin: [0.0, 0.25, 0.0]
  bounds: auto
  subobjects: [bed, side-left, side-right]
```

`instances[]` places whole referenced objects. A pin is exact
(`name@MAJOR.MINOR.PATCH`); no ranges or `latest`.

```yaml
instances:
  - name: wheel-front-left
    object: "wheel@1.0.0"
    attach: {mode: socket, socket: axle-front-left}
    transform: {translation: [0, 0, 0], rotation: [0, 0, 0], scale: [1, 1, 1]}
    overrides: {tyre-radius: 0.34}
    motion:
      - {name: roll, mode: spin, axis: [1, 0, 0], default_rate: 180.0, phase: 0.0}
```

Attachment modes:

| Mode | Meaning | Requires | Forbids |
|------|---------|----------|---------|
| `world` | fixed to the parent as a whole | — | `socket`, `bone` |
| `socket` | follows a declared socket | `socket` | `bone` |
| `bone` | rigidly follows a declared bone | `bone` | `socket` |

Motion modes are `spin` (unbounded), `yaw` (bounded `[-180, 180]`) and
`oscillate` (`amplitude` degrees, `default_rate` Hz). Evaluation is
`angle(t)` on global time; the GLB has no track. Overrides may only reach
declared child `params[]`; type and range are checked.

A spatial child keeps its own root, skeleton, materials and sub-objects and is
never merged into the parent mesh. Its clips and events are never contributed to
the parent manifest.

## Determinism rules

Only declared params, the recipe document, the tool version, and the texforge
version influence output. No wall clock, environment, locale, hostname, or
process state may be read by the build. Noise draws only from seeded streams.
A recipe must not reference files outside itself and the texforge library.

## Rejection summary

| Input | Finding | Exit |
|-------|---------|------|
| Unknown top-level/nested key | `recipe-unknown-field` | 3 |
| Unknown `--set` key | `recipe-unknown-param` + suggestion | 3 |
| Executable YAML tag or key | `recipe-executable-content` | 3 |
| `mode` other than `sweep` | `surface-unsupported-mode` | 3 |
| Missing reserved clip | `clip-missing-core` | 3 |
| Missing `hit` volume or `attack.impact` | `volume-missing-hit` / `clip-missing-core` | 3 |
| Boss without phases | `phase-missing-for-boss` | 3 |
| Fractional ticks / non-positive duration | `clip-fractional-ticks` / `clip-nonpositive-duration` | 3 |
| Dangling socket/event/volume/material | matching `*-missing` / `*-unresolved` | 3 |
| Budget exceeded | `budget-exceeded` | 3 |

### Faces

A face is assembled from closed-solid presets, not painted onto the skull (the
head's cylindrical UV seam runs down the front, so a face map cannot wrap it).
`humanoid-eye` places an eyeball whose forward cap samples the texforge
`eye-iris` texture; `humanoid-brow`, `-nose`, `-mouth`, and `-ear` add the
remaining features on the facial bones. The mouth rides the `jaw` bone, so hit
and death clips can drop it open. See `library/fighters/mountain-grappler.yaml`.

## Fighters and biped anatomy

A `category: fighter` recipe is still an ordinary recipe: same sections, same
gate, same closed solids. What makes it a fighter is a **shared joint
vocabulary** plus the two biped move generators that address it by name.

| Slot | Bones |
|------|-------|
| spine | `hips`, `spine-01`, `spine-02`, `chest` |
| head | `neck`, `head`, `crown`, `jaw` |
| face | `eye-l/r`, `brow-l/r`, `nose`, `mouth`, `ear-l/r` |
| arm | `upper-arm-l/r`, `forearm-l/r`, `hand-l/r` |
| leg | `thigh-l/r`, `shin-l/r`, `foot-l/r` |

`left`/`right` are accepted as aliases of `l`/`r`. The character faces `-Z`, so
+X is its left. Author the rest pose as an **A-pose**: arms hanging with a small
outward rest rotation about Z. Every swing is then a rotation about local X —
shoulder forward, elbow tilts forward, knee bends backward — so one sign
convention drives the whole body.

The arm and leg presets deliberately start their sweep *inside* the torso and
taper out to the limb: the bridge segment is weighted to the limb and lies along
the X axis, so rotating the limb about X leaves the shoulder reliably closed.
That is the trick that makes a shoulder work without a continuous skin.

### `strike`

One committed blow. The curve chambers (`-1`), snaps to full extension (`+1`),
and recovers to guard (`0`).

```yaml
- name: attack
  generator: strike
  ticks: 26
  loop: false
  params: {side: left, kind: punch, windup: 0.14, strike: 0.09,
           recovery: 0.20, reach: 0.9, twist: 0.26}
  events:
    - {name: impact, time: 0.185}
```

`kind: kick` drives `thigh/shin/foot` instead of the arm and leans the torso back
over the planted leg. `impact` marks the frame the limb passes the guard, so put
it inside the `strike` window. The manifest then publishes the two numbers a
fighting game needs: the impact time (startup) and the clip length (from which
recovery follows).

### `pose-track`

Moves authored as inert data — a named pose library interpolated over keyed times.

```yaml
- name: stance
  generator: pose-track
  duration: 2.4
  loop: true
  params:
    poses:
      guard:
        spine-01: [-5, 4, 0]          # degrees, X then Y then Z
        upper-arm-l: [30, 0, -14]
        forearm-l: [86, 0, 0]
      guard-low:
        spine-01: [-7, 5, 0]
    keys:
      - {at: 0.0, pose: guard}
      - {at: 1.2, pose: guard-low}
      - {at: 2.4, pose: guard}
```

- Pose values are **deltas from rest**, in degrees, composed X→Y→Z.
- A bone can also take `{rot: [...], loc: [...]}`; `loc` is metres.
- Every bone named anywhere in the library is animated for the whole clip, so a
  pose that omits a joint returns it to rest rather than freezing the last value.
- Keys must be non-decreasing in time.
- `clip-pose-bone-missing` catches a misspelled joint; it is an error, never a
  silent no-op.

Poses are portable between fighters because the joint names are shared: the guard
in the pilgrim's recipe animates the grappler unchanged.

### Rigid parts have one axis

A `rigid-part` is a capped capsule whose **axis** is the bone's local Y and whose
length is `2 * radius`. `squash` and `scale` only multiply the *radial* offsets,
so they cannot shorten a rigid part.

- A belt, band, or cuff must be a short **swept** part between two closely spaced
  bones — see `humanoid-belt` (`@top` → `@low`) and `cloth-strip`.
- A rigid shape that is not a capsule (a winglet, fin, blade, or plate) is an
  **extruded** surface, not a squashed capsule. Squashing a circle only ever
  produces an ellipsoid; an outline produces the silhouette you drew.
- Offsets are in world axes. A vertical part is widened by `squash-x`/`squash-z`;
  a forward-pointing foot (bone rotated -90° about X) is widened by
  `squash-x` and flattened by `squash-y`.

### The shipped cast

| Recipe | Silhouette | What it proves |
|--------|------------|----------------|
| `bare-knuckle-pilgrim` | lean, bare-chested, wrapped fists | the baseline body |
| `mountain-grappler` | short, wide, heavy singlet | proportion extremes on the same rig |
| `horn-kin-brute` | horns, hooves, tail | beast parts on a biped skeleton |
| `wooden-crate` | 25-board street crate | `prop`, `boxes[]`, primitives as debris |
| `riot-rod` | taped rebar with a striking head | a carried, hand-attachable prop |

```bash
uv run beastforge render horn-kin-brute -o dist/fighters
uv run beastforge render wooden-crate -o dist/props
uv run beastforge showroom --sheet docs/roster.png
```
