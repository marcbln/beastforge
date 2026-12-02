/**
 * beastforge character studio frontend.
 *
 * The server owns compilation and rendering; this module owns the document, the
 * debounce, and the 3D preview. Every request carries an explicit sequence so a
 * slow response can never overwrite a newer edit.
 */

import * as THREE from "./three/three.module.js";
import { OrbitControls } from "./three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "./three/addons/loaders/GLTFLoader.js";

const NAME_RE = /^[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?$/;
const DEFAULT_CLIPS = ["idle", "stance", "locomotion", "attack", "hurt", "death"];

const $ = (selector) => document.querySelector(selector);

const state = {
  schema: null,
  bases: new Map(),
  characters: [],
  savedName: null,
  doc: null,
  preview: null,
  previewSeq: 0,
  dirty: false,
  running: false,
  queued: false,
  scriptTimer: null,
  clipName: "idle",
};

/* ---------------------------------------------------------------------------
 * small helpers
 * ------------------------------------------------------------------------- */
function uniqueName(base) {
  const taken = new Set(state.characters.map((entry) => entry.name));
  if (!taken.has(base)) return base;
  for (let index = 2; index < 1000; index += 1) {
    const candidate = `${base}-${index}`;
    if (!taken.has(candidate)) return candidate;
  }
  return `${base}-${Date.now()}`;
}

function showBanner(message, kind = "error") {
  const banner = $("#banner");
  banner.textContent = message;
  banner.className = `banner ${kind}`;
  banner.hidden = false;
}

function hideBanner() {
  const banner = $("#banner");
  banner.hidden = true;
  banner.textContent = "";
}

function setSaveState(text, kind = "") {
  const node = $("#save-state");
  node.textContent = text;
  node.className = `save-state ${kind}`.trim();
}

function markDirty() {
  state.dirty = true;
  setSaveState("unsaved changes", "dirty");
}

function confirmDiscard() {
  return !state.dirty || window.confirm("Discard unsaved changes?");
}

function formatNumber(value) {
  return typeof value === "number" ? value.toLocaleString("en-US") : "—";
}

/* ---------------------------------------------------------------------------
 * schema, roster, identity
 * ------------------------------------------------------------------------- */
async function getJson(url, options) {
  const response = await fetch(url, options);
  let payload = null;
  try {
    payload = await response.json();
  } catch (error) {
    payload = null;
  }
  if (!response.ok) {
    const message = payload?.error?.message || `Request failed (${response.status})`;
    const error = new Error(message);
    error.payload = payload;
    error.status = response.status;
    throw error;
  }
  return payload;
}

async function loadSchema() {
  state.schema = await getJson("/api/schema");
  for (const base of state.schema.bases || []) {
    state.bases.set(base.name, base);
  }
  buildBaseSelect();
  buildSliderGroups();
  buildHairOptions();
}

async function loadRoster() {
  const payload = await getJson("/api/characters");
  state.characters = payload.characters || [];
  renderRoster();
}

function renderRoster() {
  const list = $("#character-list");
  list.replaceChildren();
  for (const entry of state.characters) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.setAttribute("aria-current", String(entry.name === state.savedName));
    const name = document.createElement("span");
    name.className = "roster-name";
    name.textContent = entry.name;
    const meta = document.createElement("span");
    meta.className = "roster-meta";
    meta.textContent = `${entry.base} · ${entry.description || "no description"}`;
    button.append(name, meta);
    button.addEventListener("click", () => {
      if (!confirmDiscard()) return;
      loadCharacter(entry.name).catch((error) => showBanner(error.message));
    });
    item.append(button);
    list.append(item);
  }
  $("#roster-empty").hidden = state.characters.length > 0;
}

function buildBaseSelect() {
  const select = $("#character-base");
  select.replaceChildren();
  for (const base of state.schema.bases || []) {
    const option = document.createElement("option");
    option.value = base.name;
    option.textContent = base.name;
    select.append(option);
  }
}

