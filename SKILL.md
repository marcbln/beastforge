# beastforge agent guide

beastforge turns a declarative YAML recipe into an animated, skinned glTF 2.0
package plus a sidecar gameplay manifest. It is offline, deterministic, and
agent-first: every command has a stable `--json` surface and a documented exit
code.

**Use this skill when** you need to discover, render, remix, validate, or
regression-check a procedural 3D creature, design a humanoid fighter with
semantic sliders, or build a static prop from closed box primitives.

## Discover

```bash
beastforge list
beastforge list --json
beastforge list --category boss --json
beastforge params ridge-stalker --json
beastforge parts --json
beastforge parts organic-leg --version 1.0.0 --json
```

`beastforge parts` is the read-only discovery surface for the immutable preset
library (`library/parts/<name>/<version>.yaml`). It lists parameters, controls,
and automatic behaviours; it never generates geometry.

`beastforge list --category prop` finds static props. Props use a one-bone
skeleton and a `boxes[]` list of closed boxes, not swept anatomy:
`library/props/wooden-crate.yaml` (25 boards) and `library/props/riot-rod.yaml`
are the shipped examples. Every box is its own glTF primitive, so a runtime can
detach a crate's boards as debris; keep box order stable.

`--json` writes only the machine document to stdout. Progress, warnings, and
errors go to stderr. Exit codes: `0` success, `1` IO, `2` usage, `3` invalid
input/gate failure, `4` not found.

## Render

```bash
beastforge render ridge-stalker -o /tmp/creatures
beastforge render ridge-stalker --set body-length=3.1 --json
beastforge render ridge-stalker --dry-run --json
```

The output pair is `<out>/<name>.glb` and `<out>/<name>.manifest.json`. The GLB
embeds texforge-rendered textures. Re-running without `--force` exits `1` with
`output-exists`; nothing is overwritten. Generation stages in a temp directory
and commits both files atomically, so an interruption leaves no partial pair.

Reproducibility: the same recipe, resolved parameters, and tool version produce
byte-identical files on any machine, directory, locale, or clock.

## Browse and export

```bash
beastforge view                                   # loopback gallery, browsers open
beastforge view --no-browser --port 8765          # headless / fixed port
beastforge view --cache-dir /tmp/beastforge-view  # disposable asset cache
beastforge view --export site --force --no-browser # static bundle for Pages
```

The viewer is read-only: it never re-derives gameplay facts, regenerates
geometry, or applies `--set`. `catalog.json` v1.0 lists every loadable recipe
with relative `creatures/<name>/<recipeSha256>/...` URLs; the sidecar manifest
remains authoritative. Generation is lazy and content-addressed, so a recipe
change produces a new URL and stale requests return HTTP `409 stale-asset`.
`--json` emits one `ServeReport`/`ExportReport`; progress and warnings go to
stderr.

## Use presets

Presets are immutable, anatomy-neutral parts. A recipe may replace a
hand-authored surface with a pinned instance without moving its name or gameplay
references:

```yaml
parts:
  - name: front-left-leg
    preset: organic-leg
    preset_version: "1.0.0"
    bind: {upper: upper-fl, lower: lower-fl, foot: foot-fl}
    overrides: {radius-end: 0.045}
    material: hide
```

- `bind` covers every `@slot`; extras and missing slots are errors.
- Overrides use the closed canonical vocabulary and never replace nested objects
  wholesale.
- Preset versions are immutable: change a preset by adding a new version file.
- Controls publish `parts[].controls[]` with a unique `part/control` address.
- `breathe`/`bob`/`sway`/`rotate` bake into every clip; explicit clip motion
  wins on the same joint. With no authored clips, one `baseline` clip is
  synthesized with `source: "automatic"`.
- Every generated part must pass the closure gate: open, non-manifold, mis-wound,
  or degenerate geometry fails validation. Never disable culling or emit a
  two-sided material as a workaround.

## Design a fighter with sliders

A character is a small document plus a generated recipe. Prefer sliders over
hand-editing bones; the compiler re-grounds the feet, scales limbs coherently,
and keeps every part attached.

```bash
beastforge character bases --json
beastforge character schema --base bare-knuckle-pilgrim --json
beastforge character create rain-market-brawler --base bare-knuckle-pilgrim \
  --set height=1.04 --set build=1.12 --set shoulders=1.08 \
  --option hair_style=long --set hair_length=0.8 \
  --palette skin=#8d5a3b --palette cloth=#2f3b46 --json
beastforge character preview rain-market-brawler -o /tmp/fighters --json
beastforge character update rain-market-brawler --set belly=1.15 --json
beastforge character compile rain-market-brawler --json
```

- Every slider is a multiplier with a neutral value of `1.0`; only the values you
  change appear in `sliders`. An empty document is an identity projection.
- `options.hair_style` is `inherit|shaved|crop|mass|topknot|long`; `long` adds a
  hair fall whose length is `hair_length`.
- `palette` roles are `skin|face|hair|eye|lip|cloth|leather|horn`; ask
  `character schema --base X` for the roles that base can recolour.
- `character-palette-unsupported`, `character-slider-clamped`, and
  `character-slider-unsupported` are warnings: the build succeeded, but the
  slider had no effect or hit a hard limit.
