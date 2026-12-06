# Contract — Finding codes

**Feature**: `006-composable-object-library` | **Status**: normative

Every failure mode reports a stable code. Codes are grouped by area, extend
`model/findings.py::FINDING_CODES`, and follow the existing shape:

```json
{
  "code": "instance-cycle",
  "severity": "error",
  "location": {"recipe": "library/objects/cart/1.0.0.yaml", "path": "instances[0].object"},
  "message": "Instance 'crate' resolves back to cart@1.0.0.",
  "expected": "an acyclic object reference chain",
  "actual": ["cart@1.0.0", "crate@1.0.0", "cart@1.0.0"],
  "remedy": "Remove the reference that closes the cycle."
}
```

- `severity` is `error` or `warning`.
- `error` blocks the build; nothing is written (FR-022).
- `warning` is reported and the build continues.
- `suggestion` is added only when a nearest-name match exists.

---

## 1. Object interface (`objects`)

| Code | Severity | Trigger | Expected / actual | Remedy |
|------|----------|---------|-------------------|--------|
| `object-interface-undeclared` | warning (error under `--strict`) | recipe has no `object:` block | expected: a declared interface; actual: none | Run `beastforge objects adopt <name>` and commit the block |
| `object-interface-declared` | error | `objects adopt` targets a recipe that already declares `object:` | expected: a recipe without an interface; actual: the existing block | Pass `--force` only after deleting the block, or edit by hand |
| `object-file-invalid` | warning | file unreadable, malformed, or name/version disagree with the path | expected: a valid object document; actual: the parse error | Fix the file; see `beastforge objects list --json` warnings |
| `object-duplicate-name` | error at publish; warning at scan | the same `(name, version)` is provided by two files | expected: one source per identity; actual: the paths | Remove or rename one source |
| `object-name-shadowed` | warning | a name exists both under `objects/` and in a flat category directory | expected: one source per name; actual: the legacy path | Remove the flat file once the name is promoted |
| `object-origin-invalid` | error | origin is non-finite or not three numbers | expected: a finite `[x, y, z]`; actual: the value | Correct `object.origin` |
| `object-origin-outside-bounds` | error | origin lies outside the computed/declared AABB (1e-4 tolerance) | expected: origin inside bounds; actual: origin + bounds | Move the origin or fix the geometry |
| `object-orientation-unsupported` | error | `up` is not `Y` or `forward` is not `-Z` | expected: `Y` / `-Z`; actual: the value | Use the supported orientation |
| `object-unit-unsupported` | error | `unit` is not `m` | expected: `m`; actual: the value | Author in metres |
| `object-bounds-invalid` | error | explicit bounds non-finite or `min > max` | expected: finite `min <= max`; actual: the value | Correct the bounds |
| `object-bounds-mismatch` | error | explicit bounds differ from the computed AABB by more than 1e-4 m | expected: computed AABB; actual: declared | Update the declaration or use `bounds: auto` |
| `subobject-mismatch` | error | declared `subobjects[]` and built primitives differ | `kind`: `missing` \| `extra` \| `duplicate` \| `reordered`; `expected`: built order; `actual`: declared | Reconcile the list; bump the version |

`subobject-mismatch` details:

- `missing` — a built primitive has no declared entry.
- `extra` — a declared entry has no built primitive.
- `duplicate` — the same ID appears twice.
- `reordered` — same set, different order.

