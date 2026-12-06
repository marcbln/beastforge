# Feature Specification: Composable Object Library

**Feature Branch**: `006-composable-object-library`

**Created**: 2026-12-06

**Status**: Draft

**Input**: User description: "i want a high-quality library of 3d objects ... so these 3d objects should be reusable ... and composed of other 3d objects ... spinning wheels would be nice .. also propellers etc"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Compose an object from library objects (Priority: P1)

A creator builds a cart from a hull, four wheels and a crate. They reference
existing library objects by name and version, place them, and the result
validates and renders as one asset. No new geometry code is written and no
part of the cart is modelled from scratch.

**Why this priority**: This is the requested capability. Without it the library
is a flat list of finished assets that cannot be combined, which is the state
today.

**Independent Test**: Author a three-object composite, validate it, render it,
and confirm the child objects are present, named and individually addressable in
the output.

**Acceptance Scenarios**:

1. **Given** three valid library objects, **When** a fourth object references
   them by exact version, **Then** it validates and renders with all three
   present.
2. **Given** a composed asset, **When** it is inspected, **Then** every child
   object appears as a separately named part of the output, not merged into an
   anonymous mesh.
3. **Given** an object referenced twice with different placements, **When** the
   asset renders, **Then** both placements exist and are independently named.
4. **Given** a reference to a version that does not exist, **When** the asset is
   validated, **Then** validation fails with a stable finding and nothing is
   written.

---

### User Story 2 - Consume a catalogued object without the source repository (Priority: P1)

A game developer needs the wooden crate. They look it up by name and version in
the published catalog, download the package, and instantiate it. They can also
detach its declared sub-objects — individual boards — without performing mesh
surgery.

**Why this priority**: "Reusable" only means something across a program boundary.
If an object can only be obtained by cloning and building this repository, the
library is not reusable; it is just organised.

**Independent Test**: From a machine with no copy of the source repository,
resolve one catalogued object by name and version and confirm the package
contains everything needed to use it, including a stable sub-object list.

**Acceptance Scenarios**:

1. **Given** a published catalog, **When** a consumer requests an object by name
   and version, **Then** they receive a package that identifies its origin,
   bounds, attachment points, sub-objects and provenance.
2. **Given** a downloaded package, **When** the consumer detaches a declared
   sub-object, **Then** they obtain exactly the authored geometry for it.
3. **Given** an object whose geometry changed, **When** its sub-object list did
   not change, **Then** the version must still be bumped before publishing.
4. **Given** a catalog entry, **When** it is checked against the published
   artifact, **Then** the recorded fingerprint matches the artifact bytes.

---

### User Story 3 - Drive motion from the runtime (Priority: P2)

A designer places the cart in a game. The wheels turn as the cart rolls, their
speed matching ground speed. A mech's propeller and a turret's yaw behave the
same way. In the showroom and any preview, the same objects already turn at a
sensible default rate so they do not look dead.

**Why this priority**: Static wheels make a composed object look unfinished, and
a cart whose wheels do not match its speed is visibly wrong. This is the
difference between a model and usable art.

**Independent Test**: Change a wheel's rotation rate in a running consumer
without regenerating the asset, and confirm the preview shows motion before any
override.

**Acceptance Scenarios**:

1. **Given** an object with a declared spin, **When** the asset is previewed,
   **Then** the part turns at its default rate with no runtime involvement.
2. **Given** the same asset in a running game, **When** the consumer sets a
   different rate, **Then** the part turns at the new rate without re-baking.
3. **Given** an asset with a looping animation and a spinning child, **When** the
   animation loops, **Then** the spin shows no jump or snap.
4. **Given** two placements of one wheel, **When** both turn, **Then** their
   phase relationship is exactly as authored.

---

### User Story 4 - Trust the library uniformly (Priority: P2)

A creator browses the catalog and every entry behaves the same way: it states
where its origin is, which way is up and forward, what it measures, where it can
be attached, and what can be detached. An object that does not answer those
questions is not in the catalog.