function buildSliderGroups() {
  const host = $("#slider-groups");
  host.replaceChildren();
  for (const group of state.schema.groups || []) {
    const details = document.createElement("details");
    details.className = "group";
    details.open = group.id === "proportions" || group.id === "build";
    const summary = document.createElement("summary");
    summary.textContent = group.label;
    details.append(summary);

    const body = document.createElement("div");
    body.className = "group-body";
    for (const slider of group.sliders) {
      const row = document.createElement("div");
      row.className = "range-row";
      const head = document.createElement("div");
      head.className = "range-head";
      const label = document.createElement("label");
      label.textContent = slider.label;
      label.htmlFor = `slider-${slider.id}`;
      label.title = slider.description;
      const output = document.createElement("output");
      output.htmlFor = `slider-${slider.id}`;
      head.append(label, output);

      const input = document.createElement("input");
      input.type = "range";
      input.id = `slider-${slider.id}`;
      input.min = String(slider.min);
      input.max = String(slider.max);
      input.step = String(slider.step);
      input.value = String(slider.default);
      input.setAttribute("aria-describedby", `desc-${slider.id}`);
      input.dataset.slider = slider.id;

      const desc = document.createElement("p");
      desc.className = "muted small";
      desc.id = `desc-${slider.id}`;
      desc.hidden = true;
      desc.textContent = slider.description;

      input.addEventListener("input", () => {
        const value = Number(input.value);
        setSlider(slider.id, value);
        updateSliderRow(slider, input, output);
        markDirty();
        schedulePreview(380);
      });
      input.addEventListener("change", () => schedulePreview(120));
      input.addEventListener("focus", () => {
        desc.hidden = false;
      });
      input.addEventListener("blur", () => {
        desc.hidden = true;
      });

      row.append(head, input, desc);
      body.append(row);
      row.dataset.sliderRow = slider.id;
    }
    details.append(body);
    host.append(details);
  }
}

function buildHairOptions() {
  const host = $("#hair-options");
  host.replaceChildren();
  for (const option of state.schema.options || []) {
    const label = document.createElement("label");
    label.className = "field";
    const span = document.createElement("span");
    span.textContent = option.label;
    const select = document.createElement("select");
    select.id = `option-${option.id}`;
    select.dataset.option = option.id;
    for (const value of option.values) {
      const item = document.createElement("option");
      item.value = value;
      item.textContent = value;
      select.append(item);
    }
    select.addEventListener("change", () => {
      state.doc.options[option.id] = select.value;
      if (select.value === option.default) delete state.doc.options[option.id];
      markDirty();
      schedulePreview(80);
    });
    label.append(span, select);
    host.append(label);
  }
}

function buildPalette() {
  const host = $("#palette");
  host.replaceChildren();
  const base = state.bases.get(state.doc.base);
  const roles = base?.palette || [];
  if (roles.length === 0) {
    const note = document.createElement("p");
    note.className = "muted small";
    note.textContent = "This base has no recolourable materials.";
    host.append(note);
    return;
  }
  for (const role of roles) {
    const current = state.doc.palette[role.id] || role.current || "#888888";
    const label = document.createElement("label");
    label.className = "swatch";
    label.title = `${role.material} (${role.texture})`;
    const input = document.createElement("input");
    input.type = "color";
    input.value = normalizeHex(current);
    input.dataset.palette = role.id;
    const text = document.createElement("span");
    text.className = "swatch-label";
    const name = document.createElement("b");
    name.textContent = role.id;
    const value = document.createElement("small");
    value.textContent = input.value;
    text.append(name, value);
    input.addEventListener("input", () => {
      state.doc.palette[role.id] = input.value;
      if (state.doc.palette[role.id] === normalizeHex(role.current)) {
        delete state.doc.palette[role.id];
      }
      value.textContent = input.value;
      markDirty();
      schedulePreview(520);
    });
    label.append(input, text);
    host.append(label);
  }
}

function normalizeHex(value) {
  const text = String(value || "").trim();
  return /^#[0-9a-f]{6}$/i.test(text) ? text.toLowerCase() : "#888888";
}

