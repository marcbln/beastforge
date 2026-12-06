# API and machine surfaces

beastforge has one stable `--json` document per command. Success and failure are
signalled by the exit code; the document shape is validated in `tests/contract/`
against the schemas under
[`specs/001-procedural-creature-generator/contracts/schema/`](../specs/001-procedural-creature-generator/contracts/schema/).

## Exit codes

| Code | Meaning |
|------|---------|
| `0` | Success |
| `1` | Runtime / IO failure (`output-exists`, `io-failure`) |
| `2` | Usage error (unknown flag, missing argument, malformed `--set`) |
| `3` | Invalid input / gate failure (recipe, skin, clips, material, showroom regression) |
| `4` | Not found (unknown creature, ambiguous name, missing texforge recipe) |
| `128+n` | Terminated by signal `n` (e.g. `130` on Ctrl-C) |

Results never hide in the exit code: the payload carries the detail. Error
payloads are a single object:

```json
{
  "schema_version": "1",
  "tool_version": "0.1.0",
  "status": "error",
  "error": {
    "code": "recipe-unknown-param",
    "message": "Parameter 'widht' is not declared by recipe 'ridge-stalker'.",
    "location": {"recipe": "library/quadruped/ridge-stalker.yaml", "path": "params"},
    "expected": "one of: body-length, seed",
    "actual": "widht",
    "remedy": "Use --set body-length=... or add the parameter to params[].",
    "suggestion": "body-length"
  }
}
```

## Commands

### `list --json`

Emits `{schema_version, tool_version, status, creatures[]}`. Each creature has
`name`, `category`, `description`, `tags`, `params`, `tested_with`, `version`,
and project-relative `path`. Nothing is generated. Filters: `--category NAME`,
repeatable `--tag TAG`.

### `params RECIPE --json`

Emits `{schema_version, tool_version, status, recipe, name, params[]}`. Each
param has `name`, `type`, `default`, `description`, and optional `min`, `max`,
`values`, `unit`.

### `parts [NAME] --json`

Emits the read-only preset list
`{schema_version, tool_version, status, presets[], warnings[]}`. Each preset has
`name`, `family`, `version`, `description`, `path`, `sha256`, `params[]`,
`controls[]`, and `auto[]`. Presets are sorted by `(name, semantic version)`;
params are sorted by name; controls and auto preserve declaration order. Unknown
names exit `4`, invalid `--family`/`--version` exit `2`, and a malformed preset
file exits `3`. See `specs/003-closed-part-library/contracts/parts.list.schema.json`.

### `render RECIPE --json`

Emits the generation report:

```json
{
  "schema_version": "1",
  "tool_version": "0.1.0",
  "status": "ok",
  "dry_run": false,
  "outputs": {
    "glb": {"path": "...", "sha256": "...", "bytes": 12345},
    "manifest": {"path": "...", "sha256": "...", "bytes": 6789},
    "textures": [{"name": "hide", "sha256": "...", "width": 512, "height": 512, "recipe": "granite"}]
  },
  "inventory": {"clips": [], "events": [], "sockets": [], "volumes": [], "phases": []},
  "effective_params": {},
  "provenance": {"recipe": "...", "recipe_sha256": "...", "tool_version": "0.1.0"},
  "warnings": [],
  "timing_ms": 1234.5
}
```

`--dry-run` reports the projected paths and writes nothing; `sha256`/`bytes` are
absent. `timing_ms` is diagnostic only and never affects byte identity.

### `validate [RECIPE] --json`

Emits `{schema_version, tool_version, status, valid, scope, findings[], summary}`.
Each finding carries `code`, `severity`, `location {recipe, path}`, `message`,
`expected`, `actual`, `remedy`, and an optional `suggestion`. Error-severity
findings map to exit `3`; warnings never change the exit code. The closed code
vocabulary is in
[`data-model.md`](../specs/001-procedural-creature-generator/data-model.md) §16.

### `showroom [RECIPE]... --json`

Emits `{schema_version, tool_version, status, mode, tolerance, creatures[]}`.
Each creature has `frames[]` (`view`, `pose`, `path`, `sha256`), an exact
`structural` summary (joints, clips, events, skin-influence histogram, bounds,
counts), and a `comparison {status, differing_frames[], metrics}`. Status is
`pass`, `fail`, or `no-baseline`; a failure or missing baseline exits `3`.
`--accept` rewrites references explicitly.

### `view [--export DIR] --json`

Serve mode emits exactly one document once the socket is bound, then keeps
serving; progress and warnings stay on stderr:

