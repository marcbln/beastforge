# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Star Void bestiary (canyon-strike).** Three gameplay recipes for the
  eighth Canyon Strike sector: `swarm/frost-comet` (cracked ice core, shard
  fins, crumbling snow-boulder tail), `swarm/star-wraith` (indigo angler
  mantle, four cold streamers, emissive-grid lure orb) and `other/void-mine`
  (cellular-metal shell, three gunmetal prongs, red watch-lens). All `air`
  medium, five-clip sets, one hit volume plus one manifest weak point each;
  baked into canyon-strike-3d with the 0.5.0 tool.
- **Composable object library (006).** Objects can be composed from versioned
  library objects. An optional `object:` block declares `origin`, `up`,
  `forward`, `unit`, `bounds` and the ordered `subobjects[]` primitive list;
  `instances[]` places whole objects with exact `name@MAJOR.MINOR.PATCH` pins,
  `world`/`socket`/`bone` attachment, a rest transform, declared-param
  overrides and motion channels. Spatial children keep their own root, skeleton,
  mesh and materials, are emitted as namespaced GLB node subtrees, and never
  contribute clips or events. Manifest 1.3 adds optional `object`, `instances`
  and `motionChannels`; 1.0–1.2 payloads remain readable.
- **Versioned objects and catalog.** `library/objects/<name>/<version>.yaml`
  stores immutable versions. `beastforge objects list|show|package|adopt|withdraw`
  and `beastforge catalog build|verify` manage discovery, packaging, migration
  and retirement. `library/catalog.json` records each version's
  `sha256(model.glb)` fingerprint, interface, supersession and release paths.
  Legacy recipes warn (`object-interface-undeclared`) until adopted;
  `validate --strict` promotes that warning to an error.
- **Deterministic packages.** `objects package` writes `recipe.yaml`,
  `model.glb`, `manifest.json`, `thumbnail.png`, `LICENCE` and
  `provenance.json` plus a `ZIP_STORED` archive with sorted entries, fixed
  `(1980, 1, 1, 0, 0, 0)` timestamps and mode `0644`. Two builds are byte
  identical.
- **Motion channels.** `instances[].motion[]` compiles to a global-time control
  channel (`spin`, `yaw`, `oscillate`) in the manifest. The GLB carries no track;
  the viewer and showroom animate at the default rate and a runtime can override
  it without re-baking. `viewer/static/lib/motion.js` mirrors the Python
  evaluator and is covered by shared vectors.
- **Extruded solids.** A new `mode: extrude` / `kind: extruded-solid` surface
  builds a closed solid from a 2D outline and a depth. An outline is either
  `outline.points` (metres, closed implicitly, optional Catmull-Rom smoothing)
  or an SVG-style `outline.path` (`M/L/H/V/C/S/Q/T/A/Z`, absolute or relative).
  Add `outline.plane` (`XY`, `XZ`, `YZ`), `depth`, `center`, and `rotation`.
  Caps are ear-clipped, so concave outlines stay closed and outward-wound.
  Extruded surfaces bind rigidly to one bone. Use it for winglets, fins, blades,
  plates, and panels that a round sweep can only approximate as an ellipsoid.
- **Perforated, morphed, and curved extrusions.** An `outline.path` may carry
  any number of closed subpaths; containment decides islands and holes, and
  ear clipping bridges each hole into its island so the solid stays closed.
  `outline_end` morphs to a second silhouette and `scale: {start, end}` scales
  the sections; `stations` handles three or more sections with optional `at`
  positions. Morph stations may list their holes in any order: rings are
  matched by nesting depth and nearest centroid. `axis` replaces `depth` with
  a curved extrusion path (`[u, v, w]` points in the outline frame, optional
  Catmull-Rom `samples`) and rotation-minimising section frames. The gate
  rejects unmatched morph rings, crossing rings, `depth` + `axis` together,
  and an axis that folds a cross-section through an earlier one
  (`surface-self-intersection`).
