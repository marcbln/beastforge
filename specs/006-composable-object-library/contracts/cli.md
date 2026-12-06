# Contract — CLI grammar for objects and the catalog

**Feature**: `006-composable-object-library` | **Status**: normative

Two noun groups are added to the existing `beastforge` application:

```text
beastforge objects  list | show | package | adopt | withdraw
beastforge catalog  build | verify
```

The grammar is noun-first, matching `list`, `params`, `parts`, `render`,
`validate`, `showroom`, `view` and `character`
(`cli:command-grammar`). The primary subject is positional; everything else is a
flag.

Global flags keep their existing meaning and precedence
(`cli:flag-vocabulary`): `--json`, `-q`/`--quiet`, `-v`/`--verbose`,
`--no-color`, `-n`/`--no-interaction`, `--dry-run`, `--debug`, `--trace`,
`--library`, `--texforge-library`, `--config`. No new spelling is introduced.

Results go to stdout; diagnostics, warnings and progress go to stderr
(`cli:streams`). `--json` output is undecorated, stable and contains no ANSI
(`cli:output`).

---

## 1. `beastforge objects list`

```bash
beastforge objects list [--category CATEGORY] [--tag TAG ...] [--status STATUS] [--json]
```

Lists every object version in the registry, versioned and legacy.

| Flag | Type | Meaning |
|------|------|---------|
| `--category` | string | filter by `meta.category` |
| `--tag` | repeatable | filter by tag (AND) |
| `--status` | `active` \| `superseded` \| `all` | default `all`; derived from the catalog when present |
| `--json` | flag | machine-readable output |

Human output: one line per version, `name@version  category  status  description`.

JSON:

```json
{
  "schema_version": "1",
  "tool_version": "0.6.0",
  "status": "ok",
  "objects": [
    {
      "name": "cart",
      "version": "1.0.0",
      "category": "prop",
      "status": "active",
      "declared": true,
      "versioned": true,
      "path": "library/objects/cart/1.0.0.yaml",
      "description": "A flat-bed cart with four spoked wheels and a crate.",
      "tags": ["cart", "vehicle"]
    }
  ],
  "warnings": ["object-interface-undeclared: library/props/barrel.yaml"]
}
```

Exit: `0` even when there are warnings; `3` only if the scan itself fails
fatally (e.g. the library root is unreadable, `IOFailure`).

---

## 2. `beastforge objects show`

```bash
beastforge objects show NAME[@VERSION] [--json]
```

Shows the interface, sockets, sub-objects, instances, motion channels and
available versions of one object.

- Without `@VERSION`, shows the highest available version and lists all versions.
- With `@VERSION`, shows exactly that version (`NotFoundError`, exit `4`, if the
  pin does not exist).

Human output is a short structured report:

```text
cart@1.0.0  prop  active
  origin    [0.0, 0.25, 0.0] m
  bounds    min [-0.70, 0.00, -0.55]  max [0.70, 0.62, 0.55] m
  axes      up Y  forward -Z  unit m
  sockets   axle-front-left, axle-front-right, axle-rear-left, axle-rear-right
  subobjects bed, side-left, side-right
  instances  wheel-front-left -> wheel@1.0.0 (socket)
             wheel-front-right -> wheel@1.0.0 (socket)
             crate -> wooden-crate@1.1.0 (bone)
  motion     wheel-front-left/roll  spin  axis [1, 0, 0]  180.0 deg/s
  versions   1.0.0 (active)
```

JSON:

```json
{
  "schema_version": "1",
  "tool_version": "0.6.0",
  "status": "ok",
  "object": {
    "name": "cart",
    "version": "1.0.0",
    "declared": true,
    "origin": [0.0, 0.25, 0.0],
    "bounds": {"min": [-0.7, 0.0, -0.55], "max": [0.7, 0.62, 0.55]},
    "up": "Y",
    "forward": "-Z",
    "unit": "m",
    "sockets": [{"name": "axle-front-left", "target": "root", "offset": [-0.6, 0.0, -0.35]}],
    "subobjects": [{"id": "bed", "primitive": 0}],
    "instances": [{"name": "wheel-front-left", "object": "wheel@1.0.0", "mode": "socket"}],
    "motion": [{"address": "wheel-front-left/roll", "kind": "spin", "axis": [1, 0, 0], "defaultRate": 180.0}],
    "versions": ["1.0.0"]
  }
}
```

Exit: `0` on success; `4` when the object or version is not found.

---

## 3. `beastforge objects package`

```bash
beastforge objects package NAME@VERSION [-o DIR] [--force] [--dry-run] [--json]
```

Builds the package tree and the deterministic archive (see
[`package.md`](./package.md)).

| Flag | Default | Meaning |
|------|---------|---------|
| `-o`, `--output` | `dist/packages` | package root |
| `--force` | off | overwrite an existing package |
| `--dry-run` | off | print the plan and hashes, write nothing |
| `--json` | off | machine-readable result |

Without `--force`, an existing directory or archive is `output-exists`, exit `3`.
A gate failure writes nothing (`FR-022`).

JSON:

```json
{
  "schema_version": "1",
  "tool_version": "0.6.0",
  "status": "ok",
  "package": {
    "object": "cart@1.0.0",
    "directory": "dist/packages/cart/1.0.0",
    "archive": "dist/packages/cart/1.0.0/cart-1.0.0.zip",
    "fingerprint": "9c1f…",
    "manifest_sha256": "4a02…",
    "package_sha256": "e5aa…",
    "files": [
      {"path": "LICENCE", "sha256": "…", "bytes": 1071},
      {"path": "manifest.json", "sha256": "…", "bytes": 8123},
      {"path": "model.glb", "sha256": "…", "bytes": 245760},
      {"path": "provenance.json", "sha256": "…", "bytes": 734},
      {"path": "recipe.yaml", "sha256": "…", "bytes": 3120},
      {"path": "thumbnail.png", "sha256": "…", "bytes": 41233}
    ]
  }
}
```