```json
{
  "schema_version": "1",
  "tool_version": "0.2.0",
  "status": "ok",
  "mode": "serve",
  "url": "http://127.0.0.1:54321/",
  "cache_dir": "/home/me/.cache/beastforge/viewer",
  "dry_run": false
}
```

`--dry-run` binds nothing and reports `"url": null`. Export mode emits:

```json
{
  "schema_version": "1",
  "tool_version": "0.2.0",
  "status": "ok",
  "mode": "export",
  "output": "site",
  "creatures": ["ash-crowned-tyrant", "chitter-mite", "elephant", "giraffe", "ridge-stalker"],
  "files": 47,
  "warnings": [],
  "dry_run": false
}
```

Exit codes: `0` success/dry-run, `1` IO or `export-exists`, `2` usage, `3`
gate/generation failure during export, `4` library not found, `130` Ctrl-C.

## Character studio

`beastforge character …` compiles a semantic character document into a normal
fighter recipe. The full contract is in
[character-studio.md](character-studio.md); the machine surfaces are:

### `character schema --json`

Emits `{schema_version, tool_version, status, sliders[], groups[], options[],
palette_roles[], bases[]}`. `bases[]` carries each fighter's `palette[]` entries
(`id`, `material`, `texture`, `current`), so a caller never sends a colour the
base cannot express.

### `character compile|preview|create|update|get|list|delete --json`

All commands return the shared envelope. `create`/`update` carry
`character {name, base, version, description, tags, sliders, overridden,
options, palette, source, recipe, recipe_sha256, warnings}`. `preview` returns
`{character, glb, manifest, recipe_sha256, stats, warnings}`. `compile` writes
only the compiled recipe. Errors use the standard error document and may add
`findings[]`; exit codes are `0/1/2/3/4`.

### Studio HTTP API

`beastforge character studio` binds `127.0.0.1` and serves the editor plus:

| Method | Path |
|--------|------|
| `GET` | `/api/schema`, `/api/bases`, `/api/characters`, `/api/characters/<name>` |
| `POST` | `/api/characters`, `/api/compile`, `/api/preview` |
| `PUT` | `/api/characters/<name>` |
| `DELETE` | `/api/characters/<name>` |
| `GET` | `/api/preview/<key>/{model.glb,manifest.json,recipe.yaml}` |

Bodies are JSON, capped at 1 MiB. Preview responses are content-addressed by
`(name, recipe digest)` and immutable. Server errors use the CLI error document
with HTTP `400` (usage), `422` (invalid document), `404` (missing), `500` (IO).

### MCP

`beastforge-mcp` is a dependency-free stdio JSON-RPC 2.0 server exposing
`character_schema`, `character_bases`, `character_list`, `character_get`,
`character_create`, `character_update`, `character_preview`, `character_export`,
and `character_delete`. Tool failures are in-band (`isError: true`) and include
the finding list.

## Viewer contracts

The viewer adds one discovery document, one build-provenance document, and one
loopback HTTP surface. Normative contracts:

- [catalog.json](../specs/002-webgl-library-viewer/contracts/catalog.md) and
  [catalog.schema.json](../specs/002-webgl-library-viewer/contracts/catalog.schema.json)
