// Level > Cutscenes: which pre-rendered movies play in real time, and a viewer / editor of the game's puppet shows.
// Server: routes cutscenes, cutscenes_set, pup_scene(.bin), pup_sound.wav (rdrstudio/pupshow.py, realtime.py).
//
// The whole cast is posed the way anim3d.js poses one character (YZX, root translation then a rotation a bone) and the
// show's own camera track looks at it: position, rotation (Y, then X, then Z; it looks down -Z) and the field of view.

import * as THREE from 'three';
import { OrbitControls } from './OrbitControls.js';
import { TransformControls } from './TransformControls.js';
import { PupLayer, loadShow } from './pupscene.js';
import { flyCam, lookAhead, typing, navFly, flySpeed } from './flycam.js';
import { sceneGlb } from './sceneglb.js';
import { cameraPanel, castPanel, newCutscene, ownPanel } from './cutpanel.js';

const $ = (q) => document.querySelector(q);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
async function call(route, body) {
  const r = await fetch('/api/' + route, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                                  body: JSON.stringify(body) } : {});
  const d = await r.json();
  if (!r.ok || d.ok === false) throw new Error(d.error_text || d.error || r.statusText);
  return d;
}

let info = null;             // the cutscenes route's answer
let view = null;             // the viewer with a show loaded
let loading = 0;

function nice(show) { return show.replace(/^lvl_/, '').replace('_pupshow_', ' '); }
function fail(e) { $('#cutMsg').textContent = 'That did not work: ' + e.message; }

// ---------------------------------------------------------------- the lists
async function saveOn(on) {
  const d = await call('cutscenes_set', { on });
  info.on = d.on;
  drawMovies();
}

function movieRow(m) {
  const row = el('div', 'row');
  row.style.cssText = 'display:flex;gap:8px;align-items:flex-start;height:auto;padding-top:4px;padding-bottom:4px';
  const c = el('input');
  c.type = 'checkbox';
  c.checked = info.on.includes(m.movie);
  c.onclick = (e) => e.stopPropagation();
  c.onchange = () => saveOn(c.checked ? [...info.on, m.movie] : info.on.filter((x) => x !== m.movie)).catch(fail);
  const t = el('div');
  t.style.cssText = 'min-width:0;white-space:normal;line-height:1.35';
  t.append(el('div', null, m.title));
  const state = m.missing_set ? 'missing: ' + m.missing_set : m.from_proto ? 'place from the prototype' : m.tested ? 'tried in the game' : 'not tried in the game yet';
  const sub = el('div', 'muted', `${m.movie} · ${state}${m.ps2 ? ' · PS2 too' : ''}`);
  sub.style.fontSize = '11px';
  t.append(sub);
  row.append(c, t);
  row.onclick = () => openShow(m.show);
  return row;
}

function drawMovies() {
  const box = $('#cutMovies');
  box.innerHTML = '';
  const ready = info.movies.filter((m) => !m.missing_set);
  const n = ready.filter((m) => info.on.includes(m.movie)).length;
  const all = $('#cutAll');
  all.checked = n === ready.length;
  all.indeterminate = n > 0 && n < ready.length;
  all.onchange = () => {
    const names = ready.map((m) => m.movie);
    saveOn(all.checked ? [...names, ...info.on.filter((m) => !names.includes(m))] : []).catch(fail);
  };
  $('#cutAllNote').textContent = `${info.on.length} of ${info.movies.length} play in real time. This ticks `
    + `${ready.length === info.movies.length ? 'all of them' : 'the ' + ready.length + ' whose place is there'}. `
    + `Build (Xbox) puts it in the game. Build (PS2) does it for the ${ready.filter((m) => m.ps2).length} whose place is in the level itself; the others stay movies there.`;
  if (ready.length < info.movies.length) box.append(el('div', 'pad muted', 'Place in the game'));
  box.append(...ready.map(movieRow));
  const p = $('#cutProto');
  if (document.activeElement !== p) p.value = info.proto || '';
  $('#cutProtoNote').textContent = info.proto_ok
    ? "Found: Bear Mountain's camp and the station's room come from it."
    : "Without it Bear Mountain's camp and the inside of Railroaded's station are missing (the final game left them out).";
  const missing = info.movies.filter((m) => m.missing_set);
  if (missing.length) box.append(el('div', 'pad muted', 'Place missing: the people play, not their surroundings'), ...missing.map(movieRow));
}

function drawShows() {
  const box = $('#cutShows');
  box.innerHTML = '';
  const f = $('#cutFilter').value.trim().toLowerCase();
  const face = (s) => (s.mine ? -1 : s.show.startsWith('fac_') ? 1 : 0);
  const list = [...info.shows].sort((a, b) => face(a) - face(b)).filter((s) => !f || `${nice(s.show)} ${s.title || ''}`.toLowerCase().includes(f));
  for (const s of list) {
    const row = el('div', 'row' + (view && view.show === s.show ? ' sel' : ''));
    row.append(el('span', 'nm', `${s.title || nice(s.show)}${info.edited.includes(s.show) ? ' *' : ''}, ${s.seconds ? s.seconds + ' s' : 'empty'}`));
    row.title = s.seconds ? `${s.people} character(s)` + (info.edited.includes(s.show) ? ', edited' : '')
      : 'A leftover in the game\'s own files: a camera and not one picture. Nothing plays it.';
    row.onclick = () => openShow(s.show);
    box.append(row);
  }
  if (!list.length) box.append(el('div', 'pad muted', 'No cutscene matches that.'));
}

// ---------------------------------------------------------------- the viewer
// Free look: WASD, Q / E down and up, Shift faster, the right mouse button to look round, the wheel to go forward -- the 3D
// editor's. Any of them leaves the scene's camera. A click picks who or what is there (or the camera itself).
const WIDE = 0.65;               // pupscene.js look(): the show's view across -> three.js's up and down

