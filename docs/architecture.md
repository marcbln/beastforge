# Architecture

beastforge is a single Python CLI package with a hard boundary between a **pure
build core** and **adapters** that touch the filesystem, environment, or
texforge. The four accepted ADRs are the design law:

- [ADR 261114-1](../../_ai/technical_decisions/ADR__261114-1__gltf-manifest-contract.md):
  glTF 2.0 plus a sidecar manifest.
- [ADR 261114-2](../../_ai/technical_decisions/ADR__261114-2__offline-deterministic-generator.md):
  offline, deterministic, texforge-shaped CLI.
- [ADR 261114-3](../../_ai/technical_decisions/ADR__261114-3__construction-bound-skinning.md):
  skin weights fall out of surface construction.
- [ADR 261114-4](../../_ai/technical_decisions/ADR__261114-4__baked-joint-clips-and-event-frames.md):
  clips are baked at 60 Hz; manifest events are authoritative.

## Goals and boundaries

- One generation produces one `.glb` and one `.manifest.json`, committed as an
  atomic pair.
- Output bytes depend only on the recipe, the resolved parameters, and the tool
  version. No wall clock, locale, hostname, environment ordering, or unseeded
  randomness may reach geometry, clips, textures, or JSON.
- Recipes are inert data. They name clip generators from a closed registry and
  texforge recipes by name; they never execute code.
- Validation is a gate, not advice. A package cannot be committed if the gate
  would reject it.

## Components

```mermaid
flowchart LR
  subgraph Authoring
    R[Recipe YAML] --> L[Loader + pydantic model]
  end
  subgraph Core["Pure build core"]
    L --> P[Params resolver]
    P --> SK[Rig: rest/world + inverse binds]
    SK --> G[Geometry: sweep / shell / rigid]
    L --> C[Clip registry + 60Hz bake]
    G --> M[Mesh]
    C --> A[Baked clips]
    M --> X[GLB writer]
    A --> X
    SK --> X
    M --> MAN[Manifest assembler]
    A --> MAN
    L --> V[Validation gate]
    M --> V
    MAN --> V
  end
  subgraph Adapters
    L -.-> FS[(filesystem)]
    T[texforge adapter] --> X
    X --> ST[Staging dir + os.replace]
    MAN --> ST
    ST --> OUT[dist/name/*.glb + *.manifest.json]
  end
  OUT --> SR[Showroom rasterizer + compare]
  SR --> REF[(showroom/reference)]
```

| Module | Responsibility | IO? |
|--------|----------------|-----|
| `model/` | pydantic recipe, manifest, report, finding, and error models | no |
| `params.py` | declared knobs, coercion, ranges, suggestions | no |
| `rng.py` | SHA-256-derived seed streams | no |
| `rig/` | world rest transforms, inverse binds, joint-band weights | no |
| `geometry/` | swept tubes, torso shells, rigid parts, closed boxes, normals | no |
| `anim/` | closed generator registry, 60 Hz sampling, baked tracks | no |
| `export/` | deterministic GLB writer and manifest assembly | no |
| `validation/` | one ordered gate over skeleton, surfaces, skin, clips, hooks, materials, budgets, determinism | reads texforge recipe metadata only |
| `showroom/raster+compare+structural` | software rendering, perceptual comparison, structural summary | no |
| `showroom/sheet.py` | tiling finished front frames into a labelled contact sheet | yes (write) |
| `pipeline.py` | pure orchestration of recipe → skeleton → mesh → clips | no |
| `render.py` | staging dir, texture rendering, atomic commit, report | yes |
| `texture/texforge_adapter.py` | the only texforge-aware module | yes |
| `library.py`, `config.py` | catalog scanning, name resolution, settings | yes |
| `cli/` | Typer grammar, streams, exit codes, error rendering | yes |
| `viewer/catalog.py` | pure library scan -> `catalog.json` v1.0 | no |
| `viewer/cache.py` | content-addressed `(name, recipeSha256)` cache, serialized generation | yes |
| `viewer/server.py` | loopback `ThreadingHTTPServer`, routes, CSP, path safety | yes |
| `viewer/export.py` | pure export plan plus staged static-bundle writer | yes |
| `viewer/assets.py` | `importlib.resources` locator for packaged frontend | no |
| `viewer/static/` | buildless ES-module frontend; no Node or bundler | browser |
| `character/catalog.py` | closed semantic slider/option/palette vocabulary | no |
| `character/compile.py` | pure character document + base recipe -> recipe projection | no |
| `character/palette.py` | role resolution and texture-aware colour patching | no |
| `character/store.py` | `characters/` source docs and generated `library/characters/` recipes | yes |
| `character/preview.py` | content-addressed compile+render cache for unsaved drafts | yes |
| `character/texture_cache.py` | texture PNG reuse keyed by the exact material | yes |
| `character/studio.py` | loopback editor server and JSON API | yes |
| `character/static/` | buildless editor frontend; reuses the viewer's three.js | browser |
| `mcp/server.py` | dependency-free MCP stdio server over the character library | yes |

