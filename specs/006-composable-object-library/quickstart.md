# Quickstart — Composable Object Library

**Feature**: `006-composable-object-library` | **Date**: 2026-12-06

A runnable validation guide. Each scenario is a command with an expected
outcome, so an implementer or reviewer can prove the feature works without
reading the source. No implementation code appears here.

The commands below exist once the feature is implemented; before that, they are
the acceptance tests for it.

---

## 0. Prerequisites

```bash
# from the repository root
uv sync
beastforge version            # prints a version, exits 0
beastforge validate           # the current library still validates
```

Expected: `validate` reports `valid` and exits `0`. Feature 006 must not change
this (SC-007).

---

## 1. US1 — Compose an object from library objects

### 1.1 The three-object composite

```bash
beastforge validate cart
beastforge render cart -o dist
```

Expected:

- `validate cart` exits `0`.
- `render cart` writes `dist/cart.glb` and `dist/cart.manifest.json`.
- The manifest is `schemaVersion: "1.3"` and lists five instances (four wheels,
  one crate) plus one `motionChannels` entry per wheel.

### 1.2 Children are present, named and separately addressable

```bash
beastforge objects show cart --json
```

Expected: `object.subobjects` lists the cart's own primitives; `object.instances`
lists `wheel-front-left`, `wheel-front-right`, `wheel-rear-left`,
`wheel-rear-right`, `crate`, each with a pinned `object` version and an attach
mode.

### 1.3 Two placements of one object

```bash
beastforge objects show cart --json | jq '[.object.instances[] | select(.object | startswith("wheel@"))] | length'
```

Expected: `4`. All four wheels pin the same version and differ only by placement
(and, if authored, phase).

### 1.4 A missing version fails loudly and writes nothing

```bash
cp library/objects/cart/1.0.0.yaml /tmp/cart-missing.yaml
# change one instance to object: "wheel@9.9.9"
rm -rf /tmp/bf-check
beastforge render /tmp/cart-missing.yaml -o /tmp/bf-check
```

Expected:

- exit `3`
- one finding `instance-version-missing` naming `wheel@9.9.9` and the available
  versions
- `/tmp/bf-check` is absent or empty: no partial GLB or manifest (FR-022)

### 1.5 Inspect the GLB subtree structure

```bash
python - <<'PY'
import json, struct, pathlib
data = pathlib.Path("dist/cart.glb").read_bytes()
n, _ = struct.unpack("<II", data[12:20])
doc = json.loads(data[20:20 + n])
names = [node.get("name", "") for node in doc["nodes"]]
print(len(doc.get("skins", [])), "skins")
print(sorted(n for n in names if n.startswith("wheel-front-left")))
PY
```

Expected:

- one skin per object (parent + each instance), not one merged skin
- nodes named `wheel-front-left/...` exist as their own subtree
- no animation channel targets any instance node

---

## 2. US2 — Consume a catalogued object without the source repository

### 2.1 Build the catalog and a package

```bash
beastforge catalog build
beastforge objects package wooden-crate@1.1.0 -o /tmp/bf-packages
```

Expected:

- `library/catalog.json` is written (or unchanged when nothing differs)
- `/tmp/bf-packages/wooden-crate/1.1.0/` contains exactly
  `recipe.yaml`, `model.glb`, `manifest.json`, `thumbnail.png`, `LICENCE`,
  `provenance.json`
- `/tmp/bf-packages/wooden-crate/1.1.0/wooden-crate-1.1.0.zip` exists

### 2.2 The package is self-contained

```bash
cd /tmp && mkdir -p bf-consumer && cd bf-consumer
unzip -o /tmp/bf-packages/wooden-crate/1.1.0/wooden-crate-1.1.0.zip
python - <<'PY'
import hashlib, json, pathlib
root = pathlib.Path(".")
prov = json.loads((root / "provenance.json").read_text())
glb = (root / "model.glb").read_bytes()
manifest = (root / "manifest.json").read_bytes()
assert hashlib.sha256(glb).hexdigest() == prov["fingerprint"]
assert hashlib.sha256(manifest).hexdigest() == prov["manifestSha256"]
print("verified", prov["object"], prov["licence"])
PY
```

Expected: `verified wooden-crate@1.1.0 MIT`, with no access to the beastforge
source tree.

### 2.3 Detach a declared sub-object

```bash
python - <<'PY'
import json, pathlib
manifest = json.loads(pathlib.Path("manifest.json").read_text())
subs = manifest["object"]["subobjects"]
print(subs[0])
PY
```

Expected: an entry `{"id": "<board-name>", "primitive": <index>}`. Taking that
primitive from the mesh yields exactly the authored board; no name parsing and
no mesh surgery (SC-004).