function makeView(show, d, data) {
  const box = $('#cutStage');
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  box.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x39434d);
  const camera = new THREE.PerspectiveCamera(50, 1, 0.05, 2000);
  const controls = new OrbitControls(camera, renderer.domElement);
  const layer = new PupLayer(show, d, data, () => view?.draw());
  scene.add(layer.group);
  const gizmo = new TransformControls(camera, renderer.domElement), hold = new THREE.Object3D();
  gizmo.setSize(0.85);
  scene.add(gizmo, hold);
  hold.rotation.order = 'YXZ';
  const marker = cameraMarker(), path = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x8fd0ff }));
  path.frustumCulled = false;
  const points = new THREE.Group();
  scene.add(marker, path, points);
  const v = { show, d, data, layer, frames: layer.frames, frame: 0, shot: 0, playing: false, gizmo, hold, marker, path, points,
              renderer, scene, camera, controls, audio: null, raf: 0, starts: layer.starts, pick: null, mode: 'translate',
              undo: [], redo: [] };
  v.draw = () => {
    if (view !== v) return;
    const was = v.shot, shot = v.shot = layer.pose(v.frame);
    if (v.playing && shot === was + 1 && (v.d.dissolves || []).includes(v.starts[shot])) dissolve(v, box);
    if (v.grid) v.grid.visible = !(layer.level && layer.want.map);
    const through = $('#cutCam').checked && layer.look(v.frame, camera);
    if (through) {
      controls.enabled = false;
      lookAhead(camera, controls);                        // a free look starts from what this camera sees
    } else {
      controls.enabled = !gizmo.dragging && !v.fly.looking;
      if (controls.enabled && !v.fly.keys.size) controls.update();
    }
    marker.visible = path.visible = points.visible = !through && !!layer.cam && !v.playing;
    if (marker.visible) {
      const c = cameraAt(v, v.frame);
      marker.position.set(c[0], c[1], c[2]);
      marker.rotation.set(c[3], c[4], c[5], 'YXZ');
      if (layer.preview?.track === 'camera') { marker.position.copy(hold.position); marker.quaternion.copy(hold.quaternion); }
    }
    place(v);
    renderer.render(scene, camera);
    $('#cutScrub').value = v.frame;
    $('#cutTime').textContent = `${(v.frame / 30).toFixed(1)} / ${(v.frames / 30).toFixed(1)} s, shot `
      + `${shot + 1}/${Math.max(1, v.d.shots.length)}`;
    if (v.lastShot !== shot) { v.lastShot = shot; drawPath(v); v.onShot?.(); }
  };
  const size = () => {
    const w = box.clientWidth || 640, h = box.clientHeight || 360;
    renderer.setSize(w, h);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    v.draw();
  };
  v.ro = new ResizeObserver(size);
  v.size = size;
  v.ro.observe(box);
  v.fly = flyCam({ el: renderer.domElement, camera, controls, take: freeLook, draw: v.draw, still: () => !v.playing,
                   busy: () => !!v.gizmo.axis,
                   active: () => view === v && $('#tab-cutscenes').classList.contains('on') });
  wireStage(v, box);
  return v;
}

function cameraMarker() {
  const g = new THREE.Group(), m = new THREE.MeshBasicMaterial({ color: 0x8fd0ff });
  g.add(new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.16, 0.26), m));
  const cone = new THREE.Mesh(new THREE.ConeGeometry(0.16, 0.2, 4, 1, true), new THREE.MeshBasicMaterial({ color: 0x8fd0ff, wireframe: true }));
  cone.rotation.set(Math.PI / 2, Math.PI / 4, 0);
  cone.position.z = -0.22;
  g.add(cone);
  g.userData.track = 'camera';
  return g;
}

function dissolve(v, box) {                               // the picture before the cut, fading over the new shot
  const c = el('canvas'), g = v.renderer.domElement;
  c.width = g.width;
  c.height = g.height;
  c.getContext('2d').drawImage(g, 0, 0);
  c.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;pointer-events:none;transition:opacity .7s linear';
  box.append(c);
  requestAnimationFrame(() => requestAnimationFrame(() => { c.style.opacity = '0'; }));
  setTimeout(() => c.remove(), 800);
}

// the points the user leads the camera through in the shot on screen, and their entry in the changes
const leading = (v) => v.d.moves.find((m) => m.track === 'camera' && m.path && m.from === (v.starts[v.shot] || 0));

function cameraAt(v, k) {
  const o = k * v.d.stride + v.layer.cam.offset;
  return Array.from(v.data.slice(o, o + 7));
}

function drawPath(v) {                                    // where the scene's camera goes in this shot
  if (!v.layer.cam) return;
  const a = v.starts[v.shot] || 0, b = a + (v.d.shots[v.shot]?.frames || v.frames), p = [];
  for (let k = a; k < Math.min(b, v.frames); k += 2) { const c = cameraAt(v, k); p.push(c[0], c[1], c[2]); }
  v.path.geometry.dispose();
  v.path.geometry = new THREE.BufferGeometry();
  v.path.geometry.setAttribute('position', new THREE.Float32BufferAttribute(p, 3));
  v.points.clear();
  (leading(v)?.path || []).forEach(([, c], i) => {
    const on = v.pick === 'point:' + i, m = new THREE.Mesh(new THREE.ConeGeometry(0.11, 0.26, 4), new THREE.MeshBasicMaterial({ color: on ? 0xffcf6b : 0x6fe0a0 }));
    m.geometry.rotateX(-Math.PI / 2);
    m.position.set(c[0], c[1], c[2]);
    m.rotation.set(c[3], c[4], c[5], 'YXZ');
    m.userData.point = i;
    v.points.add(m);
  });
}

function freeLook() {
  const c = $('#cutCam');
  if (!c.checked) return;
  c.checked = false;
  view.camera.fov = 55;
  view.camera.updateProjectionMatrix();
}