## Closed geometry and part presets

Every generated part is a **closed solid**: every undirected edge is shared by
exactly two faces, the two incident faces traverse it in opposite directions,
the signed volume is positive, and no triangle is degenerate. Swept solids and
shells call `sweep_surface(..., caps=True)`; rigid parts were already capped, and
box primitives are closed by construction. `geometry/closure.py` analyzes each
`SurfaceRange` independently, so parts may
overlap at a joint without the assembled asset needing to be one manifold.
`validation/closure.py` turns a failed report into `surface-open`,
`surface-non-manifold`, `surface-winding-invalid`, or `surface-degenerate`.
There is no open-surface or two-sided-rendering escape hatch.

Reusable parts live under `library/parts/<name>/<version>.yaml` as immutable
presets. A preset surface uses `@slot` bone roles; a recipe `parts[]` entry pins
an exact version, binds every slot to a real bone, and may override a closed set
of parameters. `parts/registry.py` is the sorted filesystem adapter;
`parts/resolve.py` is pure and returns `ResolvedPart` values plus findings. The
resolved surfaces are appended after hand-authored `surfaces[]`, so closure,
skinning, materials, and budgets see one ordered list. The canonical build digest
includes the pinned preset documents, so the viewer cache and manifest provenance
stay deterministic.

Humanoid assets are ordinary recipes: a `fighter` is a recipe whose skeleton uses
the shared biped joint vocabulary, so `strike` and `pose-track` can address its
limbs and poses are portable between fighters. The arm and leg presets start
their sweep inside the torso and taper out to the limb; that bridge is weighted
to the limb and lies along X, so a swing about X cannot tear the shoulder.

Controls are published as `parts[].controls[]` with a unique `part/control`
address. Automatic behaviours (`breathe`, `bob`, `sway`, `rotate`) are baked into
every authored clip, but a generator always wins on a joint it animates. When a
recipe has automatic behaviours and no authored clips, one deterministic
`baseline` clip is synthesized with `source: "automatic"`.

## Viewer component

The viewer is a read-only consumer of the same packages `render` produces. It
never re-derives gameplay facts or regenerates geometry; the sidecar manifest
remains authoritative.

```mermaid
flowchart LR
  LIB[(library/*.yaml)] --> CAT[catalog.py]
  CAT --> CJSON[catalog.json v1.0]
  CJSON --> BROWSER[buildless frontend]
  BROWSER -->|GET asset| SRV[server.py]
  SRV --> CACHE[cache.py]
  CACHE -->|miss| REN[render.py]
  REN --> CACHE
  CACHE -->|creatures/name/sha/*| BROWSER
  CJSON --> EXP[export.py]
  REN --> EXP
  STATIC[static/ + third_party/three] --> EXP
  EXP --> SITE[(static bundle + bundle.json)]
```

- **Catalog**: pure projection of every loadable recipe; relative,
  content-addressed URLs; canonical JSON; warnings for unreadable recipes.
- **Cache**: hit requires both files and a matching manifest digest; generation
  is global-serialized and installed with one `os.replace`.
- **Server**: loopback only, regenerates the catalog per request, rejects
  traversal, and isolates generation failures to one creature.
- **Export**: builds in a sibling staging directory and installs only owned
  paths, so a re-export preserves unrelated files and never commits binaries.
- **Frontend**: browser-native import map plus relative vendor imports, one
  shared offscreen renderer for thumbnails, and manifest-driven stage framing.
  `third_party/three/` is pinned and vendored; there is no npm/build step and no
  runtime request to an external host.

## Character studio component

The studio is a semantic layer above the generator, not a second generator. A
character document names a base fighter and carries sliders, one enum, and a
palette; `character/compile.py` projects it onto a deep copy of the base recipe.
Nothing in the compile path reads the filesystem or texforge, so the digest is a
pure function of the document, the base, and the pinned presets.

