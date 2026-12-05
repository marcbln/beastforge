/**
 * Shared gallery ground: a dark, grid-lined shadow catcher for land creatures.
 *
 * The stage and the card thumbnails use the same plane so the gallery reads as
 * one studio: a deep navy floor with a faint metre grid and a soft directional
 * shadow under the model. Water, air and space creatures keep a floating
 * silhouette and draw no ground.
 */

import * as THREE from "../three/three.module.js";

const GROUND_COLOR = "#0c1626";
const MINOR_LINE = "rgba(54, 83, 118, 0.26)";
const MAJOR_LINE = "rgba(92, 132, 178, 0.38)";

function gridTexture() {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const context = canvas.getContext("2d");
  if (context) {
    context.fillStyle = GROUND_COLOR;
    context.fillRect(0, 0, size, size);

    // Eight minor cells per tile, with every fourth line a brighter major line
    // so the floor reads at both thumbnail and stage scale.
    context.strokeStyle = MINOR_LINE;
    context.lineWidth = 1;
    for (let index = 0; index < 8; index++) {
      const position = Math.round((index / 8) * size) + 0.5;
      context.beginPath();
      context.moveTo(position, 0);
      context.lineTo(position, size);
      context.stroke();
      context.beginPath();
      context.moveTo(0, position);
      context.lineTo(size, position);
      context.stroke();
    }
    context.strokeStyle = MAJOR_LINE;
    context.lineWidth = 2;
    for (const position of [0.5, size / 2 + 0.5]) {
      context.beginPath();
      context.moveTo(position, 0);
      context.lineTo(position, size);
      context.stroke();
      context.beginPath();
      context.moveTo(0, position);
      context.lineTo(size, position);
      context.stroke();
    }
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.wrapS = THREE.RepeatWrapping;
  texture.wrapT = THREE.RepeatWrapping;
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

export class Ground {
  constructor() {
    this.group = new THREE.Group();
    this.group.name = "gallery-ground";
    this.texture = gridTexture();
    this.material = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      map: this.texture,
      roughness: 0.95,
      metalness: 0.0,
    });
    this.plane = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), this.material);
    this.plane.rotation.x = -Math.PI / 2;
    this.plane.receiveShadow = true;
    this.plane.renderOrder = -1;
    this.group.add(this.plane);
    this.group.visible = false;
  }

  /**
   * Size the floor to the framed model. `radius` is the model's bounding-sphere
   * radius; the grid cell follows it so tiny and colossal creatures both read.
   */
  place({ radius, y = 0 }) {
    const extent = Math.max(radius * 16, 4);
    const cell = Math.max(radius * 1.0, 0.25);
    const repeat = extent / cell;
    this.plane.scale.set(extent, extent, 1);
    this.plane.position.y = y - Math.min(0.01, radius * 0.002);
    this.texture.repeat.set(repeat, repeat);
    this.group.visible = true;
  }

  hide() {
    this.group.visible = false;
  }

  dispose() {
    this.plane.geometry.dispose();
    this.material.dispose();
    this.texture.dispose();
    this.group.clear();
  }
}

/** Let every skinned mesh cast and receive the same soft studio shadow. */
export function castShadows(root) {
  root.traverse((node) => {
    if (!node.isMesh) return;
    node.castShadow = true;
    node.receiveShadow = true;
  });
}

/** Fit an orthographic shadow camera around the framed model. */
export function fitShadowLight(light, radius, center) {
  const span = Math.max(radius * 2.4, 1.5);
  light.position.set(
    center.x + radius * 3.4,
    center.y + radius * 5.6,
    center.z + radius * 3.8,
  );
  if (light.target) {
    light.target.position.copy(center);
    light.target.updateMatrixWorld();
  }
  const camera = light.shadow.camera;
  camera.left = -span;
  camera.right = span;
  camera.top = span;
  camera.bottom = -span;
  camera.near = 0.05;
  camera.far = Math.max(radius * 24, 20);
  camera.updateProjectionMatrix();
}