function wireStage(v, box) {
  const el3 = v.renderer.domElement;
  const ray = new THREE.Raycaster(), at = new THREE.Vector2();
  let down = null;
  el3.addEventListener('pointerdown', (e) => {
    down = [e.clientX, e.clientY];
    if (e.button === 0 && !v.gizmo.axis) v.controls.enabled = !$('#cutCam').checked && !navFly();
  }, true);
  el3.addEventListener('pointermove', () => {
    if (!v.fly.looking && !v.playing && !$('#cutCam').checked) requestAnimationFrame(() => view?.draw());
  });
  el3.addEventListener('pointerup', (e) => {
    if (e.button !== 0 || !down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 4 || v.dragged) { v.dragged = false; return; }
    const r = el3.getBoundingClientRect();
    at.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(at, v.camera);
    const can = [...(v.layer.people || []), ...(v.layer.things || [])].filter((a) => a.group.visible).map((a) => [a.group, a.track.name]);
    if (v.marker.visible) can.push([v.marker, 'camera'], ...v.points.children.map((m) => [m, 'point:' + m.userData.point]));
    let best = null;
    for (const [g, name] of can) {
      const h = ray.intersectObject(g, true)[0];
      if (h && !(/^(camera|point)/.test(name) && h.distance < 0.8) && (!best || h.distance < best[0])) best = [h.distance, name];
    }
    choose(v, best ? best[1] : null);
  });
  v.gizmo.addEventListener('dragging-changed', (e) => {
    v.controls.enabled = !e.value;
    if (e.value) { v.dragged = true; v.from = grip(v); return; }
    if (/^point:/.test(v.pick || '')) {
      const at = +v.pick.slice(6), moves = structuredClone(v.d.moves), m = moves.find((x) => x.track === 'camera' && x.path && x.from === (v.starts[v.shot] || 0));
      const q = new THREE.Euler().setFromQuaternion(v.hold.quaternion, 'YXZ'), p = v.hold.position;
      if (m?.path[at]) { m.path[at][1].splice(0, 6, p.x, p.y, p.z, q.x, q.y, q.z); store(v, { moves }); }
      return;
    }
    const m = v.layer.preview;
    v.layer.preview = null;
    if (m && (m.move.some((x) => Math.abs(x) > 1e-4) || Math.abs(m.turn) > 0.02 || Math.abs(m.tilt) > 0.02)) addMove(v, m);
    else v.draw();
  });
  v.gizmo.addEventListener('objectChange', () => {
    if (!v.from || !v.pick || /^point:/.test(v.pick)) { v.draw(); return; }
    const deg = (x) => Math.round(THREE.MathUtils.radToDeg(x) * 100) / 100, n = v.hold;
    const turn = ((deg(n.rotation.y - v.from.ry) + 540) % 360) - 180;
    v.layer.preview = { track: v.pick, move: ['x', 'y', 'z'].map((a) => Math.round((n.position[a] - v.from.p[a]) * 1000) / 1000),
                        turn: v.mode === 'rotate' ? turn : 0, tilt: v.mode === 'rotate' && v.pick === 'camera' ? deg(n.rotation.x - v.from.rx) : 0 };
    v.draw();
  });
}

// where the picked one is, for the gizmo
function grip(v) {
  if (/^point:/.test(v.pick || '')) {
    const c = leading(v)?.path[+v.pick.slice(6)]?.[1];
    return c ? { p: new THREE.Vector3(c[0], c[1], c[2]), rx: c[3], ry: c[4] } : null;
  }
  const t = v.d.tracks.find((x) => x.name === v.pick);
  if (!t) return null;
  const o = v.frame * v.d.stride + t.offset, a = v.data;
  const r = { p: new THREE.Vector3(a[o], a[o + 1], a[o + 2]), rx: t.kind === 'camera' ? a[o + 3] : 0, ry: a[o + 4] || 0 };
  return r;
}

function place(v) {
  if (v.gizmo.dragging) return;
  const g = v.pick && !v.playing ? grip(v) : null;
  const lens = /^(camera|point)/.test(v.pick || ''), seen = g && (!lens || v.marker.visible);
  if (!seen) { if (v.gizmo.object) v.gizmo.detach(); return; }
  v.hold.position.copy(g.p);
  v.hold.rotation.set(g.rx, g.ry, 0, 'YXZ');
  v.hold.updateMatrixWorld();
  if (v.gizmo.object !== v.hold) v.gizmo.attach(v.hold);
  v.gizmo.setMode(v.mode);
  v.gizmo.setSpace(v.mode === 'rotate' && lens ? 'local' : 'world');
  v.gizmo.showX = v.mode === 'translate' || lens;
  v.gizmo.showZ = v.mode === 'translate';
}

function choose(v, name) {
  v.pick = name;
  drawPath(v);
  drawEdit();
  v.draw();
}

// where something new is put: at the one named, else at what is in the middle of the view; turned to the viewer
function spotOf(v, name) {
  const deg = (x) => Math.round(THREE.MathUtils.radToDeg(x) * 10) / 10, p = new THREE.Vector3();
  if (name) {
    const t = v.d.tracks.find((x) => x.name === name), a = (v.layer.people || []).find((x) => x.track.name === name);
    const o = v.frame * v.d.stride + t.offset;
    p.set(v.data[o], v.data[o + 1] - (a?.parts?.bind[0][1] || 0), v.data[o + 2]);
    return { at: p.toArray().map((x) => Math.round(x * 1000) / 1000), turn: deg(v.data[o + 4]) };
  }
  const ray = new THREE.Raycaster();
  ray.setFromCamera(new THREE.Vector2(0, -0.15), v.camera);
  const hit = v.layer.level && v.layer.want.map ? ray.intersectObject(v.layer.level.group, true).find((h) => h.distance > 1 && h.distance < 40) : null;
  if (hit) p.copy(hit.point);
  else {
    ray.ray.at(4, p);
    p.y = v.grid?.position.y ?? 0;
  }
  return { at: p.toArray().map((x) => Math.round(x * 1000) / 1000), turn: deg(Math.atan2(-(v.camera.position.x - p.x), -(v.camera.position.z - p.z))) };
}