The finding's `actual` carries `{kind, missing: [...], extra: [...], duplicates:
[...], reordered: [...]}` so a fix does not require guessing.

---

## 2. Spatial instances (`instances`)

| Code | Severity | Trigger | Expected / actual | Remedy |
|------|----------|---------|-------------------|--------|
| `instance-duplicate-name` | error | two instances share a name in one recipe | expected: unique names; actual: the name | Rename one instance |
| `instance-reference-invalid` | error | `object` is not `name@MAJOR.MINOR.PATCH` | expected: the reference grammar; actual: the value | Use `name@1.2.3` |
| `instance-object-missing` | error | name not in the object registry | expected: a known object; actual: the name | Run `beastforge objects list` |
| `instance-object-undeclared` | error | target exists but has no `object:` block | expected: a declared interface; actual: none | Adopt the target first |
| `instance-version-missing` | error | name exists but not at the pinned version | expected: available versions; actual: the pin | Pin an available version |
| `instance-cycle` | error | a reference repeats on the current resolution path | expected: an acyclic chain; actual: the chain | Remove the closing reference |
| `instance-depth-exceeded` | error | nesting depth exceeds `budgets.max_instance_depth` | expected: `<= max`; actual: the depth | Flatten the composition or raise the budget |
| `instance-attach-invalid` | error | mode/value mismatch (`world` with `socket`, `socket` without `socket`, etc.) | expected: a consistent attachment; actual: the object | Fix `attach` |
| `instance-attach-missing` | error | `socket`/`bone` target not declared on the parent | expected: a declared target; actual: the name | Add the socket/bone or fix the name |
| `instance-override-unknown` | error | override key is not a declared child param | expected: declared params; actual: the key | Remove or correct it; a suggestion is added |
| `instance-override-type` | error | override value has the wrong type | expected: the declared type; actual: the value | Correct the value |
| `instance-override-range` | error | override value is outside `min`/`max` or `values` | expected: the range; actual: the value | Correct the value |
| `instance-interface-mismatch` | error | child `up`/`forward`/`unit` differs from the parent | expected: the parent's interface; actual: the child's | Re-author or convert the child |
| `instance-motion-duplicate` | error | two motion channels share a name on one instance | expected: unique names; actual: the name | Rename one channel |
| `instance-motion-axis-invalid` | error | axis is non-finite or not unit length (1e-6) | expected: a unit vector; actual: the value | Normalize the axis |
| `instance-motion-rate-invalid` | error | rate is non-finite, zero, or `<= 0` for `oscillate` | expected: a valid rate; actual: the value | Use a non-zero rate (Hz > 0 for oscillate) |
| `instance-motion-amplitude-invalid` | error | `amplitude` missing for `oscillate`, present for `spin`/`yaw`, or non-positive | expected: positive amplitude only for oscillate; actual: the value | Fix the channel |
| `instance-motion-phase-invalid` | error | phase is non-finite | expected: finite degrees; actual: the value | Use a finite phase |

---

## 3. Catalog (`catalog`)

| Code | Severity | Trigger | Expected / actual | Remedy |
|------|----------|---------|-------------------|--------|
| `catalog-schema-invalid` | error | catalog is not a valid 1.x document | expected: the schema; actual: the problem | Regenerate with `beastforge catalog build` |
| `catalog-schema-unsupported` | error | catalog major is not `1` | expected: `1.x`; actual: the version | Upgrade beastforge |
| `catalog-fingerprint-mismatch` | error | fresh build hash differs from the entry | expected: recorded fingerprint; actual: fresh | Rebuild and commit the catalog, or fix the regression |
| `catalog-entry-missing` | error | an object exists in the library but not in the catalog | expected: an entry; actual: none | Run `beastforge catalog build` |
| `catalog-entry-extra` | error | the catalog lists an object that no longer builds | expected: a source object; actual: the entry | Withdraw or restore the object |
| `object-referenced` | error | withdrawal target is pinned by a catalogued object | expected: no referrers; actual: the referrer paths | Keep the version or update the referrers |

`catalog verify` emits one `catalog-fingerprint-mismatch` per object with
`expected`/`actual` hashes; it never stops at the first mismatch.

---

## 4. Package (`package`)

| Code | Severity | Trigger | Expected / actual | Remedy |
|------|----------|---------|-------------------|--------|
| `package-licence-missing` | error | repository `LICENSE` is absent | expected: a licence file; actual: none | Add `LICENSE` (MIT) |
| `package-incomplete` | error | a required package file is missing or has the wrong hash | expected: the six files; actual: the missing/mismatched list | Rebuild the package |

---

## 5. Severity policy

- **Error**: the artifact is not written. This covers every structural, interface,
  reference, motion and catalog-fingerprint problem.
- **Warning**: the artifact is written and the problem is reported. Warnings are
  `object-interface-undeclared`, `object-name-shadowed`, and the scan-level
  `object-file-invalid` / `object-duplicate-name` (a malformed or duplicate file
  is skipped so it cannot hide the rest of the library). FR-020 requires
  incremental migration, so legacy assets warn until they are adopted.
- `--strict` promotes `object-interface-undeclared` to an error. CI runs strict
  once the catalog is complete.

---

## 6. Exit codes

| Situation | Exit |
|-----------|------|
| success | 0 |
| usage error | 2 |
| validation error, fingerprint drift, withdrawal refused | 3 |
| object/version not found | 4 |
| internal/unexpected failure | 1 |
