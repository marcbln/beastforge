# Contract — Object package

**Feature**: `006-composable-object-library` | **Status**: normative

A package is the distributable unit of one object version. It lets a consumer use
the object **without the source repository, without running the generator, and
without a network call at build time**.

---

## 1. Layout

```text
dist/packages/<name>/<version>/
├── recipe.yaml          # canonical authored document
├── model.glb            # the built artifact
├── manifest.json        # the consumer contract (1.3)
├── thumbnail.png        # deterministic three-quarter preview
├── LICENCE              # MIT text
└── provenance.json      # build inputs and hashes

dist/packages/<name>/<version>/<name>-<version>.zip
```

The directory is convenient for local inspection. The `.zip` is the single file a
consumer downloads. Both are produced from the same bytes.

---

## 2. File rules

### 2.1 `recipe.yaml`

- The canonical YAML of the authored document, as parsed by `yaml.safe_load`.
- `meta.name` and `meta.version` match the package name and version.
- No paths, absolute paths, timestamps or environment values are added.
- Serialized with the project's canonical YAML settings (sorted keys, block style,
  two-space indent, trailing newline).

### 2.2 `model.glb`

- Exactly the bytes `build_glb` produces for this object.
- `sha256(model.glb)` is the package `fingerprint`.
- Contains the parent mesh/skeleton/animations and every instance subtree.
- Contains no motion track (ADR 261206-15).

### 2.3 `manifest.json`

- Canonical JSON, trailing newline.
- `sha256(manifest.json)` is published in the catalog and provenance.
- Schema 1.3; see [`manifest-additions.md`](./manifest-additions.md).

### 2.4 `thumbnail.png`

- Rendered by the CPU rasterizer (`showroom/raster.py`) at a fixed size.
- Fixed view (three-quarter), fixed rest pose, fixed light and background.
- Pure function of the built object: two builds produce identical PNG bytes.
- 512×512, RGBA, PNG, no metadata chunks (no time, no text).

### 2.5 `LICENCE`

- The repository `LICENSE` text, copied verbatim.
- The repository declares MIT in `pyproject.toml`; `LICENSE` must exist before a
  package can be built (`package-licence-missing`).
- The manifest does not embed the licence text; `provenance.json` records the
  SPDX identifier `MIT`.

### 2.6 `provenance.json`

```json
{
  "schemaVersion": "1.0",
  "object": "cart@1.0.0",
  "fingerprint": "9c1f…",
  "manifestSha256": "4a02…",
  "recipeSha256": "b7d3…",
  "buildDigest": "1e77…",
  "toolVersion": "0.6.0",
  "texforgeVersion": "0.4.1",
  "licence": "MIT",
  "instances": [
    {
      "path": "wheel-front-left",
      "object": "wheel@1.0.0",
      "fingerprint": "3f2a…",
      "recipeSha256": "aa10…"
    }
  ]
}
```

| Field | Type | Notes |
|-------|------|-------|
| `schemaVersion` | `"1.0"` | |
| `object` | `name@version` | |
| `fingerprint` | sha256 | GLB hash |
| `manifestSha256` | sha256 | |
| `recipeSha256` | sha256 | canonical build digest (recipe + presets + instances) |
| `buildDigest` | sha256 | the digest used to derive the run seed |
| `toolVersion` | semver | `beastforge.__version__` |
| `texforgeVersion` | string | `texforge_version()` |
| `licence` | string | `MIT` |
| `instances` | `{path, object, fingerprint, recipeSha256}[]` | sorted by `path` |

No wall clock, hostname, user, working directory or environment value is recorded.

---

## 3. Archive determinism

The `.zip` is built with Python's stdlib `zipfile`:

| Property | Value |
|----------|-------|
| Compression | `ZIP_STORED` (no deflate) |
| Entries | exactly the six files above, sorted by path |
| Timestamp | `(1980, 1, 1, 0, 0, 0)` for every entry |
| External attributes | `0644 << 16` |
| Create system | `3` (Unix) |
| Extra fields | none |
| Comment | none |

`ZIP_STORED` is deliberate:

- The GLB already embeds PNG textures, so deflate buys little.
- Deflate output can vary across zlib builds, which would break byte identity.
- No new dependency is required; `zstd` is the repository's preferred compressor,
  but Python 3.12 has no stdlib zstd writer and adding one is not justified for a
  marginal size win.
- Zip is readable on every target OS without extra tooling.

A unit test builds the same package twice and asserts identical archive bytes.

---

## 4. Naming and tags

- Local directory: `<output>/<name>/<version>/` (default `dist/packages/<name>/<version>/`).
- Release directory (catalog-relative): `objects/<name>/<version>/`.
- Archive: `<name>-<version>.zip`.
- Release tag: `objects/<name>@<version>`.
- Release assets: the archive, `thumbnail.png`, `manifest.json`, `provenance.json`.

The release workflow maps the local package root onto the `objects/` namespace;
the catalog records release paths, never absolute filesystem paths.

`name` is a lowercase identifier; `version` is `MAJOR.MINOR.PATCH`. The tag uses
`@` between name and version to match the reference grammar.

---

## 5. Build command

```bash
beastforge objects package wooden-crate@1.1.0 -o dist/packages
```

1. Resolve the exact version.
2. Resolve instances recursively and build the GLB and manifest.
3. Run the full gate; on any error write nothing (`FR-022`).
4. Render the thumbnail.
5. Write the six files into a sibling staging directory.
6. Verify each hash, then `os.replace` the directory into place.
7. Build the archive in staging, verify its hash, then `os.replace` it.

Flags:

| Flag | Meaning |
|------|---------|
| `-o`, `--output` | package root (default `dist/packages`) |
| `--force` | overwrite an existing package directory/archive |
| `--dry-run` | print the plan, write nothing |
| `--json` | machine-readable result |

Without `--force`, an existing package is `output-exists` (exit 3). A partial
package is never left behind: staging is removed on failure.

---

## 6. Verification

A consumer can verify a package without beastforge:

1. `sha256(model.glb)` equals `provenance.fingerprint`.
2. `sha256(manifest.json)` equals `provenance.manifestSha256`.
3. The archive's entry hashes match `provenance` (optional; the archive is the
   download unit).
4. `manifest.object` and `manifest.instances[].fingerprint` match the catalog.

`beastforge catalog verify` performs the same checks for every catalogued object
against a fresh build.

---

## 7. What a package does not contain

- No build cache, no `.pyc`, no staging directories.
- No source presets or sibling objects; the GLB and manifest are self-contained.
- No binaries committed to the repository; packages are release artifacts.
- No network references; every texture is embedded in the GLB.