Exit: `0` success; `3` gate failure or existing output; `4` unknown object.

---

## 4. `beastforge objects adopt`

```bash
beastforge objects adopt NAME [--version VERSION] [--dry-run] [--force]
```

Writes a **draft** `object:` block into a recipe from its current build, for the
author to review and commit.

- Without `--version`, adopts the highest version of `NAME`.
- The block is inserted in canonical position (after `meta`, before `skeleton`).
- The draft is marked with a comment: `# drafted by beastforge objects adopt; review before committing`.
- `--dry-run` prints the block to stdout and writes nothing.
- Without `--force`, a recipe that already declares `object:` is left unchanged
  (`object-interface-declared`, exit `3`).
- Adopt never edits geometry, never bumps the version, and never updates the
  catalog.

Exit: `0` written (or printed under `--dry-run`); `3` already declared or gate
failure; `4` unknown object.

---

## 5. `beastforge objects withdraw`

```bash
beastforge objects withdraw NAME@VERSION [--dry-run] [--json]
```

Removes a published version **only if nothing references it**.

1. Read the catalog.
2. Collect every recursive `instances[].object` pin.
3. If the target is referenced, refuse with `object-referenced` (exit `3`) and
   list the referrers.
4. If the target is the highest active version of a name, refuse while the object
   is catalogued (exit `3`); publish a replacement first.
5. Otherwise delete the source file and rebuild the catalog.

`--dry-run` reports the plan without deleting. There is no `--force`: the whole
point is that a referenced version cannot vanish.

Exit: `0` withdrawn; `3` refused; `4` unknown object.

---

## 6. `beastforge catalog build`

```bash
beastforge catalog build [--check] [--json]
```

Rebuilds every catalogued object, recomputes fingerprints, writes
`library/catalog.json`, and writes packages and thumbnails to the package root.

| Flag | Meaning |
|------|---------|
| `--check` | build in memory and compare with the committed catalog; write nothing |
| `--json` | machine-readable result |

`--check` exits `3` on any difference (`catalog-entry-missing`,
`catalog-entry-extra`, `catalog-fingerprint-mismatch`). A full build reports
per-object progress on stderr; `--quiet` suppresses it and `--json` keeps stdout
clean.

JSON:

```json
{
  "schema_version": "1",
  "tool_version": "0.6.0",
  "status": "ok",
  "catalog": "library/catalog.json",
  "objects": 12,
  "warnings": 2,
  "changed": ["cart@1.0.0", "wheel@1.0.0"],
  "findings": []
}
```

Exit: `0` success (with or without `--check` when nothing differs); `3` drift
under `--check` or a gate failure.

---

## 7. `beastforge catalog verify`

```bash
beastforge catalog verify [NAME[@VERSION] ...] [--json]
```

The CI gate (FR-018). Reads the committed catalog, rebuilds every entry (or only
the named ones), and compares the fingerprint, manifest hash and full entry.

- Emits one `catalog-fingerprint-mismatch` per differing object; never stops at
  the first.
- Exits `3` on any mismatch, `0` when every entry matches.
- Exits `4` when a named object is not in the catalog.

JSON:

```json
{
  "schema_version": "1",
  "tool_version": "0.6.0",
  "status": "drift",
  "checked": 12,
  "findings": [
    {
      "code": "catalog-fingerprint-mismatch",
      "severity": "error",
      "location": {"recipe": "library/objects/cart/1.0.0.yaml", "path": "catalog.objects[cart@1.0.0].fingerprint"},
      "message": "cart@1.0.0 rebuilt to a different GLB.",
      "expected": "9c1f…",
      "actual": "0b7e…",
      "remedy": "Review the change, then run `beastforge catalog build` and commit the catalog."
    }
  ]
}
```

---

## 8. Exit codes

Reuses the documented set (`cli:exit-codes`, `cli:errors`):

| Code | Meaning |
|------|---------|
| `0` | success |
| `1` | unexpected/internal failure (`IOFailure`) |
| `2` | usage error (unknown flag, malformed `name@version`) |
| `3` | validation error, gate failure, fingerprint drift, refused withdrawal, existing output |
| `4` | object, version or catalog entry not found |
| `130` | interrupted |

---

## 9. Help and discovery

- Every command has a one-line summary and a docstring; `--help` prints usage to
  stdout and exits `0` (`cli:help`).
- `docs/cheatsheet-cli.md` gains `## objects` and `## catalog` sections in the same
  style as `## parts` and `## validate`.
- The root `--help` lists both groups.
- `beastforge about` gains a one-line mention of composable objects and packages.
- No command prompts unless it must; `-n`/`--no-interaction` guarantees no prompt
  (`cli:interactivity`).

---

## 10. Examples

```bash
# discover
beastforge objects list
beastforge objects list --category prop --json
beastforge objects show cart
beastforge objects show wheel@1.0.0 --json

# author
beastforge objects adopt wooden-crate --dry-run
beastforge objects adopt wooden-crate
beastforge validate cart

# publish
beastforge catalog build
beastforge catalog verify
beastforge objects package cart@1.0.0
beastforge objects package cart@1.0.0 --dry-run --json

# retire
beastforge objects withdraw wheel@0.9.0 --dry-run
```