function sliderDefault(id) {
  return state.schema.sliders.find((slider) => slider.id === id)?.default ?? 0;
}

function setSlider(id, value) {
  if (!state.doc) return;
  if (Math.abs(value - sliderDefault(id)) < 1e-9) {
    delete state.doc.sliders[id];
  } else {
    state.doc.sliders[id] = value;
  }
}

function sliderValue(id) {
  const value = state.doc?.sliders?.[id];
  return typeof value === "number" ? value : sliderDefault(id);
}

function updateSliderRow(slider, input, output) {
  const value = Number(input.value);
  output.textContent = `${value.toFixed(2)}${slider.unit === "ratio" ? "×" : ""}`;
  output.classList.toggle("modified", Math.abs(value - slider.default) > 1e-9);
}

function syncControls() {
  if (!state.doc || !state.schema) return;
  $("#character-name").value = state.doc.name;
  $("#character-base").value = state.doc.base;
  $("#character-description").value = state.doc.description || "";
  $("#character-version").value = state.doc.version || "1.0.0";
  $("#stage-name").textContent = state.doc.name;
  $("#stage-base").textContent = state.doc.base;

  for (const slider of state.schema.sliders) {
    const input = $(`#slider-${slider.id}`);
    if (!input) continue;
    input.value = String(sliderValue(slider.id));
    const output = input.parentElement.querySelector("output");
    if (output) updateSliderRow(slider, input, output);
  }
  for (const option of state.schema.options) {
    const select = $(`#option-${option.id}`);
    if (!select) continue;
    select.value = state.doc.options[option.id] || option.default;
  }
  buildPalette();
  $("#save-character").disabled = false;
  $("#delete-character").hidden = !state.savedName;
}

/* ---------------------------------------------------------------------------
 * document lifecycle
 * ------------------------------------------------------------------------- */
function newCharacter() {
  const base = state.schema.bases[0]?.name;
  if (!base) {
    showBanner("No fighter recipe is available as a base.");
    return;
  }
  state.doc = {
    schema_version: "1",
    name: uniqueName("new-fighter"),
    base,
    description: "",
    version: "1.0.0",
    tags: [],
    sliders: {},
    options: {},
    palette: {},
  };
  state.savedName = null;
  state.preview = null;
  state.clipName = "idle";
  markDirty();
  syncControls();
  renderRoster();
  schedulePreview(0);
}

async function loadCharacter(name) {
  const payload = await getJson(`/api/characters/${encodeURIComponent(name)}`);
  state.doc = payload.character;
  state.savedName = name;
  state.dirty = false;
  state.clipName = "idle";
  setSaveState("saved", "saved");
  hideBanner();
  syncControls();
  renderRoster();
  await previewNow();
}

async function saveCharacter() {
  if (!state.doc) return;
  const name = state.doc.name;
  if (!NAME_RE.test(name)) {
    showBanner(
      "Name must be a lowercase slug: letters, digits, dot, dash, underscore, at most 64 characters.",
    );
    return;
  }
  const exists = state.savedName === name;
  const options = {
    method: exists ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ character: state.doc }),
  };
  const url = exists ? `/api/characters/${encodeURIComponent(name)}` : "/api/characters";
  try {
    const payload = await getJson(url, options);
    state.savedName = payload.character.name;
    state.doc = payload.character.document;
    state.dirty = false;
    setSaveState("saved", "saved");
    hideBanner();
    await loadRoster();
    syncControls();
  } catch (error) {
    reportError(error);
  }
}

async function deleteCharacter() {
  if (!state.savedName) return;
  const name = state.savedName;
  if (!window.confirm(`Delete character ${name} and its compiled recipe?`)) return;
  try {
    await getJson(`/api/characters/${encodeURIComponent(name)}`, { method: "DELETE" });
    state.savedName = null;
    await loadRoster();
    if (state.characters.length > 0) {
      await loadCharacter(state.characters[0].name);
    } else {
      newCharacter();
    }
  } catch (error) {
    reportError(error);
  }
}