// ---------------------------------------------------------------- opening and closing
async function openShow(show) {
  const mine = ++loading;
  closeShow();
  $('#cutMsg').textContent = `Reading ${nice(show)}…`;
  $('#cutEdit').innerHTML = '';
  try {
    const { d, data } = await loadShow(show);
    if (mine !== loading) return;
    const v = view = makeView(show, d, data);
    v.size();
    if (v.layer.look(0, v.camera)) {                      // a free look starts where the scene's camera does, not at 0 0 0
      lookAhead(v.camera, v.controls);
      if (!$('#cutCam').checked) { v.camera.fov = 55; v.camera.updateProjectionMatrix(); }
    }
    $('#cutScrub').max = v.frames - 1;
    for (const id of ['#cutPlay', '#cutScrub']) $(id).disabled = false;
    for (const id of ['#cutExport', '#cutImport']) $(id).disabled = !!d.talking || !v.frames;
    const people = d.tracks.filter((t) => t.kind === 'character');
    await v.layer.set({ people: true, things: $('#cutThings').checked });
    if (view !== v) return;
    let low = Infinity;                                   // a floor under the lowest place anyone is
    for (const t of people) {
      for (let k = 0; k < v.frames; k += 15) {
        const x = k * d.stride + t.offset;
        if (data[x] || data[x + 2]) low = Math.min(low, data[x + 1]);
      }
    }
    const grid = new THREE.GridHelper(60, 60, 0x55636f, 0x46525c);
    grid.position.y = Number.isFinite(low) ? low : 0;
    v.grid = grid;
    v.scene.add(grid);
    showMap(v);
    if (d.sound) sound(v);
    const got = (v.layer.people || []).length;
    $('#cutMsg').textContent = `${d.talking || d.new ? info?.shows.find((s) => s.show === show)?.title || show : nice(show)}: ${got === people.length ? got : `${got} of ${people.length}`} `
      + `character${people.length === 1 ? '' : 's'}, ${d.shots.length} shot${d.shots.length === 1 ? '' : 's'}${d.movie ? `, the movie ${d.movie}` : ''}. ${d.place?.note || ''}`;
    drawShows();
    drawEdit();
    drawPath(v);
    v.draw();
  } catch (e) { if (mine === loading) fail(e); }
}

// Sound on or off (the tick box beside Play, kept between sessions)
const soundOn = () => $('#cutSound')?.checked !== false;

// the whole sound at once: played from the server directly it could not be gone into, and began again after every pause
async function sound(v) {
  try {
    const r = await fetch('/api/pup_sound.wav?show=' + encodeURIComponent(v.show));
    if (!r.ok) return;
    const url = URL.createObjectURL(await r.blob());
    if (view !== v) { URL.revokeObjectURL(url); return; }
    v.audio = new Audio(url);
    v.audio.url = url;
    v.audio.muted = !soundOn();
    if (v.playing) play(true);                            // started before it was there: in step from here
  } catch { /* played without */ }
}

async function showMap(v) {
  const on = $('#cutMap').checked;
  if (!v || !(v.d.place?.archive || v.d.place?.set)) return;
  if (on && !v.layer.level) $('#cutTime').textContent = 'Reading the map…';
  try { await v.layer.set({ map: on }); } catch (e) { fail(e); }
  if (view === v) v.draw();
}

function closeShow() {
  const v = view;
  if (!v) return;
  view = null;
  v.playing = false;
  v.fly.dispose();
  cancelAnimationFrame(v.raf);
  v.audio?.pause();
  if (v.audio?.url) URL.revokeObjectURL(v.audio.url);
  v.ro.disconnect();
  v.gizmo.detach();
  v.gizmo.dispose();
  v.layer.dispose();
  v.controls.dispose();
  v.renderer.dispose();
  v.renderer.domElement.remove();
  $('#cutPlay').textContent = 'Play';
  for (const id of ['#cutPlay', '#cutScrub', '#cutExport', '#cutImport']) $(id).disabled = true;
}

function play(on) {
  const v = view;
  if (!v) return;
  v.playing = on;
  $('#cutPlay').textContent = on ? 'Pause' : 'Play';
  cancelAnimationFrame(v.raf);
  if (!on) { v.audio?.pause(); v.draw(); return; }
  if (v.frame >= v.frames - 1) v.frame = 0;
  const from = v.frame, t0 = performance.now();
  if (v.audio && from / 30 < (v.audio.duration || Infinity)) {
    v.audio.currentTime = from / 30;
    v.audio.play().catch(() => {});
  }
  const step = () => {
    if (view !== v || !v.playing) return;
    // in step with the sound while it plays (it starts a moment late), else by the clock
    const a = v.audio, heard = a && !a.paused && !a.ended && a.currentTime > from / 30;
    v.frame = Math.min(v.frames - 1, heard ? Math.floor(a.currentTime * 30) : Math.max(v.frame, from + Math.floor((performance.now() - t0) * 0.03)));
    v.draw();
    if (v.frame >= v.frames - 1) { play(false); return; }
    v.raf = requestAnimationFrame(step);
  };
  v.raf = requestAnimationFrame(step);
}

// ---------------------------------------------------------------- editing
const edits = (v) => ({ moves: v.d.moves, shots: v.d.shot_edits, cuts: v.d.cuts, cast: v.d.cast, models: v.d.models, added: v.d.added,
                        removed: v.d.removed, dissolves: v.d.dissolves, sound: v.d.stream, replaces: v.d.replaces });

// what was changed goes to the server, and the motion comes back as the game will have it; the view stays where it is
async function store(v, next, keep) {
  if (!keep) { v.undo.push(structuredClone(edits(v))); v.redo = []; }
  try {
    await call('cutscenes_set', { show: v.show, ...next });
    const { d, data } = await loadShow(v.show);
    if (view !== v) return;
    const heard = v.d.stream !== d.stream;
    v.d = d;
    v.data = data;
    await v.layer.recast(d, data);
    if (view !== v) return;
    v.frames = v.layer.frames;
    v.frame = Math.min(v.frame, v.frames - 1);
    $('#cutScrub').max = v.frames - 1;
    if (v.pick && !/^point:/.test(v.pick) && !d.tracks.some((t) => t.name === v.pick)) v.pick = null;
    if (heard) { v.audio?.pause(); v.audio = null; if (d.sound) sound(v); }
    v.shot = v.layer.shotAt(v.frame);
    drawPath(v);
    v.lastShot = null;
    call('cutscenes').then((x) => { info = x; drawShows(); drawMovies(); });
    drawEdit();
    v.draw();
  } catch (e) { fail(e); }
}