**Why this priority**: A library is only reusable if a consumer can rely on the
same interface for every entry. One object with an undocumented pivot costs more
than ten well-declared ones save.

**Independent Test**: Pick any catalogued object and confirm the interface is
complete and machine-readable, with no manual inspection of geometry required.

**Acceptance Scenarios**:

1. **Given** any catalogued object, **When** its interface is read, **Then**
   origin, orientation, unit, bounds, sockets and sub-objects are all declared.
2. **Given** an object that declares a sub-object it does not build, **When** it
   is validated, **Then** validation fails with a stable finding.
3. **Given** an object that builds a piece it does not declare, **When** it is
   is validated, **Then** validation fails with a stable finding.
4. **Given** a pre-existing library asset without a declared interface, **When**
   it is validated, **Then** it warns rather than fails, so migration is
   incremental.

---

### User Story 5 - Retire an object version safely (Priority: P3)

An author publishes a corrected version of a crate. Consumers pinning the old
version keep working; the old version is marked superseded rather than deleted,
and the catalog says which version replaced it.

**Why this priority**: Exact version pinning only pays off if old versions remain
resolvable. Deleting them turns every pinned reference into a broken build.

**Independent Test**: Publish a new version of an object, mark the previous one
superseded, and confirm both remain resolvable and the catalog recommends the
newer one.

**Acceptance Scenarios**:

1. **Given** a published object, **When** a newer version is published,
   **Then** the older version remains resolvable and is marked superseded by the
   newer.
2. **Given** an object still referenced by another object, **When** it is
   withdrawn, **Then** the withdrawal is refused with a stable finding.

---

### Edge Cases

- An object references itself, directly or through a chain.
- Composition nests deeper than the permitted depth.
- Two instances share a name within one parent.
- An instance attaches to a socket or bone that the parent does not declare.
- An override patches a parameter the child does not declare.
- An animated character is referenced as a child of a static object.
- An object authored in a different unit or up-axis is referenced.
- A catalogued object is removed or its fingerprint drifts between builds.
- A sub-object list is declared in a different order than the geometry.
- A consumer ignores declared motion channels entirely.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every library object MUST have a unique name and a semantic
  version, and every reference MUST pin an exact version.
- **FR-002**: Every library object MUST declare its origin, up direction, forward
  direction, unit, bounds, sockets and sub-objects.
- **FR-003**: Objects MUST be composable from other objects, and a composed
  object MUST remain an ordinary object that the existing render, validate,
  list and viewer surfaces accept without special casing.
- **FR-004**: Each child object in a composition MUST retain its own identity,
  origin and interface, and MUST appear separately in the output.
- **FR-005**: Composition MUST distinguish structural children (geometry bound to
  the parent's anatomy, which deforms with it) from spatial children (whole
  objects placed relative to the parent, which stay detachable).
- **FR-006**: Spatial children MUST support three attachment modes: fixed to the
  parent as a whole, following a declared socket, and following a declared bone.
- **FR-007**: A child MAY override only parameters its own object declares.
- **FR-008**: Composition MUST reject direct and indirect self-reference and MUST
  enforce a maximum nesting depth.
- **FR-009**: Child objects MUST NOT contribute animation clips or events to the
  parent.
- **FR-010**: Every sub-object MUST have a stable identifier that survives
  regeneration and is published with the artifact.
- **FR-011**: Validation MUST fail when the declared sub-object set and the built
  geometry set disagree, and MUST report which entries are missing, extra,
  duplicated or reordered.
- **FR-012**: A spatial child MAY declare rotational motion (spin, yaw) or
  oscillating motion, with an axis, a default rate and an optional phase.
- **FR-013**: Declared motion MUST be exposed as a named control channel that a
  consumer can read and override at run time, without regenerating the asset.
- **FR-014**: Declared motion MUST be continuous across animation loop boundaries
  and MUST NOT be duplicated into animation data.
