# Architecture Decision Records

Architecture decision records (ADRs) for **beastforge**: significant,
hard-to-reverse technical decisions, one file per decision named
`ADR__<YYMMDD-N>__<kebab-case-title>.md`.

## Index

| ADR | Decision | Date |
|-----|----------|------|
| [261114-1](ADR__261114-1__gltf-manifest-contract.md) | glTF 2.0 plus a sidecar manifest | 2026-11-14 |
| [261114-2](ADR__261114-2__offline-deterministic-generator.md) | Offline, deterministic, texforge-shaped CLI | 2026-11-14 |
| [261114-3](ADR__261114-3__construction-bound-skinning.md) | Skin weights fall out of surface construction | 2026-11-14 |
| [261114-4](ADR__261114-4__baked-joint-clips-and-event-frames.md) | Clips baked at 60 Hz; manifest events are authoritative | 2026-11-14 |
| [261115-5](ADR__261115-5__buildless-webgl-library-viewer.md) | Buildless WebGL library viewer | 2026-11-15 |
| [261115-6](ADR__261115-6__dual-mode-viewer-delivery.md) | Dual-mode viewer delivery (local server + static bundle) | 2026-11-15 |
| [261116-7](ADR__261116-7__closed-solid-part-contract.md) | The closed-solid part contract | 2026-11-16 |
| [261116-8](ADR__261116-8__versioned-anatomy-neutral-presets.md) | Versioned, anatomy-neutral part presets | 2026-11-16 |
| [261116-9](ADR__261116-9__control-contracts-and-baked-auto-motion.md) | Control contracts and baked automatic motion | 2026-11-16 |
| [261130-10](ADR__261130-10__biped-anatomy-and-fighter-moves.md) | A biped anatomy and two data-first move generators | 2026-11-30 |
| [261202-11](ADR__261202-11__creature-medium-and-derived-physics.md) | A creature declares its medium; the manifest derives physics | 2026-12-02 |
| [261202-12](ADR__261202-12__faces-as-closed-solid-parts.md) | A face is closed-solid geometry, not a painted texture | 2026-12-02 |
| [261206-13](ADR__261206-13__object-package-contract.md) | An object is a versioned package with a declared interface | 2026-12-06 |
| [261206-14](ADR__261206-14__structural-parts-and-spatial-instances.md) | Structural parts and spatial instances are two composition axes | 2026-12-06 |
| [261206-15](ADR__261206-15__instance-motion-as-control-channels.md) | Instance motion is a control channel on global time | 2026-12-06 |