- **`ash-crowned-colossus`** — a crown-forged siege mech boss built from closed
  boxes: slab armour, shoulder missile pods, twin arm cannons, hazard bands and
  an orange furnace lens. `land` medium, two weak points, five clips.
- **Gallery ground.** The WebGL viewer draws a dark navy, grid-lined floor under
  every `land` creature in the stage and card thumbnails, with a soft directional
  shadow. Water, air and space creatures keep the floating silhouette.
- Catalog `1.1` adds the `medium` entry field so the gallery can choose the floor
  before fetching a manifest.
- **Build footer.** The published gallery footer shows when the page was
  generated and the commit it was built from. The Pages workflow writes
  `site/build.json` after the deterministic export; local runs have no metadata
  and the footer stays hidden.

### Compatibility
- Catalog `1.1` is additive; `1.0` consumers keep reading and `1.1` consumers can
  ignore the new field. Manifests are unchanged.

### Changed
- **`siege-gunship` wings.** The main wings and the four wingtip pods are now
  extruded planforms/blades instead of squashed capsules, so the tips read as
  canted fins rather than ellipsoids. The wing's leading edge is a quadratic
  path curve, both wings carry a lightening hole, and the wingtip pods are
  spanwise tapered fins with a gently curved axis and a narrower tip section.
- **Player chrome.** The stage now wears a video-player overlay: a large
  play/pause control and a YouTube-style progress bar sit on top of the WebGL
  canvas, with the clip chips and event marks in the bottom bar. The chrome fades
  after ~2.6 s of pointer inactivity while a clip plays, returns on any pointer
  or keyboard focus, stays put while paused, and the model itself is
  click-to-play (`K` / `Space` also toggle). The whole viewer uses a dark,
  YouTube-like palette with pill buttons and chips.

### Fixed
- **Gallery hover previews.** Hovering a card no longer paints that animated
  model into thumbnails that finish loading while the pointer is over the
  gallery. Hover previews render in their own scene, camera, ground, and light,
  so they can neither leak into one-shot card frames nor inherit another card's
  framing.
- **`alien-egg` category.** The nursery pod is a swept organic asset without
  closed boxes, so it now lives in `library/other/` with `category: other`
  instead of failing the closed-box prop contract in `library/props/`.
- **Boss list test.** `list --category boss` now expects all three bosses
  (`ash-crowned-colossus`, `ash-crowned-tyrant`, `brood-matron`).

## [0.5.0] - 2026-12-03

### Added
- **Prop assets.** `meta.category: prop` describes a static, gameplay-relevant
  object that is not a creature. Props use the same recipe, skeleton, material,
  closure, and manifest pipeline as every other asset; like `other`, they do not
  require the five core creature clips.
- **Closed box primitives.** A recipe may declare `boxes[]` entries with a bone,
  centre, size, Euler rotation, and material. Every box is watertight and bound
  to one bone at weight 1.0, and every entry becomes its own glTF primitive, so a
  runtime can use the boards as debris.
- **`wooden-crate`** — 25 boards: four posts, twelve side planks, a three-plank
  lid, two skids, and four diagonal braces. Built for Belt Riot's destruction
  pass but usable by any consumer.
- **`riot-rod`** — a box-built rebar rod with a leather grip, bands, collar, and
  striking head.
- **`rod` strike clip** on the three shipped fighters: a fast right-hand punch
  used as the riot rod's thrust, with its own manifest `impact` event.
- Box and prop validation (`box-*` findings), closure and rigid-weight checks,
  and contract tests that gate every recipe in `library/props/`.
- `--category prop` is discoverable through `list`, the viewer catalog, and the
  published schemas.

### Changed
- The recipe `clips` schema now permits an empty list; the gate still requires
  the core clips for creature categories that author clips.
- The manifest and catalog category enums include `prop`.
- `library/characters/rain-market-brawler.yaml` was recompiled from its character
  document so the derived recipe inherits the new `rod` clip.
