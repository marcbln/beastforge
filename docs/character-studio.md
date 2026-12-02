# Character studio

The character studio turns a small document of **semantic sliders** into a full
beastforge fighter recipe. It is built for the humans and AI agents who author
the playable cast: you describe *what you want* ("taller, heavier, long hair,
warmer skin"), the compiler derives the bones, part overrides, and material
parameters, and the normal render pipeline produces the GLB and manifest.

Three surfaces share one contract:

| Surface | Use |
|---------|-----|
| CLI (`beastforge character …`) | scripted authoring, CI, agents |
| Loopback HTTP API (`beastforge character studio`) | the visual editor and remote agents |
| MCP server (`beastforge-mcp`) | MCP-capable agents |

Nothing is hidden in the editor: every slider is in a closed catalog, every
compile is a pure function, and every preview runs the same validation gate as
`beastforge render`.

## The two files

A character is two files with one direction of truth:

```text
characters/<name>.character.yaml          # you edit this (tiny)
library/characters/<name>.yaml            # generated (a normal recipe)
```

The source document is the authoring contract:

```yaml
schema_version: "1"
name: rain-market-brawler
description: "Lean southpaw with a rope-wrapped fist and a long braid."
base: bare-knuckle-pilgrim
version: "1.0.0"
sliders:
  height: 1.04
  build: 1.12
  shoulders: 1.08
  nose_width: 1.2
options:
  hair_style: long
palette:
  skin: "#8d5a3b"
  cloth: "#2f3b46"
```

`tags` is optional and adds lowercase catalog tags (the compiled recipe already
inherits the base's tags and adds `character`).

The compiled file is an ordinary beastforge recipe, so `render`, `validate`,
`showroom`, `view`, `beastforge list`, and the game's `bake-fighters.sh` discover
it with no special casing. Re-running `compile` is idempotent.

The repository ships `rain-market-brawler` as a worked example:
`characters/rain-market-brawler.character.yaml` is the editable source and
`library/characters/rain-market-brawler.yaml` is its generated recipe.

A base must be an **authored fighter** (`meta.category: fighter`, no `character`
tag). A compiled character cannot be a base for another character.

## Sliders

Every slider except `hair_length` is a multiplier whose neutral value is `1.0`.
A document with no `sliders`, `options`, or `palette` compiles to the base recipe
with only its meta identity changed. That is the property that lets the editor
start from a hand-tuned fighter instead of a synthetic mannequin.

| Group | Slider | Neutral | Range | Effect |
|-------|--------|---------|-------|--------|
| proportions | `height` | 1.0 | 0.85–1.15 | Body height; feet stay planted |
| proportions | `arm_length` | 1.0 | 0.85–1.20 | Upper arm and forearm |
| proportions | `leg_length` | 1.0 | 0.85–1.20 | Thigh and shin |
| proportions | `neck_length` | 1.0 | 0.80–1.30 | Chest-to-skull column |
| proportions | `head_size` | 1.0 | 0.80–1.25 | Skull and every face feature |
| proportions | `shoulders` | 1.0 | 0.75–1.35 | Clavicle and shoulder joints |
| proportions | `hips` | 1.0 | 0.75–1.35 | Hip joints |
| proportions | `hand_size` | 1.0 | 0.70–1.50 | Fist mass |
| proportions | `foot_size` | 1.0 | 0.70–1.50 | Foot length and width |
| build | `build` | 1.0 | 0.75–1.30 | Limb and neck thickness |
| build | `chest` | 1.0 | 0.75–1.35 | Torso width |
| build | `belly` | 1.0 | 0.75–1.35 | Torso depth |
| face | `eye_size` | 1.0 | 0.60–1.50 | Eyeball radius |
| face | `eye_spacing` | 1.0 | 0.80–1.25 | Eye and brow spacing |
| face | `brow_size` | 1.0 | 0.60–1.50 | Brow ridge |
| face | `nose_size` | 1.0 | 0.60–1.60 | Nose projection |
| face | `nose_width` | 1.0 | 0.60–1.60 | Nose width |
| face | `mouth_size` | 1.0 | 0.60–1.50 | Lip mass and width |
| face | `ear_size` | 1.0 | 0.60–1.60 | Ear radius |
| face | `jaw_width` | 1.0 | 0.70–1.40 | Face width |
| hair | `hair_volume` | 1.0 | 0.50–1.60 | Hair mass and fall thickness |
| hair | `hair_length` | 0.55 | 0.0–1.0 | Length of the hair fall |

`options.hair_style` is the one enum: `inherit` (keep the base), `shaved`,
`crop`, `mass`, `topknot`, or `long`. `long` adds `hair-02`/`hair-03` bones and
the `humanoid-hair-tail` preset; `hair_length` scales that fall.

`palette` maps a role to `#rrggbb`. Roles are resolved from material names:
`skin`, `face`, `hair`, `eye`, `lip`, `cloth`, `leather`, `horn`. Each texture
has its own colour parameters, so the compiler patches only declared keys:

| Texture | Patched parameters |
|---------|--------------------|
| `clouds` | `sky-color`, `cloud-color`, `shadow-color` |
| `skin-face` | `skin-color`, `shadow-color` |
| `hair` | `root-color`, `tip-color` |
| `eye-iris` | `iris-color` |
| `denim` | `indigo`, `highlight` |
| `leather` | `base-color`, `crease-color` |
| `marble-veined` | `body-color`, `vein-color` |

A role with no matching material, or a texture with no colour knobs, produces a
**warning**, never a silent no-op. Run `beastforge character schema --json` for
the roles a specific base can actually recolour.

## CLI

```bash
beastforge character bases
beastforge character schema --json
beastforge character create rain-market-brawler \
  --base bare-knuckle-pilgrim \
  --set height=1.04 --set build=1.12 \
  --palette skin=#8d5a3b --palette cloth=#2f3b46 \
  --option hair_style=long --set hair_length=0.8 \
  --description "Lean southpaw with a long braid."
beastforge character preview rain-market-brawler -o /tmp/preview
beastforge character export rain-market-brawler -o dist
beastforge character update rain-market-brawler --set belly=1.15
beastforge character compile rain-market-brawler
beastforge character list --json
beastforge character get rain-market-brawler --json
beastforge character delete rain-market-brawler
```

`create` refuses to overwrite without `--force`. `delete` confirms unless
`--force` or `-n` is passed; in a non-interactive shell it refuses without one.
`--dry-run` compiles and reports but writes nothing. Exit codes follow the
project contract: `0` success, `1` IO/exists, `2` usage, `3` invalid document,
`4` not found.

## HTTP API

`beastforge character studio` binds `127.0.0.1` and opens the editor. The API is
the same one the page uses, so an agent can drive it directly.

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/api/schema` | Slider catalog, options, palette roles, bases |
| `GET` | `/api/bases` | Authored fighters usable as a base |
| `GET` | `/api/characters` | Saved characters |
| `GET` | `/api/characters/<name>` | Document plus effective values |
| `POST` | `/api/characters` | Create (`{ "character": {…} }`) |
| `PUT` | `/api/characters/<name>` | Replace; body name must match |
| `DELETE` | `/api/characters/<name>` | Delete source and compiled recipe |
| `POST` | `/api/compile` | Compile, return the recipe document |
| `POST` | `/api/preview` | Compile and render; cached by recipe digest |
| `GET` | `/api/preview/<key>/model.glb` | Preview GLB |
| `GET` | `/api/preview/<key>/manifest.json` | Preview manifest |
| `GET` | `/api/preview/<key>/recipe.yaml` | Compiled recipe text |

`POST /api/preview` accepts a saved name or an unsaved draft:

```bash
curl -sS http://127.0.0.1:8765/api/preview \
  -H 'Content-Type: application/json' \
  -d '{"character":{"name":"draft","base":"mountain-grappler",
       "sliders":{"build":1.15},"options":{"hair_style":"topknot"}}}'