function reportError(error) {
  const payload = error.payload;
  showBanner(error.message || "Request failed.");
  if (payload?.findings?.length) {
    const first = payload.findings[0];
    showBanner(`${error.message} — ${first.message} (${first.remedy})`);
  }
  setSaveState("error", "dirty");
}

/* ---------------------------------------------------------------------------
 * preview
 * ------------------------------------------------------------------------- */
function schedulePreview(delay = 350) {
  clearTimeout(state.scriptTimer);
  state.scriptTimer = setTimeout(() => {
    previewNow().catch((error) => reportError(error));
  }, delay);
}

async function previewNow() {
  if (!state.doc) return;
  if (state.running) {
    state.queued = true;
    return;
  }
  state.running = true;
  try {
    await runPreview();
  } finally {
    state.running = false;
  }
  if (state.queued) {
    state.queued = false;
    await previewNow();
  }
}

async function runPreview() {
  const sequence = ++state.previewSeq;
  const started = performance.now();
  $("#render-veil").hidden = false;
  $("#preview-status").textContent = "rendering…";
  const ticker = setInterval(() => {
    if (sequence !== state.previewSeq) return;
    const seconds = (performance.now() - started) / 1000;
    $("#preview-status").textContent =
      seconds > 3.5
        ? `rendering… ${seconds.toFixed(1)}s (baking textures)`
        : `rendering… ${seconds.toFixed(1)}s`;
  }, 250);
  try {
    const payload = await getJson("/api/preview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ character: state.doc }),
    });
    if (sequence !== state.previewSeq) return;
    state.preview = payload.preview;
    await showModel(payload.preview, sequence);
    if (sequence !== state.previewSeq) return;
    const elapsed = ((performance.now() - started) / 1000).toFixed(1);
    $("#preview-status").textContent = `ready in ${elapsed}s · recipe ${payload.preview.recipe_sha256.slice(0, 10)}`;
    renderStats(payload.preview);
    hideBanner();
  } catch (error) {
    if (sequence === state.previewSeq) reportError(error);
  } finally {
    clearInterval(ticker);
    if (sequence === state.previewSeq) $("#render-veil").hidden = true;
  }
}

function renderStats(preview) {
  const stats = preview.stats || {};
  const facts = [
    ["base", state.doc.base],
    ["vertices", formatNumber(stats.vertices)],
    ["triangles", formatNumber(stats.triangles)],
    ["bones", formatNumber(stats.bones)],
    ["parts", formatNumber(stats.parts)],
    ["clips", formatNumber(stats.clips)],
  ];
  const host = $("#stats");
  host.replaceChildren();
  for (const [label, value] of facts.slice(1)) {
    const item = document.createElement("span");
    item.append(`${label} `);
    const strong = document.createElement("b");
    strong.textContent = value;
    item.append(strong);
    host.append(item);
  }

  const factsHost = $("#output-facts");
  factsHost.replaceChildren();
  for (const [label, value] of facts) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    factsHost.append(dt, dd);
  }

  const warnings = $("#warnings");
  warnings.replaceChildren();
  for (const warning of preview.warnings || []) {
    const item = document.createElement("p");
    item.className = "warning-item";
    item.textContent = warning.message;
    warnings.append(item);
  }

  $("#download-glb").href = preview.urls.glb;
  $("#download-glb").setAttribute("download", `${preview.name}.glb`);
  $("#open-manifest").href = preview.urls.manifest;
  $("#open-recipe").href = preview.urls.recipe;
  buildClipButtons(preview);
}

/* ---------------------------------------------------------------------------
 * three.js stage
 * ------------------------------------------------------------------------- */
const canvas = $("#viewport");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(34, 1, 0.05, 80);
camera.position.set(0, 1.1, -3.2);

const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 0.8;
controls.maxDistance = 9;
controls.maxPolarAngle = Math.PI * 0.52;
controls.target.set(0, 1, 0);

const hemi = new THREE.HemisphereLight(0xbdd4ff, 0x1a1f26, 0.85);
scene.add(hemi);