- Catalog and library scans share one resolved preset registry, and recipe YAML
  uses libyaml's `CSafeLoader` when available. A cold catalog build dropped from
  ~8 s to under 1 s, which also keeps the viewer's loopback HTTP requests well
  inside their timeout.

### Compatibility
- Existing creature geometry is unchanged. The three shipped fighters gained a
  `rod` clip (and the derived `rain-market-brawler` was recompiled), so those
  packages, their showroom structural data, and the versioned goldens changed.
  Other recipes differ only by the new `toolVersion` string.
- Manifests remain schema `1.2`; the category enum is additive.

## [0.4.0] - 2026-12-02

### Added
- **Character studio.** A tiny `characters/<name>.character.yaml` document of
  semantic sliders, one hair-style option, and a palette compiles
  deterministically onto an authored fighter base. The generated recipe lands at
  `library/characters/<name>.yaml`, so `list`, `validate`, `render`, `showroom`,
  `view`, and the game's bake script discover it with no special casing.
- **`beastforge character`** with `bases`, `schema`, `create`, `update`, `get`,
  `list`, `compile`, `preview`, `export`, `delete`, and `studio`. Every command
  has the project's `--json` contract and exit codes.
- **Loopback character editor + JSON API.** `beastforge character studio` serves
  a buildless three.js editor with debounced, content-addressed previews and a
  documented HTTP surface for agents.
- **`beastforge-mcp`.** A dependency-free MCP stdio server exposing the character
  operations as nine tools with in-band tool errors.
- **Twenty-two semantic sliders**: height, arm/leg/neck length, head size,
  shoulders, hips, hand/foot size, build, chest, belly, eight face controls, and
  hair volume/length. A neutral document is an exact identity projection.
- **Palette roles** (`skin`, `face`, `hair`, `eye`, `lip`, `cloth`, `leather`,
  `horn`) that patch only the colour parameters each texforge texture declares,
  with warnings for unsupported targets.
- **`humanoid-hair-tail`** part preset and a `hair_style: long` branch that adds
  `hair-02`/`hair-03` bones and a length-scaled hair fall.
- **Per-material texture cache** for previews: a shape-only edit reuses every
  unchanged PNG instead of re-rendering the texture set.
- **`rain-market-brawler`** as a worked example: an editable character source and
  its generated recipe.
- **Belt Riot slot baking**: `scripts/bake-fighters.sh --slot KEY=RECIPE` puts a
  designed character into an existing roster slot without game-code changes.
- Docs: `docs/character-studio.md`, a `character` cheat-sheet section, and a
  project skill under `skills/character-studio/`.

### Changed
- `render()` accepts optional `label`, `texture_provider`, `registry`, and
  `texforge_library` arguments. All default to the previous behaviour.
- `run_gate()` accepts optional pre-scanned `registry` and `texforge_library`
  instances, avoiding repeated full-library YAML scans during previews.
- Golden hashes regenerated for the 0.4.0 tool version (`tests/golden/library.sha256`).
- Stale 0.3.0 expectations repaired: `reef-courser` in the quadruped filter test
  and manifest schema `1.2` in the example-assembly render test.
- New `character-*` finding codes for the closed slider, option, palette, seed,
  and hair vocabulary.

### Compatibility
- Existing recipes, manifests, golden hashes, and CLI behaviour are unchanged.
  The new render and gate arguments are optional and additive.

## [0.3.0] - 2026-12-02

### Added
- **`meta.medium`: land, water, air, space.** Every creature now declares the
  environment it moves in. The manifest publishes a derived, closed-table
  physics profile at `environment {medium, gravity, drag, locomotion}` so a
  runtime never guesses whether gravity applies. Land is the default, so every
  existing recipe keeps its behaviour with no edit.
- **`swim` clip generator** for `medium: water`: a spine travel wave, wide
  limb sculls and a buoyant root surge. Footfall gaits are no longer the only
  way to move a body.
