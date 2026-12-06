# beastforge

**Browse the live creature gallery: <https://marcbln.github.io/beastforge/>**

**Offline, deterministic procedural 3D creature generator.** beastforge turns a
declarative YAML recipe into an animated, skinned glTF 2.0 package (`.glb`) plus
a sidecar gameplay manifest (`*.manifest.json`). It is built for AI coding agents
and developers: discover creatures from an in-repo library, render with `--set`
overrides, validate and self-correct through a stable `--json` finding list, and
accept visual changes only explicitly.

The primary contract is in [specs/001-procedural-creature-generator/](specs/001-procedural-creature-generator/):
one standard asset, one manifest, byte-identical output for the same recipe,
parameters, and tool version.

The library ships two creature leagues on one rig grammar: **beasts** and
**fighters**, plus a small **prop** league for static objects. A
fighter is a biped recipe (`category: fighter`) that uses the shared joint
vocabulary, so the closed move generators (`strike`, `pose-track`) address its
limbs by name and any fighter can share another's poses. Three base fighters ship
as a vertical slice of that space: a lean bare-chested striker, a heavy singlet
wrestler, and a horned, hooved brute built from beast parts. A fourth recipe,
`rain-market-brawler`, is a worked example of the character studio deriving a
fighter from a base.

**Props** are a third kind of asset: a `category: prop` recipe with a one-bone
skeleton and a `boxes[]` list of closed box primitives. `wooden-crate` (25
separate boards) and `riot-rod` (a gaffed rebar rod) ship as working examples.
Each box is its own glTF primitive, so a game can break a crate into the actual
planks instead of faking debris.

Every generated part is a **closed solid** (watertight, manifold, outward-wound,
no degenerate faces). Backface culling stays on; no two-sided material is ever
emitted. Reusable, anatomy-neutral parts live in an immutable, versioned preset
library under `library/parts/`, and recipes may assemble them with `parts[]`,
`@slot` bindings, control contracts, and automatic motion. See
[specs/003-closed-part-library/](specs/003-closed-part-library/).

**Character studio.** Fighters can also be authored with semantic sliders instead
of hand-editing bones and part overrides. A tiny
`characters/<name>.character.yaml` document (height, build, face, hair, palette)
compiles deterministically into a normal fighter recipe under
`library/characters/`, so render, validate, the viewer, and the game bake script
keep working unchanged. The same contract is exposed as a CLI, a loopback HTTP
API with a visual editor, and an MCP server for agents. See
[docs/character-studio.md](docs/character-studio.md).

## Prerequisites

- Python 3.12+ (3.12 is the target)
- [`uv`](https://docs.astral.sh/uv/)
- The sibling [`texforge`](../texforge) checkout for texture recipes
  (`BEASTFORGE_TEXFORGE_LIBRARY` defaults to `../texforge/library`)

No network access is needed at runtime.

## Install

```bash
uv sync --all-groups
uv run beastforge --version
```

## Quick start

```bash
# Discover the library
uv run beastforge list
uv run beastforge list --category boss --json

# Inspect declared parameters without generating
uv run beastforge params ridge-stalker

# Discover reusable part presets
uv run beastforge parts
uv run beastforge parts organic-leg --json

# Generate one creature package
uv run beastforge render ridge-stalker -o /tmp/creatures

# Generate the destructible crate and the riot rod props
uv run beastforge render wooden-crate -o /tmp/props
uv run beastforge render riot-rod -o /tmp/props

# Validate the whole shipped library
uv run beastforge validate

# Compare rendered frames with the approved showroom references
uv run beastforge showroom

# Render the fighter cast into one labelled contact sheet
uv run beastforge showroom --sheet docs/roster.png

# Browse the library in the browser (assets generated on demand)
uv run beastforge view

# List only props
uv run beastforge list --category prop

# Design a fighter with sliders, then compile or render it
uv run beastforge character create my-brawler --base bare-knuckle-pilgrim \
  --set height=1.04 --set build=1.12 --option hair_style=long
uv run beastforge character preview my-brawler -o /tmp/characters

# Open the character editor and its JSON API
uv run beastforge character studio

# Build the publishable static bundle
uv run beastforge view --export site --force --no-browser

# Compose an object from versioned library objects
uv run beastforge validate cart
uv run beastforge render cart -o /tmp/objects
uv run beastforge objects show cart
uv run beastforge objects list --status active

# Publish and verify the catalog and a package
uv run beastforge catalog build
uv run beastforge catalog verify
uv run beastforge objects package wooden-crate@1.1.0 -o /tmp/packages
```

Generated outputs are a pair:

```text
/tmp/creatures/ridge-stalker.glb
/tmp/creatures/ridge-stalker.manifest.json
```

The `.glb` embeds the rendered texforge texture set; no loose texture files are
written. `render` runs the full validation gate before it commits the pair and
refuses to overwrite existing outputs unless `--force` is passed.

## Composable objects

Objects can be composed from other objects without a second generator:

- `parts[]` is the **structural** axis: a preset bound to bones, merged into the
  parent skin.
- `instances[]` is the **spatial** axis: `{name, object: "name@x.y.z", attach,
  transform, overrides, motion}`. Each child keeps its own root, skeleton, mesh
  and materials and becomes its own GLB node subtree. It never contributes clips
  or events.
- `library/objects/<name>/<version>.yaml` stores immutable object versions;
  legacy `library/<category>/<name>.yaml` files keep working until adopted.
- The `object:` block declares `origin`, `up`, `forward`, `unit`, `bounds` and the
  ordered `subobjects[]` primitive list. `beastforge objects adopt NAME` drafts a
  reviewable block for a legacy recipe.
- `instances[].motion[]` declares `spin`, `yaw` or `oscillate`. It is published as
  a global-time control channel in manifest 1.3; the GLB carries no track, so a
  runtime can change the rate without re-baking.
- `beastforge catalog build` writes the committed `library/catalog.json` with each
  object's `sha256(model.glb)` fingerprint. `catalog verify` is the CI drift gate.
- `beastforge objects package NAME@VERSION` writes the six-file package
  (`recipe.yaml`, `model.glb`, `manifest.json`, `thumbnail.png`, `LICENCE`,
  `provenance.json`) plus a deterministic `ZIP_STORED` archive.


## Configuration

Resolution order: explicit flag → environment → project `.beastforge.toml` in
the working directory (or an ancestor) → user
`$XDG_CONFIG_HOME/beastforge/config.toml` → built-in default.

See [docs/environment-variables.md](docs/environment-variables.md) for the full
table.

## Development

```bash
uv run pytest                 # unit, contract, integration, defect, consumer tests
uv run pytest -m slow         # determinism loop and full render comparisons
uv run pytest -m viewer       # opt-in browser smoke (needs BEASTFORGE_VIEWER_SMOKE=1)
uv run ruff check src tests
uv run mypy src
```

See [docs/development.md](docs/development.md) for setup, golden and showroom
workflows, and release steps. Architecture is in
[docs/architecture.md](docs/architecture.md); the machine surface is documented
in [docs/api.md](docs/api.md); recipe authoring is in
[docs/recipes.md](docs/recipes.md); the character editor and its API are in
[docs/character-studio.md](docs/character-studio.md); the approved frames are
browsable in the [showroom gallery](docs/showroom-gallery.md).

## License

MIT.