```

The response carries `urls`, `recipe_sha256`, and measured `stats` (vertices,
triangles, bones, clips, parts, materials, bounds). Errors use the same document
as the CLI and add `findings[]` for a rejected document. Request bodies are
capped at 1 MiB; the server sends a restrictive CSP and security headers on
every response. Mutating requests with a foreign `Origin` are rejected with
`403 forbidden-origin`.

The API is versioned with the character document's `schema_version` (`1`):
additive fields keep the version, a breaking reshape bumps it. Lists are small
and unpaginated; the whole character library is returned. Preview assets are
immutable and cacheable, everything else is `no-store`.

Previews are content-addressed by `(name, recipe digest)`. Rendered textures are
cached separately by their exact material, so a shape change reuses every
unchanged texture and lands in roughly a second on a warm cache.

## MCP

`beastforge-mcp` speaks newline-delimited JSON-RPC 2.0 over stdio (the MCP stdio
transport). Point an MCP client at it:

```json
{
  "mcpServers": {
    "beastforge-character": {
      "command": "beastforge-mcp",
      "env": { "BEASTFORGE_LIBRARY": "/path/to/beastforge/library" }
    }
  }
}
```

Tools:

- `character_schema` — catalog plus per-base palette support.
- `character_bases`, `character_list`, `character_get`
- `character_create`, `character_update`, `character_delete`
- `character_preview` — saved name or unsaved `character`; returns file paths
- `character_export` — render into a distribution directory

Tool failures are returned in-band (`isError: true`) with the finding list, so an
agent can self-correct without parsing protocol errors.

## Use it in the game

Belt Riot bakes fighter recipes into its single `index.html`. A compiled
character is a normal recipe, so the existing bake script can wear it in an
existing roster slot:

```bash
cd ../belt-riot
./scripts/bake-fighters.sh --slot bare-knuckle-pilgrim=rain-market-brawler
```

The slot keeps its stats and moveset; the body, face, hair, and colours come
from the character. The game file is restored after a test bake, so this is an
explicit publishing step, not a side effect.

## Determinism and validation

Compilation is a pure function of the character document, the base recipe, and
the pinned preset documents. The same inputs produce the same recipe digest and,
therefore, byte-identical GLB output across machines. `render` and the preview
run the same gate; a character that the gate would reject never produces a
package.

Warnings do not block a build. They signal that a slider had no effect on this
base (`character-slider-unsupported`), that a value hit a preset's hard limit
(`character-slider-clamped`), that a palette role cannot be recoloured
(`character-palette-unsupported`), or that a role matches no material
(`character-palette-unknown`).

## Limitations

- Characters derive from a fighter base. They can change proportions, face,
  hair, and colour, but not the rig vocabulary, clip set, sockets, or volumes.
- `hair_length` only affects the `long` style; other styles have no fall.
- Texture colours are constrained to the parameters the texforge recipe
  declares. A texture with no colour knob is reported, not force-patched.
- The studio is an authoring tool. Player-facing runtime morphing is out of
  scope; the compiled recipe is the deliverable.