- **`reef-courser`** (`library/quadruped/`, `medium: water`) as the worked
  example, skinned with the new `water-caustic` texture.
- **Faces on the biped.** Five new closed-solid part presets (`humanoid-eye`,
  `-brow`, `-nose`, `-mouth`, `-ear`) and a `jaw` joint in the fighter
  vocabulary. The three shipped fighters now have sculpted faces: eyeballs with
  a texforge iris, brow ridges, nose, lips and ears, plus a jaw that can open on
  hit and death clips.
- Manifest `1.2` additive `environment` block; `clip-medium-locomotion-mismatch`
  warning when a land-locked medium is paired with hover motion (or the
  reverse).

### Changed
- Fighters are recipe `1.1.0` with `tested_with: 0.3.0`; their manifests carry
  the new environment block and face parts.

### Compatibility
- Manifest `1.0`/`1.1` payloads remain valid: `environment` is optional in the
  schema and absent means "land", the historic behaviour.

## [0.2.0] - 2026-11-30

### Added
- **Fighter roster: humans on the same rig grammar as beasts.** New
  `category: fighter`, a shared biped joint vocabulary (`hips` … `foot-r`), and
  three shipped fighters: `bare-knuckle-pilgrim`, `mountain-grappler`, and
  `horn-kin-brute` (beast parts on a biped skeleton).
- `strike` clip generator: a `side`/`kind`-parameterised chamber → extension →
  recovery curve with torso counter-rotation and a root lunge, so `attack.impact`
  is real frame data (startup/active/recovery).
- `pose-track` clip generator: a named pose library interpolated over keyed
  times, so stances, taunts, and victories are authored as inert data instead of
  new generators.
- Eleven humanoid part presets (`humanoid-torso`, `-arm`, `-leg`, `-fist`,
  `-foot`, `-head`, `-neck`, `-hair`, `-belt`, `-horn`) plus `cloth-strip`, all
  closed solids.
- `showroom --sheet PATH` composes the rendered front frames into one labelled
  contact sheet; `docs/roster.png` is the shipped cast sheet.
- New findings: `clip-strike-invalid`, `clip-pose-invalid`,
  `clip-pose-key-invalid`, `clip-pose-missing`, `clip-pose-bone-missing`.
  `pose-track` validates pose bones against the skeleton, so a misspelled joint
  is an error rather than a silent no-op.

### Fixed
- Showroom shading now maps materials from the merged mesh ranges, so preset
  parts render with their texforge textures instead of flat fallback grey.
  `iron-warden` and `hover-skiff` references were re-accepted.
- The published recipe schema now allows `parts[]` and `surfaces: []`, and lets
  clip generator parameters be an open bag validated by the closed registry.
  Both were shipped behaviour that the schema never described.

### Changed
- Golden `.glb` hashes refreshed after the cap-UV and texforge shading changes
  landed; no geometry changed in this change set.

## [0.1.0] - 2026-11-14

### Added
- `beastforge` CLI with `list`, `params`, `render`, `validate`, `showroom`,
  `version`, and `about`, including global flags and stable `--json` surfaces.
- Deterministic procedural build core: skeleton-first recipes, swept limb tubes,
  torso shells, rigid parts, construction-bound 1–2 influence skin weights, and
  seeded silhouette modifiers.
- glTF 2.0 binary writer with embedded texforge textures, fixed emission order,
  and canonical JSON.
- Sidecar manifest with clips, events, sockets, volumes, phases, materials,
  bounds, scale, playback warning, and provenance; `MAJOR.MINOR` versioning with
  major-strict/minor-tolerant reads.
- 60 Hz baked clips for `breathe`, `gait`, `hover-bob`, `recoil`,
  `telegraph-attack`, and `death-collapse`; reserved core clips are required.
- Single validation gate with a closed finding vocabulary, ordered findings, and
  atomic staged output.