const key = new THREE.DirectionalLight(0xfff1de, 2.2);
key.position.set(2.6, 4.4, -3.4);
key.castShadow = true;
key.shadow.mapSize.set(2048, 2048);
key.shadow.camera.near = 0.5;
key.shadow.camera.far = 14;
key.shadow.camera.left = -2.4;
key.shadow.camera.right = 2.4;
key.shadow.camera.top = 3.2;
key.shadow.camera.bottom = -1;
key.shadow.bias = -0.0008;
scene.add(key);

const rim = new THREE.DirectionalLight(0x8fb8ff, 1.3);
rim.position.set(-3.2, 2.4, 3.6);
scene.add(rim);

const stageGroup = new THREE.Group();
scene.add(stageGroup);

const floor = new THREE.Mesh(
  new THREE.CircleGeometry(40, 64),
  new THREE.MeshStandardMaterial({ color: 0x151a20, roughness: 0.94, metalness: 0.05 }),
);
floor.rotation.x = -Math.PI / 2;
floor.receiveShadow = true;
scene.add(floor);

scene.fog = new THREE.Fog(0x0b0d10, 7, 22);

const ring = new THREE.Mesh(
  new THREE.RingGeometry(0.94, 1.0, 96),
  new THREE.MeshBasicMaterial({ color: 0x2f6b4a, transparent: true, opacity: 0.4 }),
);
ring.rotation.x = -Math.PI / 2;
ring.position.y = 0.002;
scene.add(ring);

const grid = new THREE.GridHelper(12, 24, 0x1f2a33, 0x151d24);
grid.position.y = 0.001;
scene.add(grid);

const loader = new GLTFLoader();
let currentModel = null;
let mixer = null;
let currentAction = null;
let currentClip = null;

function disposeObject(root) {
  if (!root) return;
  root.traverse((node) => {
    if (node.geometry) node.geometry.dispose();
    if (node.material) {
      const materials = Array.isArray(node.material) ? node.material : [node.material];
      for (const material of materials) {
        for (const value of Object.values(material)) {
          if (value && value.isTexture) value.dispose();
        }
        material.dispose();
      }
    }
  });
}

async function showModel(preview, sequence) {
  const url = `${preview.urls.glb}?sha=${preview.recipe_sha256.slice(0, 12)}`;
  const gltf = await loader.loadAsync(url);
  if (sequence !== state.previewSeq) {
    disposeObject(gltf.scene);
    return;
  }
  disposeObject(currentModel);
  currentModel = gltf.scene;
  currentModel.traverse((node) => {
    if (node.isMesh) {
      node.castShadow = true;
      node.receiveShadow = true;
      node.frustumCulled = false;
    }
  });
  stageGroup.clear();
  stageGroup.add(currentModel);

  mixer = new THREE.AnimationMixer(currentModel);
  currentAction = null;
  currentClip = null;
  state.clips = gltf.animations || [];
  state.availableClips = state.clips.map((clip) => clip.name);
  playClip(state.clipName);
  frameModel(preview.stats?.bounds);
}

function playClip(name) {
  const list = state.clips || [];
  let clip = list.find((entry) => entry.name === name);
  if (!clip && list.length) clip = list.find((entry) => entry.name === "idle") || list[0];
  if (!clip) {
    currentClip = null;
    return;
  }
  if (currentClip === clip.name) return;
  const action = mixer.clipAction(clip);
  if (currentAction && currentAction !== action) {
    currentAction.fadeOut(0.18);
  }
  action.reset().fadeIn(0.18).play();
  currentAction = action;
  currentClip = clip.name;
  state.clipName = clip.name;
  updateClipButtons();
}

function buildClipButtons(preview) {
  const host = $("#clips");
  host.replaceChildren();
  const stats = preview.stats || {};
  const names = state.availableClips?.length
    ? state.availableClips
    : DEFAULT_CLIPS.filter((name) => (stats.clips || 0) > 0);
  const ordered = [...DEFAULT_CLIPS.filter((name) => names.includes(name))];
  for (const name of names) if (!ordered.includes(name)) ordered.push(name);
  for (const name of ordered) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name;
    button.dataset.clip = name;
    button.setAttribute("aria-pressed", String(name === currentClip));
    button.addEventListener("click", () => playClip(name));
    host.append(button);
  }
}