function range(v) {                                       // [from, to] in frames, as chosen in the panel
  const how = $('#cutRange')?.value || 'shot', a = v.starts[v.shot] || 0;
  if (how === 'all') return [0, v.frames - 1];
  if (how === 'time') return [Math.round(+$('#cutFrom').value * 30), Math.min(v.frames - 1, Math.round(+$('#cutTo').value * 30))];
  if (how === 'on') return [v.frame, v.frames - 1];
  return [a, Math.min(v.frames - 1, a + (v.d.shots[v.shot]?.frames || v.frames) - 1)];
}

function addMove(v, m) {
  const own = (v.d.added || []).find((x) => x.track === m.track && !x.hold);
  if (own && !m.fov) {                                    // one of yours is put there, for the whole cutscene
    const added = structuredClone(v.d.added), e = added.find((x) => x.track === m.track);
    e.at = e.at.map((x, i) => Math.round((x + (m.move?.[i] || 0)) * 1000) / 1000);
    e.turn = Math.round(((+e.turn || 0) + (m.turn || 0)) * 10) / 10;
    store(v, { added });
    return;
  }
  const [from, to] = range(v), ease = Math.round((+$('#cutEase')?.value || 0) * 30);
  const out = { track: m.track, from, to, move: m.move || [0, 0, 0], turn: m.turn || 0 };
  for (const k of ['tilt', 'fov']) if (m[k]) out[k] = m[k];
  if (ease) out.ease = ease;
  store(v, { moves: [...v.d.moves, out] });
}

async function undo(v, back) {
  const [a, b] = back ? [v.undo, v.redo] : [v.redo, v.undo];
  if (!a.length) return;
  b.push(structuredClone(edits(v)));
  await store(v, a.pop(), true);
}

function viewAsCamera(v) {                                // what is on the screen, as the show's camera has it
  const c = v.camera, e = new THREE.Euler().setFromQuaternion(c.quaternion, 'YXZ');
  const wide = 2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(c.fov) / 2) / WIDE);
  return [c.position.x, c.position.y, c.position.z, e.x, e.y, 0, wide].map((x) => Math.round(x * 1e5) / 1e5);
}

function cutHere(v) {
  const s = v.shot, a = v.starts[s] || 0;
  if (v.frame <= a) { $('#cutMsg').textContent = 'Go past the start of the shot first: the cut is made where you are.'; return; }
  // shots after the cut move up one; the half after it keeps what was said of the whole
  const shots = [];
  for (const [n, t, on] of v.d.shot_edits) {
    shots.push([n > s ? n + 1 : n, t, on]);
    if (n === s) shots.push([s + 1, t, on]);
  }
  store(v, { cuts: [...v.d.cuts, v.frame].sort((p, q) => p - q), shots });
}

function joinHere(v) {                                    // the cut this shot starts with is taken back
  const s = v.shot, at = v.starts[s];
  if (!v.d.cuts.includes(at)) return;
  store(v, { cuts: v.d.cuts.filter((c) => c !== at),
             shots: v.d.shot_edits.filter(([n]) => n !== s).map(([n, t, on]) => [n > s ? n - 1 : n, t, on]) });
}

// ---------------------------------------------------------------- Blender and back
async function exportScene() {
  const v = view, b = $('#cutExport');
  if (!v) return;
  b.disabled = true;
  try {
    const withMap = $('#cutExportMap') ? $('#cutExportMap').checked : $('#cutMap').checked;
    if (withMap && !v.layer.want.map) $('#cutMsg').textContent = 'Reading the map for the export…';
    await v.layer.set({ people: true, things: true, map: withMap });
    const blob = await sceneGlb(v.layer, (t) => { $('#cutMsg').textContent = t; });
    const a = el('a');
    a.href = URL.createObjectURL(blob);
    a.download = v.show + '.glb';
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 60000);
    $('#cutMsg').textContent = `${v.show}.glb, ${(blob.size / 1e6).toFixed(1)} MB${v.layer.want.map ? ', with the map' : ' (tick "with the map" to have the level in it)'}. `
      + 'In Blender set 30 fps, then File > Import > glTF 2.0. Keep the names. Back: File > Export > glTF 2.0 with Include > Cameras ticked, then Import scene.';
  } catch (e) { fail(e); } finally { b.disabled = false; v.layer.set({ things: $('#cutThings').checked, map: $('#cutMap').checked }); }
}

async function importScene(file) {
  const v = view, msg = $('#cutMsg');
  if (!v || !file) return;
  msg.textContent = `Reading ${file.name}…`;
  try {
    const bytes = new Uint8Array(await file.arrayBuffer());
    let text = '';
    for (let i = 0; i < bytes.length; i += 0x8000) text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    const body = { show: v.show, glb: btoa(text), tracks: v.d.tracks.map((t) => ({ name: t.name, kind: t.kind, of: t.of, code: t.code })) };
    const dry = await call('pup_scene_import', { ...body, dry: true });
    if (view !== v) return;
    const who = (n) => { const t = v.d.tracks.find((x) => x.name === n); return t?.actor && t.actor !== n && t.kind !== 'prop' ? `${t.actor} (${n})` : n; };
    const notes = dry.notes.length ? ' ' + dry.notes.join('. ') + '.' : '';
    if (!dry.changed.length) { msg.textContent = `${file.name}: nothing in it is different from the cutscene.${notes}`; return; }
    msg.textContent = `${file.name} changes ${dry.changed.map(who).join(', ')}.${notes} `;
    const go = el('button', 'primary', 'Put it in the cutscene');
    go.style.marginLeft = '8px';
    go.onclick = async () => {
      go.disabled = true;
      try {
        const done = await call('pup_scene_import', body);
        if (view === v) await store(v, {}, true);
        msg.textContent = `${done.changed.length} part${done.changed.length === 1 ? '' : 's'} in the cutscene. Build puts it in the game. Reset this cutscene takes it out again.`;
      } catch (e) { fail(e); }
    };
    msg.append(go);
  } catch (e) { fail(e); }
}