### 2.4 A geometry change without a version bump is rejected

```bash
# edit the recipe's geometry in a scratch copy, keep the version
cp library/objects/wooden-crate/1.1.0.yaml /tmp/crate-edit.yaml
# ... change a box size in /tmp/crate-edit.yaml ...
beastforge validate /tmp/crate-edit.yaml
```

Expected: the gate passes locally, but `beastforge catalog verify` reports
`catalog-fingerprint-mismatch` for `wooden-crate@1.1.0` until the version is
bumped and the catalog rebuilt.

### 2.5 Fingerprints match the artifact

```bash
beastforge catalog verify wooden-crate@1.1.0
```

Expected: exit `0`, and the recorded fingerprint equals `sha256(model.glb)`.

---

## 3. US3 — Drive motion from the runtime

### 3.1 Preview turns at the default rate

```bash
beastforge view --export /tmp/bf-view
```

Expected: open the exported page; the cart's wheels turn at their declared
`default_rate` with no runtime input. The turret dome yaws and the mech
propellers spin.

### 3.2 Change the rate without re-baking

A consumer owns the rate because the channel is a control, not baked data:

```bash
sha256sum dist/cart.glb dist/cart.manifest.json
# in the consumer, set the channel rate for wheel-front-left/roll to 360 deg/s
# and evaluate angle(t) = phase + rate * t on global time
sha256sum dist/cart.glb dist/cart.manifest.json
```

Expected: the wheel turns twice as fast, and both hashes are unchanged. The GLB
and manifest on disk are untouched; no rebuild occurs (SC-005).

### 3.3 No snap across a loop

```bash
beastforge showroom cart
```

Expected: the `motion` frame shows continuous rotation across the clip loop with
no visible jump. Because motion is `angle(t)` on global time, there is no loop
boundary to snap at.

### 3.4 Phase is exactly as authored

```bash
beastforge objects show cart --json | jq '.object.motion'
```

Expected: each channel reports the authored `phase`. Two wheels with different
phases are visibly offset at `t = 0` and stay offset.

### 3.5 Motion is not baked

```bash
python - <<'PY'
import json, struct, pathlib
data = pathlib.Path("dist/cart.glb").read_bytes()
n, _ = struct.unpack("<II", data[12:20])
doc = json.loads(data[20:20 + n])
targets = {c["target"]["node"] for a in doc.get("animations", []) for c in a["channels"]}
print("animated nodes:", len(targets))
PY
```

Expected: no node under `wheel-*` is in `targets`. Motion lives only in the
manifest (FR-014).

---

## 4. US4 — Trust the library uniformly

### 4.1 Every catalogued object declares its interface

```bash
beastforge catalog build --check
beastforge objects list --json | jq '[.objects[] | select(.declared == false)] | length'
```

Expected:

- `catalog build --check` exits `0` (the committed catalog matches)
- the count is `0` for catalogued objects; legacy assets may still appear as
  warnings

### 4.2 A declared sub-object that is not built fails

```bash
cp library/objects/cart/1.0.0.yaml /tmp/cart-bad.yaml
# add a name to object.subobjects that no box/surface/part produces
beastforge validate /tmp/cart-bad.yaml
```

Expected: exit `3`, one `subobject-mismatch` with `kind: extra` and the offending
ID.

### 4.3 A built piece that is not declared fails

```bash
# remove an entry from object.subobjects in the scratch copy
beastforge validate /tmp/cart-bad.yaml
```

Expected: exit `3`, `subobject-mismatch` with `kind: missing` and the built ID.

### 4.4 Legacy assets warn, not fail

```bash
beastforge validate library/props/riot-rod.yaml
```

Expected: exit `0`, with `object-interface-undeclared` (warning). `--strict`
promotes it to an error once migration is complete.

---

## 5. US5 — Retire an object version safely

### 5.1 Publish a newer version; the old one stays resolvable

```bash
# add library/objects/wooden-crate/1.2.0.yaml
beastforge catalog build
beastforge objects list --json | jq '.objects[] | select(.name == "wooden-crate")'
beastforge objects show wooden-crate@1.1.0 --json
beastforge objects package wooden-crate@1.1.0 -o /tmp/bf-old
```

Expected:

- `1.1.0` has `status: "superseded"`, `supersededBy: "1.2.0"`
- `1.2.0` has `status: "active"`
- `objects show wooden-crate@1.1.0` still resolves, and its package still builds

### 5.2 Withdrawal is refused while referenced

```bash
beastforge objects withdraw wheel@1.0.0
```

Expected: exit `3`, `object-referenced`, listing `cart@1.0.0` as the referrer.
Nothing is deleted.

### 5.3 Withdrawal succeeds when unreferenced