function updateClipButtons() {
  for (const button of document.querySelectorAll("#clips button")) {
    button.setAttribute("aria-pressed", String(button.dataset.clip === currentClip));
  }
}

function frameModel(bounds) {
  const fallback = { min: [-0.4, 0, -0.25], max: [0.4, 1.9, 0.25] };
  const box = bounds && bounds.min && bounds.max ? bounds : fallback;
  const center = new THREE.Vector3(
    (box.min[0] + box.max[0]) / 2,
    (box.min[1] + box.max[1]) / 2,
    (box.min[2] + box.max[2]) / 2,
  );
  const height = Math.max(0.6, box.max[1] - box.min[1]);
  const width = Math.max(0.4, box.max[0] - box.min[0]);
  const distance = Math.max(height * 2.35, width * 3.4, 1.9);
  controls.target.copy(center);
  // A slight three-quarter view reads better than a flat front and shows hair
  // and shoulder depth.
  camera.position.set(
    center.x + distance * 0.26,
    center.y + height * 0.04,
    center.z - distance * 0.96,
  );
  camera.lookAt(center);
  camera.near = Math.max(0.02, distance / 100);
  camera.far = distance * 20;
  camera.updateProjectionMatrix();
  controls.update();

  floor.position.y = box.min[1];
  ring.position.y = box.min[1] + 0.002;
  grid.position.y = box.min[1] + 0.001;
  ring.scale.setScalar(Math.max(0.55, width * 1.1));
}

function resize() {
  const width = canvas.clientWidth || 1;
  const height = canvas.clientHeight || 1;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}

const observer = new ResizeObserver(resize);
observer.observe(canvas);

let previous = performance.now();
function animate(now) {
  requestAnimationFrame(animate);
  const delta = Math.min(0.05, (now - previous) / 1000);
  previous = now;
  if (mixer) mixer.update(delta);
  controls.update();
  renderer.render(scene, camera);
}
requestAnimationFrame(animate);

/* ---------------------------------------------------------------------------
 * wiring
 * ------------------------------------------------------------------------- */
$("#character-name").addEventListener("input", (event) => {
  if (!state.doc) return;
  state.doc.name = event.target.value;
  $("#stage-name").textContent = event.target.value || "untitled";
  markDirty();
});

$("#character-description").addEventListener("input", (event) => {
  if (!state.doc) return;
  state.doc.description = event.target.value;
  markDirty();
});

$("#character-version").addEventListener("input", (event) => {
  if (!state.doc) return;
  state.doc.version = event.target.value;
  markDirty();
});

$("#character-base").addEventListener("change", (event) => {
  if (!state.doc) return;
  state.doc.base = event.target.value;
  state.doc.palette = {};
  $("#stage-base").textContent = state.doc.base;
  markDirty();
  buildPalette();
  schedulePreview(60);
});

$("#save-character").addEventListener("click", () => {
  saveCharacter().catch((error) => reportError(error));
});

$("#delete-character").addEventListener("click", () => {
  deleteCharacter().catch((error) => reportError(error));
});

$("#new-character").addEventListener("click", () => {
  if (!confirmDiscard()) return;
  newCharacter();
});

document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "s") {
    event.preventDefault();
    saveCharacter().catch((error) => reportError(error));
  }
});

window.addEventListener("beforeunload", (event) => {
  if (state.dirty) {
    event.preventDefault();
    event.returnValue = "";
  }
});

/* ---------------------------------------------------------------------------
 * boot
 * ------------------------------------------------------------------------- */
async function boot() {
  try {
    await loadSchema();
    await loadRoster();
    if (state.characters.length > 0) {
      await loadCharacter(state.characters[0].name);
    } else {
      newCharacter();
    }
    resize();
  } catch (error) {
    reportError(error);
    setSaveState("failed");
  }
}

boot();