// a show is filmed in the level of its name, or in the one this cutscene is made in
function sameLevel(show, level) {
  const own = { lvl_bridgend: 'lvl_bridge', lvl_coachend: 'lvl_coach', lvl_coachmid: 'lvl_coach', lvl_stageend: 'lvl_mansintb', lvl_stagemid: 'lvl_msn',
                lvl_stageopn: 'lvl_msn', lvl_diegocar: 'lvl_train', lvl_station: 'lvl_traingood', lvl_tng: 'lvl_woods' };
  const pre = show.split('_pupshow')[0];
  return (own[pre] || pre) === level;
}

function drawEdit() {
  const v = view, box = $('#cutEdit');
  if (!v) return;
  const keep = {};
  for (const id of ['cutRange', 'cutFrom', 'cutTo', 'cutEase']) if ($('#' + id)) keep[id] = $('#' + id).value;
  const scroll = box.scrollTop;
  box.innerHTML = '';
  const d = v.d;
  const inAnims = () => {                                 // this cutscene, on the one picked, in the Animations tab
    const own = new Set((d.added || []).map((x) => x.track));
    const can = d.tracks.filter((t) => !own.has(t.name)).filter((t) => (t.kind === 'character' && t.floats) || (t.kind === 'prop' && t.floats >= 6) || (d.talking && t.kind === 'facial'));
    const t = can.find((q) => q.name === v.pick) || can[0];
    if (t) window.rdrShowPuppet?.(v.show, t.name, v.frame);
  };
  if (d.talking) {
    const b = el('button', 'ghost', 'Show in Animations tab');
    b.onclick = inAnims;
    box.append(el('div', 'muted', 'A talking face: nothing in it to move.'), b);
    return;
  }
  const row = (...kids) => { const r = el('div'); r.style.cssText = 'display:flex;gap:6px;margin:5px 0;align-items:center'; r.append(...kids); box.append(r); return r; };
  const btn = (text, fn, title, cls = 'ghost') => { const b = el('button', cls, text); b.onclick = fn; if (title) b.title = title; b.style.flex = '1'; return b; };
  const num = (label, id, val, step = '0.1', into = box) => {
    const l = el('label'), i = el('input');
    l.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:8px;margin:3px 0';
    i.type = 'number';
    i.step = step;
    i.value = val;
    if (id) i.id = id;
    i.style.width = '84px';
    l.append(el('span', null, label), i);
    into.append(l);
    return i;
  };

  const tip = el('div', 'muted', 'Fly: W A S D, Q and E down and up, Shift faster, right mouse button to look. Click anyone, anything or the camera, and drag it.');
  tip.style.cssText = 'font-size:11px;line-height:1.5;margin-bottom:6px';
  box.append(tip);
  const who = el('select');
  who.style.width = '100%';
  who.id = 'cutWho';
  who.append(Object.assign(el('option', null, 'Pick who or what…'), { value: '' }));
  for (const t of d.tracks) {
    if (t.kind === 'facial' || t.floats < 6) continue;
    const o = el('option', null, t.kind === 'camera' ? 'Camera' : t.kind === 'prop' || !t.actor || t.actor === t.name
      ? t.name : `${t.actor} (${t.name})`);
    o.value = t.name;
    who.append(o);
  }
  who.value = /^point:/.test(v.pick || '') ? 'camera' : v.pick || '';
  who.onchange = () => choose(v, who.value || null);
  box.append(who);
  const mode = (m, text) => { const b = btn(text, () => { v.mode = m; drawEdit(); v.draw(); }); if (v.mode === m) b.className = 'primary'; return b; };
  row(mode('translate', 'Move'), mode('rotate', 'Turn'), btn('Go to', () => {
    const g = v.pick && grip(v);
    if (!g) return;
    freeLook();
    const back = new THREE.Vector3(0, 0.25, 1).applyQuaternion(v.camera.quaternion).setY(0.35).normalize().multiplyScalar(3);
    v.camera.position.copy(g.p).add(back);
    v.controls.target.copy(g.p);
    v.camera.lookAt(g.p);
    v.draw();
  }, 'Fly to the one picked'));
  if (!d.new && !(d.added || []).some((x) => x.track === v.pick)) row(btn('Show in Animations tab', inAnims, 'The one picked (or the first of the cast) on its own, with its Blender export and import'));

  const when = el('select');
  when.id = 'cutRange';
  when.style.flex = '1';
  for (const [k, t] of [['shot', 'This shot'], ['all', 'The whole cutscene'], ['on', 'From here to the end'], ['time', 'From one time to another']])
    when.append(Object.assign(el('option', null, t), { value: k }));
  row(el('span', null, 'For'), when);
  const times = el('div');
  box.append(times);
  num('From second', 'cutFrom', keep.cutFrom ?? 0, '0.1', times);
  num('To second', 'cutTo', keep.cutTo ?? (v.frames / 30).toFixed(1), '0.1', times);
  const ease = num('Ease in and out (seconds)', 'cutEase', keep.cutEase ?? 0);
  ease.title = 'How long the change takes to come in and go out again (0: at once)';
  when.value = keep.cutRange || 'shot';
  const dates = () => { times.style.display = when.value === 'time' ? '' : 'none'; };
  when.onchange = dates;
  dates();

  const more = el('details');
  more.append(el('summary', 'muted', 'By numbers'));
  const x = num('X (m)', null, 0, '0.1', more), y = num('Y, up (m)', null, 0, '0.1', more), z = num('Z (m)', null, 0, '0.1', more);
  const turn = num('Turn (degrees)', null, 0, '5', more), tilt = num('Tilt (degrees)', null, 0, '5', more);
  const fov = num('Camera zoom (degrees)', null, 0, '1', more);
  const add = btn('Apply', () => {
    const m = { track: who.value, move: [+x.value || 0, +y.value || 0, +z.value || 0], turn: +turn.value || 0, tilt: +tilt.value || 0,
                fov: who.value === 'camera' ? +fov.value || 0 : 0 };
    if (!m.track || !(m.move.some(Boolean) || m.turn || m.tilt || m.fov)) {
      $('#cutMsg').textContent = 'Pick who or what, and type how far to move or turn it.';
      return;
    }
    addMove(v, m);
  }, null, '');
  add.id = 'cutApply';
  more.append(add);
  box.append(more);

  const ctx = {
    v, d, box, row, btn, store: (next) => store(v, next), choose: (name) => choose(v, name), frame: () => v.frame, spot: (name) => spotOf(v, name),
    say: (t) => { $('#cutMsg').textContent = t; }, here: () => viewAsCamera(v),
    lens: () => Math.round(THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(v.camera.fov) / 2) / WIDE))),
    setLens: (x) => { freeLook(); v.camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(THREE.MathUtils.degToRad(x) / 2) * WIDE)); v.camera.updateProjectionMatrix(); v.draw(); },
    goTo: (c, k) => { freeLook(); v.camera.position.set(c[0], c[1], c[2]); v.camera.rotation.set(c[3], c[4], 0, 'YXZ'); lookAhead(v.camera, v.controls); v.frame = k; v.draw(); },
    pickPoint: (i) => choose(v, 'point:' + i),
    shot: { n: v.shot, from: v.starts[v.shot] || 0, to: Math.min(v.frames, (v.starts[v.shot] || 0) + (d.shots[v.shot]?.frames || v.frames)) - 1 },
    shows: (() => {                                        // a movie's show by where the game plays it, with the movie's title
      const films = new Map((info?.movies || []).map((m) => [m.show, m]));
      return (info?.shows || []).filter((s) => !s.mine && s.seconds && d.new
        && (films.has(s.show) ? films.get(s.show).level === d.new.level : sameLevel(s.show, d.new.level)))
        .map((s) => [s.show, films.get(s.show)?.title || nice(s.show)]);
    })(),
  };
  castPanel(ctx).catch((e) => fail(e));
  const camBox = el('div');
  box.append(camBox);
  const drawCam = () => { camBox.innerHTML = ''; cameraPanel({ ...ctx, box: camBox, row: (...kids) => { const x = row(...kids); camBox.append(x); return x; },
    shot: { n: v.shot, from: v.starts[v.shot] || 0, to: Math.min(v.frames, (v.starts[v.shot] || 0) + (d.shots[v.shot]?.frames || v.frames)) - 1 } }); };
  drawCam();

  box.append(el('h3', null, 'Shots'));
  const join = btn('Join to the one before', () => joinHere(v), 'Takes back the cut this shot starts with');
  row(btn('Cut here', () => cutHere(v), 'Makes two shots of this one, where you are: each can have its own camera and people'), join);
  const head = el('div', null), list = el('div');
  head.style.cssText = 'font-size:12px;margin:6px 0 2px';
  box.append(head, list);
  let camOf = v.shot;
  v.onShot = () => {
    const s = v.shot;
    if (camOf !== s) { camOf = s; drawCam(); }
    head.textContent = d.shots.length ? `Shown in shot ${s + 1}:` : '';
    join.disabled = !d.cuts.includes(v.starts[s]);
    list.innerHTML = '';
    if (!d.shots.length) return;
    for (const t of d.tracks) {
      if (t.kind === 'camera' || t.kind === 'facial') continue;
      const l = el('label'), c = el('input');
      l.style.cssText = 'display:flex;gap:6px;align-items:center;margin:2px 0';
      c.type = 'checkbox';
      c.checked = d.shots[s].shown.includes(t.name);
      c.onchange = () => store(v, { shots: [...d.shot_edits.filter((q) => q[0] !== s || q[1] !== t.name), [s, t.name, c.checked]] });
      l.append(c, el('span', null, t.kind === 'prop' || !t.actor || t.actor === t.name ? t.name : `${t.actor} (${t.name})`));
      list.append(l);
    }
  };
  v.lastShot = v.shot;

  ownPanel(ctx);
  box.append(el('h3', null, 'Changes'));
  const u = btn('Undo', () => undo(v, true), 'Ctrl+Z'), r = btn('Redo', () => undo(v, false), 'Ctrl+Y');
  u.disabled = !v.undo.length;
  r.disabled = !v.redo.length;
  row(u, r);
  if (!d.moves.length && !d.cuts.length && !d.shot_edits.length && !(d.replaced || []).length) box.append(el('div', 'muted', 'None yet.'));
  d.moves.forEach((m, i) => {
    const what = m.glide ? 'glides into the shot' : m.path || m.look || m.follow || m.shake ? [m.path ? `${m.path.length} point${m.path.length === 1 ? '' : 's'}` : '',
      m.look ? `looks at ${m.look.track}` : '', m.follow ? `goes with ${m.follow.track}` : '', m.shake ? 'hand held' : ''].filter(Boolean).join(', ') : m.set ? 'stands still' : [
      m.move?.some(Boolean) ? `moved ${m.move.map((q) => +(+q).toFixed(2)).join(', ')}` : '', m.turn ? `turned ${+(+m.turn).toFixed(1)}°` : '',
      m.tilt ? `tilted ${+(+m.tilt).toFixed(1)}°` : '', m.fov ? `zoom ${m.fov}°` : ''].filter(Boolean).join(', ');
    const l = el('div'), rm = el('button', 'ghost', 'Remove');
    l.style.cssText = 'display:flex;justify-content:space-between;gap:6px;font-size:12px;margin:3px 0;align-items:center';
    l.append(el('span', null, `${m.track === 'camera' ? 'Camera' : m.track}: ${what} (${(m.from / 30).toFixed(1)} to ${(m.to / 30).toFixed(1)} s)`), rm);
    rm.onclick = () => store(v, { moves: d.moves.filter((_, k) => k !== i) });
    box.append(l);
  });
  for (const t of d.replaced || []) box.append(Object.assign(el('div', 'muted', `${t}: brought in from Blender (Animations)`), { style: 'font-size:12px' }));
  const reset = btn('Reset this cutscene', async () => {
    await store(v, { moves: [], shots: [], cuts: [], cast: {}, models: {}, added: [], removed: [], dissolves: [], sound: '', replaces: '', put_back: ['*'] });
  });
  reset.style.marginTop = '8px';
  const any = d.moves.length || d.cuts.length || d.shot_edits.length || (d.replaced || []).length || Object.keys(d.cast || {}).length
    || Object.keys(d.models || {}).length || (d.added || []).length || (d.removed || []).length || (d.dissolves || []).length;
  reset.disabled = !any;
  v.onShot();
  row(reset);
  if (d.new) {
    const gone = btn('Delete this cutscene', async () => {
      if (!gone.dataset.sure) { gone.dataset.sure = '1'; gone.textContent = 'Really delete it?'; return; }
      try {
        await call('cutscenes_set', { show: v.show, delete: true });
        closeShow();
        $('#cutEdit').innerHTML = '';
        info = await call('cutscenes');
        drawShows();
        $('#cutMsg').textContent = 'Deleted.';
      } catch (e) { fail(e); }
    });
    row(gone);
  }
  box.scrollTop = scroll;
}

