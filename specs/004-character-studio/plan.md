# Implementation Plan: Character Studio

**Branch**: `004-character-studio` | **Spec**: [spec.md](spec.md)

## Approach

Keep the generator untouched and add a pure projection layer above it:

```text
characters/<name>.character.yaml
        │  CharacterDocument (pydantic, closed)
        ▼
beastforge.character.compile  ──►  Recipe + document (a normal fighter recipe)
        │                              │
        ├── write_recipe ─────────────► library/characters/<name>.yaml
        └── render (unchanged) ───────► <name>.glb + <name>.manifest.json
```

Three surfaces call the same functions: the `beastforge character` CLI, the
loopback studio server, and the MCP stdio server. No surface owns logic.

## Key decisions

- **Identity projection.** Sliders are multipliers with a neutral value of
  `1.0`. Applying a neutral document returns the base document unchanged, so the
  editor can start from a hand-tuned fighter and the tests can assert exactness.
- **Skeleton-first proportions.** Limb length and height scale bone rest
  translations; parts are generated from those bones, so geometry follows. The
  rig is re-grounded against the base recipe's lowest foot rather than absolute
  zero, preserving the base stance.
- **Effective overrides.** Shape changes multiply the *effective* value (recipe
  override or preset default) and clamp to the preset's declared range, emitting
  a warning when a hard limit wins.
- **Colour by texture contract.** Palette roles map to material roles; each
  texture has a closed table of colour parameters. Unsupported targets warn.
- **Content-addressed previews.** Keyed by `(name, recipe digest)`. Rendered
  textures are cached separately by the canonical material document, so a shape
  change reuses every unchanged texture.
- **In-repo compiled recipes.** Writing to `library/characters/` means every
  existing surface (list, validate, render, showroom, viewer, the game bake
  script) works with no special case.
- **Dependency-free MCP.** The needed protocol subset is small; a stdlib
  implementation avoids a new dependency and matches the offline ethos.

## File layout

```text
src/beastforge/character/
  catalog.py        closed sliders, options, palette roles
  model.py          CharacterDocument
  palette.py        role resolution + texture-aware patching
  compile.py        pure document + base → recipe
  store.py          characters/ + library/characters/ IO
  preview.py        compile+render cache
  texture_cache.py  per-material PNG cache
  studio.py         loopback HTTP server + JSON API
  static/           buildless editor (index.html, styles.css, app.js, favicon)
src/beastforge/cli/character.py
src/beastforge/mcp/server.py
library/parts/humanoid-hair-tail/1.0.0.yaml
```

## Additive core changes

- `render(..., label=None, texture_provider=None, registry=None,
  texforge_library=None)` — all optional; defaults preserve the previous path.
- `run_gate(..., registry=None, texforge_library=None)` — allows a caller to
  reuse already-scanned libraries. This removes two full YAML library scans per
  preview.
- New `character` finding-code group.

## Testing

- Unit: catalog shape, palette mapping, identity, determinism, every slider
  family, hair geometry, error codes.
- Integration: full CLI lifecycle and exit codes; studio routes, guards, and a
  real render; MCP handshake, discovery, round trip, in-band errors.
- Regression: the existing suite (golden, determinism, showroom) must pass
  unchanged.

## Risks

- **Bone scaling vs. clip semantics.** `strike` reach is a small root offset and
  is unaffected by limb length; gameplay timing comes from manifest events, so a
  rescaled fighter keeps valid frame data.
- **Texture palette coverage.** Only the seven textures used by the fighter bases
  have colour tables; anything else warns rather than guessing parameter names.
- **Preview latency.** A cold render still costs textures; the studio shows a
  veil and caches aggressively.