- **FR-015**: Previews and the showroom MUST animate declared motion at its
  default rate.
- **FR-016**: The system MUST produce a distributable package per object
  containing the source, the artifact, the manifest, a thumbnail, licence
  information and provenance.
- **FR-017**: The system MUST maintain a catalog of published objects recording
  name, version, fingerprint, bounds, sockets, sub-objects, category and tags.
- **FR-018**: Continuous integration MUST rebuild every catalogued object and
  fail when a published fingerprint does not match a fresh build.
- **FR-019**: A published version MUST remain resolvable after a newer version is
  released, and MUST be refused for withdrawal while another object references
  it.
- **FR-020**: Pre-existing assets without a declared object interface MUST warn
  rather than fail, until the catalog is complete.
- **FR-021**: Rebuilding the same object from the same inputs MUST produce
  byte-identical artifacts.
- **FR-022**: Every failure mode above MUST report a stable, documented finding
  code and MUST not write a partial artifact.

### Key Entities

- **Object package**: A named, versioned unit of the library; carries the source
  document, the built artifact, the manifest, a thumbnail and provenance.
- **Object interface**: The declared promises of a package — origin,
  orientation, unit, bounds, sockets, sub-objects.
- **Reference**: A pinned pointer from one object to another, by name and exact
  version.
- **Instance**: One placement of a referenced object inside a parent, with an
  attachment mode, a transform and optional parameter overrides.
- **Structural child**: A child whose geometry belongs to the parent's anatomy
  and deforms with it.
- **Socket**: A named attachment point a consumer or a child can use.
- **Sub-object**: A stable, named, individually detachable piece of an object.
- **Motion channel**: A named, overridable articulation input (spin, yaw,
  oscillate) with a default rate.
- **Catalog entry**: The published record of one object version: fingerprint,
  bounds, sockets, sub-objects, category, tags, supersession.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A creator can build a three-object composite and get it validated
  and rendered in a single pass, without writing geometry code.
- **SC-002**: 100% of catalogued objects declare origin, orientation, unit,
  bounds, sockets and sub-objects, and pass the interface checks.
- **SC-003**: A consumer with no access to the source repository can obtain any
  catalogued object by name and version in under two minutes.
- **SC-004**: For 100% of declared sub-objects, detaching one yields exactly the
  authored geometry, with no mesh surgery.
- **SC-005**: A consumer can change a declared rotation rate at run time and see
  the new rate without regenerating the asset.
- **SC-006**: Ten consecutive clean rebuilds produce identical fingerprints for
  every catalogued object.
- **SC-007**: Every pre-existing library asset still validates and renders with
  zero new failures after migration.
- **SC-008**: A first-time consumer can find, obtain and place one object using
  only the catalog in under five minutes, without reading generator source.

## Out of Scope

- A scene editor for consumers; composition is declared, not painted.
- Level-of-detail generation, bevels and decimation.
- Mesh import, boolean operations and constructive solid geometry.
- Merging child animation clips or events into a parent.
- Reference-image fidelity authoring for real animals; tracked as a separate
  feature.
- A separate catalog repository; deferred until the library has external
  consumers.

## Assumptions

- Versions are pinned exactly. There is no range resolution and no implicit
  "latest".
- Objects are authored as declarative documents, consistent with the existing
  recipe approach; the catalog is generated, never hand-edited.
- Built packages are distributed as release artifacts and are not committed to
  the source repository.
- One rotation axis per motion channel is sufficient for wheels, propellers and
  turrets; compound motion is expressed as several channels.
- A consumer that does not understand motion channels shows a static child rather
  than incorrect motion; this is acceptable.
- Existing assets migrate incrementally: warnings first, errors once the catalog
  is complete.
- The library remains offline and deterministic in build; no network access is
  required to author, validate or rebuild an object.
- Categories, tags and material roles continue to follow the existing catalog
  conventions.