// the keys of this tab, before the page's own (its Ctrl+Z is the disc's undo, its W A S D the 3D editor's)
addEventListener('keydown', (e) => {
  const v = view;
  if (!v || !$('#tab-cutscenes').classList.contains('on')) return;
  if (typing()) return;
  if ((e.ctrlKey || e.metaKey) && ['KeyZ', 'KeyY'].includes(e.code)) {
    e.preventDefault();
    e.stopImmediatePropagation();
    undo(v, e.code === 'KeyZ' && !e.shiftKey);
    return;
  }
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.code === 'Space') { e.preventDefault(); e.stopImmediatePropagation(); play(!v.playing); }
  else if (e.code === 'Escape') choose(v, null);
}, true);

// ---------------------------------------------------------------- the tab
let wired = false;
window.rdrCutscenes = {
  async open() {
    if (!wired) {
      wired = true;
      $('#cutProto').onchange = async () => {
        try {
          await call('cutscenes_set', { proto: $('#cutProto').value });
          info = await call('cutscenes');
          drawMovies();
        } catch (e) { $('#cutProtoNote').textContent = e.message; }
      };
      $('#cutFilter').oninput = () => info && drawShows();
      $('#cutNew').onclick = () => newCutscene($('#cutNewForm'), async (o) => {
        let n = 90;
        while (info.shows.some((s) => s.show === `${o.level}_pupshow_${n}`)) n++;
        const show = `${o.level}_pupshow_${n}`;
        await call('cutscenes_set', { show, new: o });
        info = await call('cutscenes');
        drawShows();
        $('#cutCam').checked = false;
        await openShow(show);
      }).catch(fail);
      $('#cutPlay').onclick = () => play(!view?.playing);
      $('#cutExport').onclick = exportScene;
      $('#cutImport').onclick = () => {
        const f = el('input');
        f.type = 'file';
        f.accept = '.glb';
        f.onchange = () => importScene(f.files[0]);
        f.click();
      };
      $('#cutScrub').oninput = () => {
        const at = +$('#cutScrub').value;                 // before anything is drawn: a picture puts the slider where it is
        if (!view) return;
        if (view.playing) play(false);
        view.frame = at;
        view.draw();
      };
      $('#cutCam').onchange = () => view?.draw();
      $('#cutMap').onchange = () => showMap(view);
      $('#cutThings').onchange = () => view?.layer.set({ things: $('#cutThings').checked });
      const fs = $('#cutFlySpeed');
      if (fs) {
        const say = () => { $('#cutFlySpeedSay').textContent = fs.value + '×'; };
        fs.onfocus = () => { fs.value = String(flySpeed()); say(); };
        fs.value = String(flySpeed()); say();
        fs.oninput = () => { try { localStorage.setItem('rdr.flySpeed', fs.value); } catch { /* no storage */ } say(); };
      }
      const snd = $('#cutSound');
      if (snd) {
        snd.checked = localStorage.getItem('rdr.cutSound') !== '0';
        snd.onchange = () => {
          localStorage.setItem('rdr.cutSound', snd.checked ? '1' : '0');
          if (view?.audio) view.audio.muted = !snd.checked;
        };
      }
    }
    if (info) return;
    $('#cutMsg').textContent = 'Reading the cutscenes…';
    try {
      info = await call('cutscenes');
      drawMovies();
      drawShows();
      $('#cutMsg').textContent = 'Pick a cutscene on the left.';
    } catch (e) { fail(e); }
  },
  leave() { if (view?.playing) play(false); },
  async show(name, track, frame) {                        // from the Animations tab: this cutscene, on one of its parts
    for (let i = 0; i < 80 && !info; i++) await new Promise((r) => setTimeout(r, 250));
    await openShow(name);
    if (track && view && view.d.tracks.some((t) => t.name === track && t.floats >= 6)) choose(view, track);
    if (frame && view) { view.frame = Math.min(frame, view.frames - 1); view.draw(); }
  },
  // from a camera of the 3D editor: the cutscene whose camera comes nearest to it, seen from behind that camera
  async camera(near, name) {
    for (let i = 0; i < 80 && !info; i++) await new Promise((r) => setTimeout(r, 250));
    const close = near.distance != null && near.distance < 6;
    await this.show(near.show, 'camera', near.frame);
    const v = view;
    if (!v?.layer.cam) return;
    const c = cameraAt(v, v.frame), back = new THREE.Vector3(0.6, 0.5, 2.2).applyEuler(new THREE.Euler(c[3], c[4], c[5], 'YXZ'));
    freeLook();
    v.camera.position.set(c[0], c[1], c[2]).add(back);
    v.camera.lookAt(c[0], c[1], c[2]);
    lookAhead(v.camera, v.controls);
    choose(v, 'camera');
    $('#cutMsg').textContent = close
      ? `${name} is ${near.distance} m from this cutscene's camera at ${(near.frame / 30).toFixed(1)} s. The camera is picked: drag it.`
      : `${name} is a camera the level's own scripts use, not a cutscene's. This is the nearest cutscene camera of the level (${near.distance} m away).`;
  },
  get view() { return view; },
  importScene,
};
