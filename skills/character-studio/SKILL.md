---
name: character-studio
description: Design, edit, preview, and export humanoid fighters in beastforge with semantic sliders instead of hand-editing bones. Use when asked to create or customize a player character / fighter / wrestler / brawler (body proportions, face, hair, skin and cloth colours), to drive the character studio via its CLI, HTTP API, or MCP server, or to turn a slider brief into a deterministic fighter recipe and GLB. Triggers include "character editor", "character creator", "make a fighter", "sliders", "hair length", "build", "skin tone", "design the cast".
---

# beastforge character studio

A fighter is a beastforge recipe. The studio lets you author one with a small
document of semantic sliders and compiles it into that recipe deterministically.
Never hand-edit `library/characters/<name>.yaml` — it is generated.

## Pick the surface

| Situation | Use |
|-----------|-----|
| Scripted or one-shot authoring | `beastforge character …` |
| A human wants to see the model while tuning | `beastforge character studio` |
| An MCP client drives the work | `beastforge-mcp` |
| A remote tool needs JSON | the studio HTTP API |

## Workflow

1. **Discover.** `beastforge character bases --json`, then
   `beastforge character schema --base <base> --json`. Read the slider ids,
   ranges, option values, and the palette roles that base actually supports.
2. **Create.** Pass only the sliders you want to change; neutral values are
   omitted. Name is a lowercase slug.
3. **Preview.** `beastforge character preview <name> -o <dir> --json` returns
   `glb`, `manifest`, `stats`, and warnings. Inspect the manifest for the
   gameplay contract (clips, events, sockets, volumes), not the generator source.
4. **Iterate.** `character update <name> --set <slider>=<value>`; previews are
   cached by recipe digest, so a repeat is fast.
5. **Export.** `character export <name> -o <dir>` renders the package, or hand
   `library/characters/<name>.yaml` to the existing `render`/bake flow.

## Rules

- **Closed vocabulary.** Unknown slider ids, option values, and out-of-range
  numbers are errors (exit 3 / HTTP 422 / MCP `isError`). Fix the exact path; do
  not invent ids.
- **Neutral is exact.** A document with no overrides compiles to the base recipe
  unchanged. If you want the base, send nothing.
- **Warnings are real.** `character-slider-unsupported` means the base does not
  expose that part; `character-slider-clamped` means a preset hard limit won;
  `character-palette-unsupported` means the texture has no colour knob;
  `character-palette-unknown` means the role matches no material.
- **Hair.** `hair_style: long` adds the hair fall; `hair_length` scales it.
  `shaved` removes hair parts. `inherit` keeps the base.
- **Colour.** Palette values are `#rrggbb`. Roles are semantic (`skin`, `face`,
  `hair`, `eye`, `lip`, `cloth`, `leather`, `horn`), never material filenames.
- **Determinism.** Same document + base + tool version → same recipe digest and
  byte-identical GLB. Do not introduce randomness outside the seed.

## Verification before claiming success

```bash
beastforge character get <name> --json          # effective values
beastforge validate <name> --json               # gate passes
beastforge character preview <name> --json      # package renders
```

If a preview fails validation, read `findings[]` (HTTP) or the tool error text
(MCP) and adjust the document; do not edit the compiled recipe.

## Files and paths

```text
characters/<name>.character.yaml     # source, safe to edit
library/characters/<name>.yaml       # generated recipe
```

The base must be an authored fighter under `library/fighters/`; a compiled
character cannot be a base. Full contract: `docs/character-studio.md`.