- The compiled recipe lives at `library/characters/<name>.yaml`; render it like
  any other creature, or run `beastforge character export <name> -o <dir>`.

For visual editing, `beastforge character studio` serves a loopback editor and a
JSON API. For MCP clients, run `beastforge-mcp`; it exposes `character_schema`,
`character_create`, `character_preview`, and the rest of the same surface. See
[docs/character-studio.md](docs/character-studio.md) and the focused
[character-studio skill](skills/character-studio/SKILL.md).

## Read the manifest

The manifest is the gameplay contract. Never read generator source to answer
gameplay questions.

```bash
jq -r '.clips[] | select(.name=="attack") | "\(.name) \(.duration)s"' package.manifest.json
jq -r '.events[] | select(.clip=="attack") | "\(.name) at \(.time)s"' package.manifest.json
jq -r '.sockets[] | select(.name=="maw") | "\(.target) + \(.offset)"' package.manifest.json
```

- `schemaVersion` is `MAJOR.MINOR`: same major = read and ignore unknown fields;
  different major = fail with `manifest-schema-unsupported`.
- `events[]` is the authoritative timing source.
- Manifest 1.1 adds optional `parts[]`, `parts[].controls[]`, and
  `clips[].source` (`authored` or `automatic`); 1.0 documents remain readable.
- `playback.eventTimeScaling` is `"proportional"`: changing playback rate scales
  event times by the same factor.
- Units are metres, Y-up, forward −Z. `suggestedScale` is a uniform hint.

## Validate and self-correct

```bash
beastforge validate --json
beastforge validate ridge-stalker --json
```

Each finding has `code`, `severity`, `location {recipe, path}`, `message`,
`expected`, `actual`, `remedy`, and often a `suggestion`. Branch on the code and
fix the exact path. Common fixes:

| Code | Fix |
|------|-----|
| `recipe-unknown-param` | Use the `suggestion`, or declare the param |
| `recipe-unknown-field` | Remove the unknown key |
| `skeleton-*` | Fix the bone hierarchy/transform named in `location.path` |
| `clip-missing-core` | Add `idle`, `locomotion`, `attack`, `hurt`, `death` |
| `clip-event-out-of-range` | Move the event inside the clip duration |
| `volume-missing-hit` | Add a `role: hit` volume |
| `material-unresolved` | Reference a texforge recipe by name |
| `surface-unsupported-mode` | Use `mode: sweep` (tubes) or `mode: extrude` + `kind: extruded-solid` (shaped solids) |
| `surface-self-intersection` | Keep outline rings nested and non-crossing, or reduce extrusion-axis curvature |
| `box-bone-missing` / `box-size-invalid` | Fix the box's bone or positive size |
| `box-material-unresolved` | Declare the box material in `materials[]` |
| `budget-exceeded` | Reduce geometry or raise a budget deliberately |

Validation is a gate: `render` runs the same gate before it commits. A package
cannot be produced that the gate would reject.

## Remix

1. Copy `library/<category>/<name>.yaml` to a new file.
2. Rename `meta.name` to the new file stem.
3. Bump `meta.version`.
4. Adjust params, skeleton, surfaces, clips, and hooks.
5. `beastforge validate <new-name>`, then render.

Recipes are inert data: no Python, no shell, no imports. Materials reference
texforge recipes by name. The skeleton is declared before surfaces; surfaces
bind to bone names.

## Regression-check

```bash
beastforge showroom
beastforge showroom ridge-stalker
beastforge showroom --accept      # explicit reference update only
beastforge showroom --sheet docs/roster.png   # labelled contact sheet
```

The showroom renders fixed-camera turntable frames plus an extreme-bend pose,
compares them under a documented perceptual tolerance, and emits a structural
summary. A visual change is accepted only by an explicit `--accept`.

## Compose and publish objects

```bash
# Validate and render a composed object
beastforge validate cart
beastforge render cart -o /tmp/objects

# Inspect the interface and the spatial children
beastforge objects show cart --json
beastforge objects list --status active

# Publish the catalog and a package
beastforge catalog build
beastforge catalog verify
beastforge objects package wooden-crate@1.1.0 -o /tmp/packages
```

Use `instances[]` for whole objects that keep their own root, mesh and skin; use
`parts[]` for presets that deform with the parent. A child is never merged and
never contributes clips or events. `instances[].motion[]` is a global-time control
channel in manifest 1.3, not baked animation. Legacy recipes warn
(`object-interface-undeclared`) until `objects adopt NAME` is reviewed and
committed; `validate --strict` promotes that warning to an error.

## Contribute

- Add a recipe under `library/<category>/<name>.yaml`.
- Run `beastforge validate <name>`, `pytest`, `ruff check src tests`,
  `mypy src`.
- Update `docs/`, `CHANGELOG.md`, and the spec index in `specs/README.md` when
  behavior changes.
- Golden hashes and showroom references change only for intended output changes;
  explain why in the change.

Read more: [README.md](README.md), [docs/recipes.md](docs/recipes.md),
[docs/api.md](docs/api.md), [docs/showroom.md](docs/showroom.md).