- [bundle.json](../specs/002-webgl-library-viewer/contracts/catalog.md#static-bundle-bundlejson)
  and [bundle.schema.json](../specs/002-webgl-library-viewer/contracts/bundle.schema.json)
- [viewer HTTP](../specs/002-webgl-library-viewer/contracts/viewer-http.md)
- [`beastforge view` CLI](../specs/002-webgl-library-viewer/contracts/cli.md)

`catalog.json` is versioned `MAJOR.MINOR`; consumers are major-strict and
minor-tolerant. It lists every loadable recipe exactly once with
`creatures/<name>/<recipeSha256>/...` URLs. The sidecar manifest stays the
authoritative source of creature facts. HTTP errors use the same error document
shown above, with codes `stale-asset` (409), `recipe-not-found` (404),
`viewer-asset-failed` (500), `io-failure` (500), and `usage-error` (405).

```text
GET /                 -> index.html
GET /assets/**        -> packaged frontend + assets/three/**
GET /catalog.json     -> current catalog (Cache-Control: no-store)
GET /creatures/<name>/<sha>/<file>
GET /healthz          -> {"status":"ok"}
```

The server binds `127.0.0.1` only and sets a restrictive CSP, `nosniff`, and
`no-referrer` on every response. `bundle.json` lists every exported file except
itself, sorted by path, with SHA-256 and byte length.

## Manifest consumer guide

The sidecar `<name>.manifest.json` is the gameplay contract. Its
`schemaVersion` is `MAJOR.MINOR`.

1. **Major-strict, minor-tolerant.** Compare the major component only. Same
   major: read the manifest and ignore unknown fields. Different major: reject
   with `manifest-schema-unsupported`; never perform a partial read.
2. **Events are authoritative.** Read `events[]` for impact, fire, footstep,
   and death timing. Baked keyframes are never inspected for gameplay timing.
3. **Reserved names are public.** `idle`, `locomotion`, `attack`, `hurt`, and
   `death` are required for creature categories that author clips. A
   `category: other` or `category: prop` asset, or an asset with no authored
   clips, may publish any clip set or none.
4. **Playback scaling.** `playback.eventTimeScaling` is `"proportional"` and
   `playback.warning` is non-empty: changing playback rate scales every event
   time by the same factor.
5. **Units and orientation.** Geometry is metres, Y-up, forward −Z.
   `suggestedScale` is a uniform consumer hint.
6. **Hooks.** Sockets target a joint plus a bone-local offset. Volumes are box
   proxies with a role (`hit`, `weak-point`, `collision`) and optional follow
   bone. Boss phases are health fractions.

### Manifest 1.1 additions

Manifest 1.1 adds `parts[]` (resolved preset instances with their controls) and
per-clip `source`. Manifest 1.2 adds `environment`. Manifest 1.3 adds the
optional `object`, `instances[]` and `motionChannels[]` fields. All additions are
optional to a reader: `read_manifest_compatible` is major-strict and
minor-tolerant, so 1.0–1.2 payloads still load.

`schemaVersion` is `"1.1"`. All additions are optional for a 1.0 reader:

- `clips[].source`: `"authored"` (default when absent) or `"automatic"`.
- `clips[].generator`: may be `"baseline"`, the synthesized automatic clip.
- `parts[]`: `{name, preset, presetVersion, presetSha256, family, controls[]}`.
- `parts[].controls[]`: `{address, name, joint, axis, mode, unbounded, range?,
  default, units}`. `address` is `"<part>/<control>"`, `joint` must exist in
  `skeleton.joints`, `units` is `deg` for rotation and `m` for translation, and
  `range` is omitted when `unbounded` is true.

Closure is a generation gate, not a runtime fact: the absence of a
`surface-open`, `surface-non-manifold`, `surface-winding-invalid`, or
`surface-degenerate` finding is the published promise that every part is closed.

A consumer that ignores the manifest still gets a working animated creature;
it simply loses the semantic gameplay data.

## Object catalog and packages

### `library/catalog.json`

A generated, committed metadata document (`schemaVersion: "1.0"`). It lists every
declared object version with `fingerprint = sha256(model.glb)`,
`manifestSha256`, `recipeSha256`, the interface (`origin`, `bounds`, `up`,
`forward`, `unit`, `sockets`, `subobjects`), direct `instances`, flattened
`motion`, release-relative `thumbnail`/`package` paths and `status` /
`supersededBy`. It contains no geometry. `catalog verify` rebuilds every entry
and exits `3` on drift with one `catalog-fingerprint-mismatch` per object.

### Package provenance

Each package contains `recipe.yaml`, `model.glb`, `manifest.json`,
`thumbnail.png`, `LICENCE` and `provenance.json`. The provenance records
`object`, `fingerprint`, `manifestSha256`, `recipeSha256`, `buildDigest`,
`toolVersion`, `texforgeVersion`, `licence` and a sorted `instances[]` list with
each child's path, pin, fingerprint and recipe digest. It contains no clock,
hostname, user or absolute path.

### `objects` and `catalog` commands

```bash
beastforge objects list [--category C] [--tag T ...] [--status S] [--json]
beastforge objects show NAME[@VERSION] [--json]
beastforge objects package NAME@VERSION [-o DIR] [--force] [--dry-run] [--json]
beastforge objects adopt NAME [--version V] [--dry-run] [--force]
beastforge objects withdraw NAME@VERSION [--dry-run] [--json]
beastforge catalog build [--check] [--json]
beastforge catalog verify [NAME[@VERSION] ...] [--json]
```

Exit codes reuse the documented set: `0` success, `2` usage, `3` validation or
fingerprint drift or refused withdrawal, `4` object/version/catalog entry not
found.

## Versioning

Two independent versions exist:

- **Report schema** (`schema_version: "1"`): the CLI's machine surface.
  Additive fields keep `"1"`; a breaking reshape bumps it.
- **Manifest schema** (`schemaVersion: "MAJOR.MINOR"`): the shipped consumer
  contract. Additive minor changes are safe; removing or renaming required
  names/fields requires a major bump.

Finding codes are additive. Renaming or removing a code is a major change to
the validation contract.