```mermaid
flowchart LR
  DOC[(characters/name.character.yaml)] --> CMP[character/compile.py]
  BASE[(library/fighters/*.yaml)] --> CMP
  PRESETS[(library/parts)] --> CMP
  CMP --> REC[(library/characters/name.yaml)]
  REC --> REN[render.py]
  DOC --> CLI[beastforge character]
  DOC --> SRV[character/studio.py]
  DOC --> MCP[beastforge-mcp]
  CLI --> CMP
  SRV --> CMP
  MCP --> CMP
  SRV --> PCACHE[preview.py + texture_cache.py]
  PCACHE --> REN
```

- **Identity**: neutral sliders are exact multipliers of `1.0`; an empty document
  compiles to the base recipe with only meta changes.
- **Grounding**: height and limb scaling re-ground against the base's lowest
  foot, so the stance is preserved instead of sinking or floating.
- **Preview cache**: keyed by `(name, recipe digest)`; textures are cached
  separately by the exact material, so a shape edit reuses unchanged PNGs.
- **Surfaces**: CLI, HTTP, and MCP call the same store/compile/preview functions;
  none of them owns behaviour.

## Composable object subsystem

Feature 006 adds a second composition axis and a distributable object library
without a second generator.

- **Object interface.** An optional `object:` block declares `origin`, `up`,
  `forward`, `unit`, `bounds` (`auto` or explicit) and the ordered
  `subobjects[]` primitive list. The built primitive order is the check; a
  mismatch is `subobject-mismatch`. Legacy recipes without the block warn
  (`object-interface-undeclared`) until adopted.
- **Versioned storage.** `library/objects/<name>/<version>.yaml` holds immutable
  versions. `objects/registry.py` scans versioned and legacy files, deduplicates
  `(name, version)` with the versioned source winning, and records warnings
  rather than crashing.
- **Spatial instances.** `objects/resolve.py` is pure: it parses exact
  `name@MAJOR.MINOR.PATCH` pins, resolves declared child params, builds each
  child through `pipeline.prepare()` with its own digest and seed, validates the
  attachment, detects cycles and the depth cap, and returns a
  `ResolvedInstance` tree. Structural `parts[]` still merge into the parent;
  spatial `instances[]` never do.
- **GLB emission.** `export/gltf.py` emits the parent mesh/skeleton/animations
  and then one node subtree, mesh and skin per instance. Parent bones keep bare
  names; child nodes are namespaced `<path>/<bone>`. Materials are deduplicated
  by texture content hash and PBR tuple. Child clips and events are dropped.
- **Motion channels.** `anim/motion.py` evaluates `spin`, `yaw` and `oscillate`
  on global time. The manifest publishes a flat `motionChannels[]`; the GLB has
  no track. The buildless viewer mirrors the evaluator in
  `viewer/static/lib/motion.js`.
- **Catalog and packages.** `objects/catalog.py` rebuilds every declared object
  and records `sha256(model.glb)`, the interface, supersession and release
  paths in `library/catalog.json`. `objects/package.py` writes the six-file
  package and a deterministic `ZIP_STORED` archive with fixed timestamps and
  modes. `catalog verify` is the CI drift gate; withdrawal is refused while a
  version is referenced.

## Data flow and determinism

1. Load YAML with `yaml.safe_load`, reject executable keys/tags, validate the
   strict pydantic model.
2. Resolve declared parameters plus `--set` overrides.
3. Compute `recipe_sha256` from canonical JSON, then
   `run_seed = sha256("beastforge/v1:" + recipe_sha256 + ":" + canonical(params))`.
4. Build the skeleton, every surface, and every clip from the seed.
5. Render texforge textures in-process and embed the PNGs.
6. Assemble the canonical manifest.
7. Run the gate; only then write staged files and `os.replace` both into place.

Byte identity is enforced by golden tests, a 100-run determinism test, and a
two-working-directory comparison.

## Key trade-offs

- **Own numpy geometry and GLB writer** instead of a mesh library: full control
  of vertex/triangle/accessor order is the cheapest way to guarantee byte
  identity. `trimesh` is a dev-only independent consumer.
- **CPU software rasterizer** instead of OpenGL/EGL: no GPU, display server, or
  driver variation; the showroom stays offline and CI-friendly.
- **Construction-bound weights** instead of auto-skinning: weights are traceable
  to a recipe line and always inside the 4-influence glTF limit.
- **Baked clips** instead of runtime procedural animation: engines only need a
  standard glTF animation player; gameplay timing lives in the manifest.

## Further reading

- [API and JSON surfaces](api.md)
- [Recipe authoring](recipes.md)
- [Showroom and tolerance](showroom.md)
- [Development and release](development.md)
- Feature spec, plan, data model, and contracts under
  [specs/001-procedural-creature-generator/](../../specs/001-procedural-creature-generator/)
