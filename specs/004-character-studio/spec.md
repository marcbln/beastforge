# Feature Specification: Character Studio

**Feature Branch**: `004-character-studio`

**Created**: 2026-12-02

**Status**: Implemented

**Input**: User description: "I want an editor for my player characters in the
fighter game, with sliders like the character creators in Black Desert or The
Sims. It should also expose an API and a skill and/or MCP so AI agents can use
it."

## Context

Fighters are authored as full beastforge recipes: explicit bones, per-part
preset overrides, and material parameters. That is precise but hostile to the
task "make a taller, heavier brawler with long hair and darker skin", and it is
just as hostile to an agent that must discover which override moves the nose.

The studio adds a small, closed, semantic layer: a character document of
sliders, one enum, and a palette. It compiles deterministically onto an authored
fighter recipe, producing an ordinary recipe that every existing surface already
understands.

## User Scenarios & Testing

### User Story 1 - Author a fighter with sliders (Priority: P1)

A creator picks a base fighter, moves proportion, build, face, and hair sliders,
picks colours, and gets a validated fighter recipe and a rendered GLB. Feet stay
on the ground; parts stay attached; the pose and clip set are inherited.

**Why this priority**: This is the requested capability. Everything else is a
surface over it.

**Independent Test**: Create a character with several non-neutral sliders,
compile it, and render it. The recipe validates, the GLB renders, and the
manifest keeps the base's clips, events, sockets, and volumes.

**Acceptance Scenarios**:

1. **Given** a base fighter and a document with no overrides, **When** it is
   compiled, **Then** the result is the base recipe with only its meta identity
   changed.
2. **Given** a height change, **When** the character is compiled, **Then** the
   body rises while the lowest foot stays at the base recipe's ground height.
3. **Given** a build or face change, **When** the character is compiled, **Then**
   only the targeted part overrides change and every part remains bound.
4. **Given** an unknown slider, an out-of-range value, or an invalid option,
   **When** compilation runs, **Then** it fails with a stable finding code and
   never writes a package.
5. **Given** the same document twice, **When** it is compiled, **Then** the
   recipe digest and GLB are byte-identical.

### User Story 2 - Drive the studio from an agent (Priority: P1)

An AI agent discovers the closed vocabulary, creates or patches a character,
previews it, and reads machine-readable stats and warnings — without a browser
and without reading generator source.

**Why this priority**: The project is agent-first; a slider UI alone would not
meet the brief.

**Independent Test**: From a clean library, an agent lists bases, reads the
schema, creates a character, updates one slider, previews it, and deletes it,
using only `--json` output and exit codes.

**Acceptance Scenarios**:

1. **Given** the CLI, **When** `character schema --json` runs, **Then** it
   publishes every slider's id, range, default, step, unit, and description,
   plus each base's recolourable palette roles.
2. **Given** an invalid document, **When** a command runs, **Then** the error
   document carries `findings[]` and the documented exit code (`3`).
3. **Given** an MCP client, **When** it calls `character_preview` with an unsaved
   document, **Then** it receives absolute GLB and manifest paths plus stats.
4. **Given** a tool failure over MCP, **When** the call returns, **Then** the
   error is in-band (`isError: true`) with the finding list, not a protocol
   error.

### User Story 3 - Tune visually with live previews (Priority: P2)

A creator opens the studio, drags sliders, and sees the character update without
waiting for a full cold render each time.

**Why this priority**: Sliders are only pleasant with feedback, but the API and
compile layer are independently useful.

**Independent Test**: Load the studio, move a slider, and observe a new preview
within a couple of seconds on a warm cache; drag back to a previous value and
observe an immediate cache hit.

**Acceptance Scenarios**:

1. **Given** an unchanged document, **When** a preview is requested twice,
   **Then** the second request is served from the content-addressed cache.
2. **Given** a shape-only change, **When** the preview renders, **Then**
   unchanged textures are reused and only geometry is rebuilt.
3. **Given** an invalid edit, **When** the preview fails, **Then** the editor
   shows the finding and the last good model stays on screen.
4. **Given** a stale response, **When** a newer edit has been made, **Then** the
   stale response never replaces the newer model.

### User Story 4 - Recolour and hair (Priority: P2)

A creator changes skin, hair, eye, cloth, and leather colours and chooses a hair
style from shaved to a long fall.

**Why this priority**: Colour and hair are the most visible identity knobs
after silhouette.

**Independent Test**: Set a palette and `hair_style: long`, compile, and confirm
the material parameters changed and the hair tail bones and part exist.

**Acceptance Scenarios**:

1. **Given** a palette role, **When** it is applied, **Then** only the colour
   parameters the material's texforge recipe declares are patched.
2. **Given** a texture with no colour knob, **When** its role is set, **Then**
   the build succeeds with a warning and the material is unchanged.
3. **Given** `hair_style: long`, **When** the character compiles, **Then**
   `hair-02`/`hair-03` bones and the `humanoid-hair-tail` part are present and
   `hair_length` scales them.

## Requirements

- **FR-001** The character document MUST be a small, versioned document naming a
  base recipe, numeric sliders, string options, and a palette; unknown keys MUST
  be rejected.
- **FR-002** Every slider MUST be in a closed catalog with id, group, range,
  default, step, unit, and description; unknown or out-of-range values MUST fail
  with a stable finding code.
- **FR-003** A neutral document MUST compile to the base recipe with only meta
  changes.
- **FR-004** Compilation MUST be pure and deterministic: same document + base +
  pinned preset documents ⇒ same recipe digest.
- **FR-005** Height and limb changes MUST re-ground the rig so the lowest foot
  keeps the base recipe's ground height.
- **FR-006** Palette application MUST patch only parameters declared by the
  texture; unsupported targets MUST warn, never fail.
- **FR-007** The compiled recipe MUST be an ordinary recipe under
  `library/characters/`, discoverable by `list`, `validate`, `render`,
  `showroom`, and `view`.
- **FR-008** The CLI MUST expose bases, schema, create, update, get, list,
  compile, preview, export, delete, and studio, each with `--json`.
- **FR-009** The studio server MUST bind `127.0.0.1` only, cap bodies at 1 MiB,
  and send the project's CSP and security headers.
- **FR-010** Previews MUST be content-addressed by recipe digest and MUST reuse
  rendered textures keyed by the exact material.
- **FR-011** An MCP stdio server MUST expose the same operations as tools and
  report tool failures in-band.

## Success Criteria

- **SC-001** A neutral character compiles byte-identically to its base apart from
  meta fields.
- **SC-002** `validate` passes for a character using every slider group.
- **SC-003** A warm shape-only preview completes in roughly a second on the
  development machine; an exact repeat is an instant cache hit.
- **SC-004** The editor loads with no console errors and renders the saved cast.
- **SC-005** An agent can complete create → preview → update → delete using only
  JSON surfaces.
- **SC-006** No existing beastforge test changes behavior: the new render options
  are additive and default to the previous path.

## Scope

**In scope**: humanoid fighter bases; proportions, build, face, hair, palette;
CLI, HTTP API, editor UI, MCP; tests and docs.

**Out of scope**: runtime player-facing morphing; authoring new rigs, clips, or
volumes through the character document; non-fighter bases; texture recolouring
for textures that declare no colour parameters.
