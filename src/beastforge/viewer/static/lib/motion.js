/**
 * Motion-channel evaluation on global time (ADR 261206-15).
 *
 * The manifest publishes one channel per declared instance motion. The GLB has
 * no track for it: the viewer evaluates `angle(channel, t)` on one global clock
 * and rotates the named node, so a runtime can override a rate without a rebuild.
 *
 * This module deliberately imports nothing so the same file runs in the browser
 * and under Node in the cross-language vector test.
 */

export function angle(channel, t) {
  const kind = channel.kind;
  const rate = Number(channel.defaultRate ?? 0);
  const phase = Number(channel.phase ?? 0);
  if (kind === "spin" || kind === "yaw") {
    return phase + rate * t;
  }
  if (kind === "oscillate") {
    const amplitude = Number(channel.amplitude ?? 0);
    return amplitude * Math.sin(2 * Math.PI * (rate * t + phase / 360));
  }
  throw new Error(`unsupported motion kind ${kind}`);
}

export class MotionPlayer {
  constructor(manifest, root) {
    this.channels = [];
    this.time = 0;
    this.rates = new Map();
    for (const channel of (manifest && manifest.motionChannels) || []) {
      const node = root ? root.getObjectByName(channel.node) : null;
      if (!node) continue;
      this.channels.push({
        channel,
        node,
        base: { x: node.quaternion.x, y: node.quaternion.y, z: node.quaternion.z, w: node.quaternion.w },
      });
    }
    this.apply();
  }

  setRate(address, rate) {
    const value = Number(rate);
    if (Number.isFinite(value)) this.rates.set(address, value);
  }

  resetRate(address) {
    this.rates.delete(address);
  }

  update(dt) {
    this.time += Math.max(Number(dt) || 0, 0);
    this.apply();
  }

  apply() {
    for (const entry of this.channels) {
      const rate = this.rates.has(entry.channel.address)
        ? this.rates.get(entry.channel.address)
        : Number(entry.channel.defaultRate ?? 0);
      const channel = { ...entry.channel, defaultRate: rate };
      const degrees = angle(channel, this.time);
      const axis = entry.channel.axis || [0, 1, 0];
      const radians = (degrees * Math.PI) / 180;
      const delta = fromAxisAngle(axis, radians);
      const value = multiply(entry.base, delta);
      entry.node.quaternion.set(value.x, value.y, value.z, value.w);
    }
  }

  dispose() {
    for (const entry of this.channels) {
      entry.node.quaternion.set(entry.base.x, entry.base.y, entry.base.z, entry.base.w);
    }
    this.channels = [];
    this.rates.clear();
  }
}

function multiply(a, b) {
  return {
    x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
    y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
    z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
    w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
  };
}

function fromAxisAngle(axis, radians) {
  const length = Math.hypot(axis[0], axis[1], axis[2]) || 1;
  const half = radians / 2;
  const sin = Math.sin(half);
  return {
    x: (axis[0] / length) * sin,
    y: (axis[1] / length) * sin,
    z: (axis[2] / length) * sin,
    w: Math.cos(half),
  };
}