- Showroom with a numpy software rasterizer, fixed cameras/lighting, perceptual
  image comparison, structural summaries, and explicit `--accept`.
- Browsable [showroom gallery](docs/showroom-gallery.md) of the approved
  turntable and extreme-bend frames.
- Starter library: `boss/ash-crowned-tyrant`, `quadruped/ridge-stalker`,
  `quadruped/giraffe`, `quadruped/elephant`, and `swarm/chitter-mite`.
- `beastforge view`: buildless WebGL library viewer with a searchable,
  category-filtered gallery of live thumbnails, an orbit stage with manifest
  clip playback and event marks, and a manifest/clips/events inspector.
- Loopback-only local server with lazy content-addressed asset generation,
  cache reuse, stale-recipe `409` detection, and per-creature failure isolation.
- `beastforge view --export DIR`: deterministic static bundle (viewer,
  `catalog.json` v1.0, `bundle.json`, and creature packages) plus a GitHub Pages
  workflow that publishes without committing generated binaries.
- Vendored three.js 0.187.0 under `viewer/third_party/`; no Node, npm, CDN, or
  external runtime request.
- Opt-in Playwright browser smoke check (`-m viewer`,
  `BEASTFORGE_VIEWER_SMOKE=1`).
- Layered test suite: unit, contract, integration, determinism, defect corpus,
  golden, and consumer imports.
- Closed-solid parts: swept solids and shells are capped, and a per-part closure
  gate rejects open, non-manifold, mis-wound, or degenerate geometry.
- Immutable, anatomy-neutral part presets under `library/parts/<name>/<version>.yaml`
  with `@slot` bindings, canonical partial overrides, and a deterministic registry.
- Recipe `parts[]` instances, `swept-solid`/`shell` neutral surface kinds, and
  optional `surfaces`/`clips` with `recipe-empty-geometry` enforcement.
- Control contracts published as manifest 1.1 `parts[].controls[]` with unique
  `part/control` addresses; read-only Controls tab in the viewer.
- Declarative `breathe`/`bob`/`sway`/`rotate` automatic motion baked into every
  clip, plus a synthesized `baseline` clip with `source: "automatic"`.
- `beastforge parts` preset discovery command (human and `--json`) and two
  example assemblies, `iron-warden` and `hover-skiff`.
- Pinned gameplay-facts snapshot and a no-double-sided contract test.

- Initial project structure with README and CHANGELOG.
### Changed
- Initial project README and changelog replaced with the feature documentation
  set (architecture, development, API, recipes, showroom, CLI cheat sheet,
  environment variables).
- Manifest schema is now 1.1 with additive `parts`, `controls`, and
  `clips[].source`; 1.0 documents remain readable.
- Core clips are required only for non-`other` assets that author clips; a
  root-only skeleton and parts-only geometry are valid.
- Regenerated library goldens and showroom references for the closed caps.

### Fixed
- Swept surfaces no longer texture their end caps from a single texel column,
  which read as a swirl on the rear of a torso (and on every rigid part); caps
  now project a small texture disc.
- The closing radial quad no longer interpolates `V` backwards across the whole
  texture, removing the banded seam streak around limbs and torsos.
- The per-part closure gate welds coincident positions before counting edges, so
  UV seams are no longer misreported as open surfaces.
- The published viewer rendered an empty gallery because `three.module.js`
  imported a `three.core.js` file that was never vendored; the full 0.187.0
  module split is now shipped.
- Removed the leftover inline import map, which strict CSP blocked and logged
  as an error on every load, and added a packaged favicon to avoid a 404.
- Allowed `blob:` in `connect-src` so `GLTFLoader` can fetch embedded textures
  from GLB files without CSP violations.
- Hollow assets: limb tubes and torso shells are now capped, so backface culling
  never reveals an open end or interior.
- The viewer's manifest inspector preserves the event-play controls and now also
  renders a read-only Controls tab.
