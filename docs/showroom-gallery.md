# Showroom gallery

Every asset in the shipped library has an approved reference set under
[`showroom/reference/`](../showroom/reference). The showroom renders the current
build with fixed cameras and lighting and compares it against those references,
so this gallery is exactly what visual regression is protecting.

For the comparison rules and the accept workflow, see
[Showroom and visual regression](showroom.md).

## How the frames are made

Each asset is built through the normal pipeline and rasterized on the CPU by
`src/beastforge/showroom/raster.py`:

- Five RGBA frames per asset at `512 × 512`.
- Four fixed orthographic cameras: front, three-quarter, side, rear.
- One front frame is rerendered in an **extreme-bend** pose: a declared test
  joint is rotated 90° and the mesh is skinned, exposing shoulder/hip shearing.
- A z-buffer, one fixed key light plus ambient, two-sided Lambert shading, and
  nearest-neighbour texforge texture sampling.
- Transparent background (`alpha = 0`) on uncovered pixels.

No GPU, EGL, display server, or driver is involved, so the same frames render in
CI and offline.

## Regenerating this gallery

References only change through an explicit accept:

```bash
uv run beastforge showroom --accept
```

That rewrites `showroom/reference/<asset>/` with the newly rendered frames.
Commit the updated references and refresh the image links below in the same
change.

## The fighter roster

The biped rig ships as a cast, not a single asset: one skeleton vocabulary, one
pose library, and one move grammar shared by three very different bodies. Render
them side by side with:

```bash
uv run beastforge showroom --sheet docs/roster.png
```

![Roster contact sheet: bare-knuckle-pilgrim, mountain-grappler, horn-kin-brute](roster.png)

## bare-knuckle-pilgrim

Recipe: [`library/fighters/bare-knuckle-pilgrim.yaml`](../library/fighters/bare-knuckle-pilgrim.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/bare-knuckle-pilgrim/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/bare-knuckle-pilgrim/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/bare-knuckle-pilgrim/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/bare-knuckle-pilgrim/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/bare-knuckle-pilgrim/frames/front__extreme-bend.png) |

## mountain-grappler

Recipe: [`library/fighters/mountain-grappler.yaml`](../library/fighters/mountain-grappler.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/mountain-grappler/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/mountain-grappler/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/mountain-grappler/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/mountain-grappler/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/mountain-grappler/frames/front__extreme-bend.png) |

## horn-kin-brute

Recipe: [`library/fighters/horn-kin-brute.yaml`](../library/fighters/horn-kin-brute.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/horn-kin-brute/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/horn-kin-brute/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/horn-kin-brute/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/horn-kin-brute/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/horn-kin-brute/frames/front__extreme-bend.png) |

## ash-crowned-tyrant

Recipe: [`library/boss/ash-crowned-tyrant.yaml`](../library/boss/ash-crowned-tyrant.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/ash-crowned-tyrant/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/ash-crowned-tyrant/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/ash-crowned-tyrant/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/ash-crowned-tyrant/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/ash-crowned-tyrant/frames/front__extreme-bend.png) |

## ridge-stalker

Recipe: [`library/quadruped/ridge-stalker.yaml`](../library/quadruped/ridge-stalker.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/ridge-stalker/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/ridge-stalker/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/ridge-stalker/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/ridge-stalker/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/ridge-stalker/frames/front__extreme-bend.png) |

## elephant

Recipe: [`library/quadruped/elephant.yaml`](../library/quadruped/elephant.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/elephant/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/elephant/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/elephant/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/elephant/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/elephant/frames/front__extreme-bend.png) |

## giraffe

Recipe: [`library/quadruped/giraffe.yaml`](../library/quadruped/giraffe.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/giraffe/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/giraffe/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/giraffe/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/giraffe/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/giraffe/frames/front__extreme-bend.png) |

## chitter-mite

Recipe: [`library/swarm/chitter-mite.yaml`](../library/swarm/chitter-mite.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/chitter-mite/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/chitter-mite/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/chitter-mite/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/chitter-mite/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/chitter-mite/frames/front__extreme-bend.png) |

## iron-warden

Recipe: [`library/other/iron-warden.yaml`](../library/other/iron-warden.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/iron-warden/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/iron-warden/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/iron-warden/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/iron-warden/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/iron-warden/frames/front__extreme-bend.png) |

## hover-skiff

Recipe: [`library/other/hover-skiff.yaml`](../library/other/hover-skiff.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/hover-skiff/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/hover-skiff/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/hover-skiff/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/hover-skiff/frames/rear__rest.png) |

**Deformation check**

| Front, extreme bend (90°) |
|:---:|
| ![Front view with the test joint bent 90 degrees](../showroom/reference/hover-skiff/frames/front__extreme-bend.png) |

## Props

Props use the same reference workflow as creatures. Their extreme-bend frame is
less meaningful (one root bone, no deforming skin) but it still proves the
primitive geometry and material survive the skinning path.

### wooden-crate

Recipe: [`library/props/wooden-crate.yaml`](../library/props/wooden-crate.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/wooden-crate/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/wooden-crate/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/wooden-crate/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/wooden-crate/frames/rear__rest.png) |

### riot-rod

Recipe: [`library/props/riot-rod.yaml`](../library/props/riot-rod.yaml)

**Turntable, rest pose**

| Front | Three-quarter | Side | Rear |
|:---:|:---:|:---:|:---:|
| ![Front view, rest pose](../showroom/reference/riot-rod/frames/front__rest.png) | ![Three-quarter view, rest pose](../showroom/reference/riot-rod/frames/three-quarter__rest.png) | ![Side view, rest pose](../showroom/reference/riot-rod/frames/side__rest.png) | ![Rear view, rest pose](../showroom/reference/riot-rod/frames/rear__rest.png) |
