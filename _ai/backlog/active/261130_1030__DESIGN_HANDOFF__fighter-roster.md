---
filename: "_ai/backlog/active/261130_1030__DESIGN_HANDOFF__fighter-roster.md"
title: "Design Handoff: the fighter roster (beasts and humans on one rig)"
createdAt: 2026-11-30 10:30
updatedAt: 2026-11-30 10:30
project: "beastforge"
status: validated
tags: [design, fighters, biped, roster, animation, procedural]
documentType: DESIGN_HANDOFF
workingName: beastforge
adrs:
  - "_ai/technical_decisions/ADR__261130-10__biped-anatomy-and-fighter-moves.md"
  - "_ai/technical_decisions/ADR__261116-8__versioned-anatomy-neutral-presets.md"
  - "_ai/technical_decisions/ADR__261114-4__baked-joint-clips-and-event-frames.md"
---

# Design Handoff: the fighter roster

## Context

The library could generate beasts, bosses, swarms, and machinery, but nothing
human. The ask was a cast of human fighters in the spirit of the 90s arcade
roster — without copying any of those characters. The interesting question was
not "can we make a human" but "can a procedural generator produce a *cast*".

The answer that shaped this design: **the archetype is the character, the knobs
are the cast.** An arcade cabinet shipped twelve fixed bodies. A deterministic
generator ships the archetype and lets the seed and the overrides supply the
variants.

## Decisions taken

1. **Vertical slice of three, not a lineup of ten.** Recipes are cheap and
   disposable; presets are immutable and pinned by every recipe that references
   them. So the investment goes into one anatomy and three bodies chosen to fail
   in different ways: a baseline striker, a proportion-extreme grappler, and a
   beast-kin bridge.
2. **Unarmed.** Weapons would add a second authoring axis (grip transforms,
   reach that changes with the arc, a weapon-led move grammar) on top of a move
   grammar that did not exist yet. Sockets are published, no weapon ships.
3. **One mixed roster.** Separate leagues would delete the thesis. A wrestler
   and a horned brute in the same contact sheet is the product.
4. **Grimy, bestiary-adjacent palette.** The showroom is a CPU rasterizer with no
   bloom, rim light, or stage. Saturated arcade colour without that lighting
   reads as unlit plastic, and it would split the fighters from the beasts.
5. **Silhouette over faces.** Faces, hands, and cloth are the three things this
   engine cannot do well. So: masks, wraps, rigid panels, and a shaved head, a
   topknot, and horns. Nobody notices the missing face rig if the outline reads.

## The shipped slice

| Recipe | Silhouette | Proves |
|--------|------------|--------|
| `bare-knuckle-pilgrim` | lean, bare-chested, wrapped fists, sash | the baseline biped body |
| `mountain-grappler` | short, enormously wide, heavy singlet, topknot | proportion extremes on the same rig |
| `horn-kin-brute` | horns, hooves, tail | beast presets on a biped skeleton |

Each ships a full moveset: `idle`, `locomotion`, `attack`, `hurt`, `death`,
`stance`, and one signature extra (`taunt`, `victory`, `roar`).

## What made it cheap

- **Shared joint vocabulary.** `upper-arm-l` … `foot-r` means a pose library is
  portable between fighters and a generator can find a limb by name.
- **A-pose + X-axis swings.** Every joint bends about the same axis, so one sign
  convention covers punches, kicks, torso twist, and knee bend.
- **Overlap instead of a continuous skin.** Closure is per surface, so an arm is
  its own closed solid overlapping the torso. The shoulder — the hardest joint in
  human anatomy — never has to be skinned as one mesh.
- **The limb bridge.** Arm and leg presets start *inside* the torso and taper out
  to the joint. That bridge lies along X, so swinging the limb about X leaves it
  exactly where it is: no shoulder tear, no armpit hole.

## The freebie

`attack.impact` already existed. With a real strike curve the manifest publishes
the impact time and the clip length — startup and total recovery — next to hit and
weak-point volumes. That is the core of a fighting-game spec sheet, emitted
deterministically beside the `.glb`.

## Next steps, in order

1. **`ribbon-acrobat`** — 9-heads-tall proportions and a sash authored as a
   bone chain. This is where the pose-track idea earns its keep.
2. **`masked-duelist`** — the first weapon: a rigid blade on the existing
   `weapon-r` socket, a `strike` variant that leads with the weapon, and a stow
   pose.
3. **Foot planting.** Poses currently slide feet because there is no IK. A
   `pose-track` extension that pins an ankle to a world point would fix the
   stance sweep.
4. **A versus stage.** `view` already plays manifest clips; two fighters facing
   each other with camera cuts is the natural next viewer mode.
5. **Params that drive geometry.** Today a recipe param only seeds noise. A
   closed `bulk`/`reach` knob feeding preset overrides would make "one archetype,
   many fighters" literal.

## Related

- [ADR 261130-10](../../technical_decisions/ADR__261130-10__biped-anatomy-and-fighter-moves.md)
- [Recipe authoring: fighters](../../../docs/recipes.md#fighters-and-biped-anatomy)
- [Showroom gallery](../../../docs/showroom-gallery.md#the-fighter-roster)