```bash
beastforge objects withdraw wooden-crate@1.1.0 --dry-run
```

Expected (after `cart` is updated to `wooden-crate@1.2.0`): the plan lists the
file to delete and exits `0` without deleting. Without `--dry-run`, the file is
deleted and the catalog rebuilt.

---

## 6. Determinism (SC-006, FR-021)

### 6.1 Two builds are byte-identical

```bash
rm -rf /tmp/bf-a /tmp/bf-b
beastforge render cart -o /tmp/bf-a
beastforge render cart -o /tmp/bf-b
cmp /tmp/bf-a/cart.glb /tmp/bf-b/cart.glb
cmp /tmp/bf-a/cart.manifest.json /tmp/bf-b/cart.manifest.json
```

Expected: both `cmp` calls are silent and exit `0`.

### 6.2 Two packages are byte-identical

```bash
rm -rf /tmp/pkg-a /tmp/pkg-b
beastforge objects package cart@1.0.0 -o /tmp/pkg-a
beastforge objects package cart@1.0.0 -o /tmp/pkg-b
cmp /tmp/pkg-a/cart/1.0.0/cart-1.0.0.zip /tmp/pkg-b/cart/1.0.0/cart-1.0.0.zip
```

Expected: identical archive bytes (fixed timestamps, sorted entries,
`ZIP_STORED`).

### 6.3 Ten rebuilds keep the fingerprint

```bash
for i in $(seq 1 10); do
  beastforge render cart -o "/tmp/bf-10-$i" >/dev/null
  sha256sum "/tmp/bf-10-$i/cart.glb"
done | awk '{print $1}' | sort -u | wc -l
```

Expected: `1`.

---

## 7. Defect corpus (FR-022)

Each case must produce one stable finding, exit `3`, and write nothing.

| Case | How to trigger | Expected code |
|------|----------------|---------------|
| self-reference | `cart` references `cart@1.0.0` | `instance-cycle` |
| indirect cycle | `a → b → a` | `instance-cycle` |
| too deep | five nested levels | `instance-depth-exceeded` |
| duplicate instance name | two `name: wheel` | `instance-duplicate-name` |
| bad reference | `object: wheel` (no `@`) | `instance-reference-invalid` |
| unknown object | `object: hoverboard@1.0.0` | `instance-object-missing` |
| unknown version | `object: wheel@9.9.9` | `instance-version-missing` |
| undeclared target | target has no `object:` | `instance-object-undeclared` |
| bad attach | `{mode: world, socket: x}` | `instance-attach-invalid` |
| missing socket | `socket: nope` | `instance-attach-missing` |
| unknown override | `overrides: {nope: 1}` | `instance-override-unknown` |
| override type | `overrides: {spokes: "eight"}` | `instance-override-type` |
| override range | `overrides: {spokes: 999}` | `instance-override-range` |
| subobject extra | declare a name not built | `subobject-mismatch` (`extra`) |
| subobject missing | omit a built name | `subobject-mismatch` (`missing`) |
| subobject duplicate | repeat a name | `subobject-mismatch` (`duplicate`) |
| subobject reordered | swap two names | `subobject-mismatch` (`reordered`) |
| orientation | `up: Z` | `object-orientation-unsupported` |
| unit | `unit: cm` | `object-unit-unsupported` |
| origin outside bounds | `origin: [9, 9, 9]` | `object-origin-outside-bounds` |
| bounds drift | wrong explicit bounds | `object-bounds-mismatch` |
| motion axis | `axis: [1, 1, 0]` | `instance-motion-axis-invalid` |
| motion rate | `default_rate: 0` | `instance-motion-rate-invalid` |
| motion amplitude | `spin` with `amplitude` | `instance-motion-amplitude-invalid` |
| fingerprint drift | edit geometry, keep version | `catalog-fingerprint-mismatch` |
| referenced withdrawal | withdraw a pinned version | `object-referenced` |

Run the automated equivalent:

```bash
uv run pytest tests/defect_corpus -q
```

Expected: every case asserts its code and that no output directory was created.

---

## 8. Regression (SC-007)

```bash
beastforge validate
uv run pytest -q
uv run ruff check .
uv run mypy src
```

Expected: the whole existing library still validates and renders; no new
failures; goldens regenerated only where the additive manifest/GLB change
requires it.

---

## 9. First-time consumer (SC-003, SC-008)

A reviewer who has never seen the source should be able to:

1. open `library/catalog.json`
2. pick `wooden-crate@1.1.0`
3. download/expand its package
4. place it by `object.origin`, read `bounds`, attach at a `socket`, detach a
   `subobject`, and drive `motion`

…in under five minutes, using only the catalog and the package's `manifest.json`.
