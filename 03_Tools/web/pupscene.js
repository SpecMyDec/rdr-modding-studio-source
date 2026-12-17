// A puppet show (the game's real time cutscenes) around a part of it: the other people, the weapons and things they
// carry, the level it was filmed in, and its own camera. Used by the Animations tab (one part at a time, the rest added
// as wanted) and by Level > Cutscenes (the whole show). Server: pup_scene(.bin), pup_prop, character_rig, render_geometry.
//
// People are posed the way anim3d.js poses a character (YZX, root translation then a rotation a bone); a show's root is at
// its place in the level. Its camera: position, rotation (Y, then X, then Z; it looks down -Z) and the field of view.

import * as THREE from 'three';
import { parseSkeleton, bindPositions, faceMorphs, setFace } from './anim3d.js';

export async function loadShow(show) {
  const r = await fetch('/api/pup_scene?show=' + encodeURIComponent(show));
  const d = await r.json();
  if (!r.ok || d.ok === false) throw new Error(d.error_text || d.error || r.statusText);
  const buf = await (await fetch('/api/pup_scene.bin?show=' + encodeURIComponent(show))).arrayBuffer();
  return { d, data: new Float32Array(buf, 0, Math.floor(buf.byteLength / 4)) };
}

// ---------------------------------------------------------------- one character
async function person(t, redraw) {
  const skelName = encodeURIComponent(t.code + '.skel'), file = encodeURIComponent(t.code + '_lods.rsc');
  const [text, rig] = await Promise.all([
    fetch(`/api/rig_skel?archive=SWAT.DAT&skel=${skelName}&name=${encodeURIComponent(t.code)}`)
      .then((r) => (r.ok ? r.text() : '')),
    fetch(`/api/character_rig?archive=SWAT.DAT&name=${file}&lod=0&skel=${skelName}&skel_archive=SWAT.DAT&face=1`)
      .then((r) => r.json()),
  ]);
  if (!text || !rig.positions) return null;
  const bones = parseSkeleton(text);
  const bind = bindPositions(bones);
  const objs = bones.map(() => new THREE.Bone());
  const root = new THREE.Group();
  bones.forEach((b, i) => (b.parent >= 0 ? objs[b.parent] : root).add(objs[i]));
  const skel = new THREE.Skeleton(objs, bind.map((p) => new THREE.Matrix4().makeTranslation(-p[0], -p[1], -p[2])));
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(rig.positions, 3));
  if (rig.uvs && rig.uvs.length * 3 === rig.positions.length * 2)
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(rig.uvs, 2));
  geo.setAttribute('skinIndex',
    new THREE.Uint16BufferAttribute(rig.skin_index.map((i) => Math.min(i, bones.length - 1)), 4));
  geo.setAttribute('skinWeight', new THREE.Float32BufferAttribute(rig.skin_weight, 4));
  geo.setIndex(rig.indices);
  const slots = [...new Set((rig.groups || []).map((g) => g.texture))];
  if (!slots.length) slots.push(null);
  const mats = slots.map((slot) => {
    if (slot == null || !geo.getAttribute('uv'))
      return new THREE.MeshBasicMaterial({ color: 0xc8bda8, side: THREE.DoubleSide });
    return new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, transparent: true, alphaTest: 0.35,
      map: picture(`/api/character.png?archive=SWAT.DAT&name=${file}&i=${slot}`, redraw) });
  });
  for (const g of rig.groups || []) geo.addGroup(g.start, g.count, Math.max(0, slots.indexOf(g.texture)));
  if (!(rig.groups || []).length) geo.addGroup(0, rig.indices.length, 0);
  faceMorphs(geo, rig.face);
  const mesh = new THREE.SkinnedMesh(geo, mats.length === 1 ? mats[0] : mats);
  const group = new THREE.Group();
  group.add(root, mesh);
  mesh.bind(skel, new THREE.Matrix4());
  mesh.frustumCulled = false;
  const driven = t.floats ? Math.min(bones.length, Math.floor((t.floats - 3) / 3)) : 0;
  const e = new THREE.Euler();
  const head = bones.findIndex((b) => b.name.toLowerCase() === 'head');
  return {
    track: t,
    group,
    head: bind[head < 0 ? 0 : head],
    parts: { geo, mats, bones, bind, driven },             // for the Blender export (sceneglb.js)
    face(a, o, many) { setFace(mesh, a, o, many); },
    pose(a, o) {
      for (let i = 0; i < bones.length; i++) {
        const b = bones[i], q = o + 3 + 3 * i;
        if (i < driven) objs[i].quaternion.setFromEuler(e.set(a[q], a[q + 1], a[q + 2], 'YZX'));
        else objs[i].quaternion.identity();
        if (b.parent < 0 && driven) objs[i].position.set(a[o], a[o + 1], a[o + 2]);    // a show's place is the root's own
        else objs[i].position.set(b.offset[0], b.offset[1], b.offset[2]);
      }
    },
    dispose() { geo.dispose(); skel.dispose(); for (const m of mats) { m.map?.dispose(); m.dispose(); } },
  };
}

function picture(url, redraw, raw, done) {
  const t = new THREE.TextureLoader().load(url, (x) => { done?.(x); redraw?.(); });
  t.colorSpace = raw ? THREE.NoColorSpace : THREE.SRGBColorSpace;
  t.flipY = false;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

// ---------------------------------------------------------------- a weapon or thing
async function thing(t, redraw) {
  let m = null;
  if (t.actor) {
    const r = await fetch('/api/pup_prop?name=' + encodeURIComponent(t.actor));
    if (r.ok) m = await r.json();
  }
  const group = new THREE.Group();
  let mats, geo;
  if (m && m.positions?.length) {
    geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(m.positions, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(m.uvs, 2));
    geo.setIndex(m.indices);
    const pics = {};
    mats = m.groups.map((g, i) => {
      geo.addGroup(g.start, g.count, i);
      if (!g.texture) return new THREE.MeshBasicMaterial({ color: 0x8a8378, side: THREE.DoubleSide });
      pics[g.texture] ||= picture(m.textures[g.texture], redraw);
      return new THREE.MeshBasicMaterial({ map: pics[g.texture], side: THREE.DoubleSide, transparent: true, alphaTest: 0.35 });
    });
  } else {                                                // no model by that name: a marker at its place
    geo = new THREE.BoxGeometry(0.12, 0.12, 0.12);
    mats = [new THREE.MeshBasicMaterial({ color: 0xffcf6b })];
  }
  group.add(new THREE.Mesh(geo, mats.length === 1 ? mats[0] : mats));
  group.rotation.order = 'YZX';
  return {
    track: t,
    group,
    real: !!m,
    parts: m ? { geo, mats } : null,
    pose(a, o) {
      group.position.set(a[o], a[o + 1], a[o + 2]);
      if (t.floats >= 6) group.rotation.set(a[o + 3], a[o + 4], a[o + 5], 'YZX');
    },
    dispose() { geo.dispose(); for (const x of mats) { x.map?.dispose(); x.dispose(); } },
  };
}

// ---------------------------------------------------------------- the level
// A shadow laid on the ground. The PS2's picture darkens by its colour (mid grey leaves the ground as it is); the Xbox's by
// its alpha, its colour the other way round -- black where there is no shadow, which as a colour blacked the trench out.
function shadowBy(m, tex) {
  const im = tex.image, c = document.createElement('canvas');
  c.width = c.height = 32;
  const g = c.getContext('2d', { willReadFrequently: true });
  g.drawImage(im, 0, 0, 32, 32);
  const p = g.getImageData(0, 0, 32, 32).data;
  let low = 255;
  for (let i = 3; i < p.length; i += 4) low = Math.min(low, p[i]);
  if (low > 245) return;
  m.blendSrc = THREE.ZeroFactor;
  m.blendDst = THREE.SrcAlphaFactor;
  m.needsUpdate = true;
}

// The last few levels read are kept (several thousand triangles each). What is kept is the shapes and pictures only: each
// view puts up its own copy. One copy for all moved out of the Animations tab's view when the Cutscenes tab drew the same
// level, and the box stayed ticked with no map there (the user's report, 2026-12-16).
const maps = new Map();
async function levelModel(place, redraw) {
  const all = await Promise.all([place, ...(place.also || [])].map((p) => readLevel(p, redraw)));
  const group = new THREE.Group(), zones = new Map();
  for (const l of all) {
    for (const p of l.parts) {
      const mesh = new THREE.Mesh(p.geo, p.mats);
      mesh.renderOrder = p.order;
      group.add(mesh);
      if (/anim/i.test(p.name)) zones.set(p.name.toLowerCase(), { mesh, pivot: p.pivot });
    }
  }
  return { group, zones, count: group.children.length };
}

async function readLevel(place, redraw) {
  const key = place.set ? 'set|' + place.set : `${place.archive}|${place.area}|${place.only || ''}`;
  if (maps.has(key)) return maps.get(key);
  const q = `archive=${encodeURIComponent(place.archive)}&area=${encodeURIComponent(place.area)}`;
  const g = await (await fetch(place.set ? '/api/pup_place?movie=' + place.set : '/api/render_geometry?' + q)).json();
  if (!g.meshes) throw new Error(g.error || 'the level has no models');
  const only = place.only ? new RegExp(place.only, 'i') : null;
  const parts = [], mats = new Map();
  const mat = (i, second, lit, tint, faint) => {
    if (second && tint && !(tint[3] > 0)) tint = null;
    const k = [i, second, lit, faint, (tint || []).map((n) => n.toFixed(3))].join('|');
    if (mats.has(k)) return mats.get(k);
    const m = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide, vertexColors: lit, transparent: true,
                                            alphaTest: second || i == null ? 0 : 0.35 });
    const url = place.set ? g.pictures[i] : `/api/texture.png?${q}&i=${i}`;
    if (i != null && url) m.map = picture(url, redraw, second, second ? (x) => shadowBy(m, x) : null);
    if (tint) m.color.setRGB(tint[0], tint[1], tint[2]);
    if (faint) Object.assign(m, { opacity: 0.13, alphaTest: 0, depthWrite: false });   // frosted glass
    if (second) {                                         // a shadow laid on the ground: ground x shadow x 2, as the 3D editor
      m.blending = THREE.CustomBlending;
      m.blendSrcAlpha = THREE.ZeroFactor;                 // the picture's own alpha stays: darkened too, the page behind it
      m.blendDstAlpha = THREE.OneFactor;                  // showed through the Animations tab's view wherever there was shade
      m.blendSrc = THREE.DstColorFactor;
      m.blendDst = i == null ? THREE.ZeroFactor : THREE.SrcColorFactor;
      m.depthWrite = false;
      m.polygonOffset = true;
      m.polygonOffsetFactor = m.polygonOffsetUnits = -1;
    }
    mats.set(k, m);
    return m;
  };
  for (const m of g.meshes) {
    const name = m.name || '';
    if (/crack0[2-9]/i.test(name) || (only && !only.test(name))) continue;      // a thing's broken states are not there yet
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(m.positions, 3));
    const lit = !!m.lit && m.colors?.length === m.positions.length;
    if (lit) geo.setAttribute('color', new THREE.Float32BufferAttribute(m.colors, 3));
    const uv = m.uvs?.length * 3 === m.positions.length * 2;
    if (uv) geo.setAttribute('uv', new THREE.Float32BufferAttribute(m.uvs, 2));
    geo.setIndex(m.indices);
    const runs = m.groups?.length ? m.groups : [{ start: 0, count: m.indices.length, texture: m.texture }];
    const list = runs.map((p, i) => {
      geo.addGroup(p.start, p.count, i);
      return mat(uv ? p.texture ?? null : null, !!m.second_pass, lit, p.colour, p.faint);
    });
    parts.push({ name, geo, mats: list, order: m.second_pass ? 1 : 0, pivot: m.anim?.pivot || null });
  }
  const out = { parts };
  maps.set(key, out);
  for (const old of [...maps.keys()].slice(0, -4)) maps.delete(old);
  return out;
}

// ---------------------------------------------------------------- the show
export class PupLayer {
  constructor(show, d, data, redraw) {
    Object.assign(this, { show, d, data, redraw, people: null, things: null, level: null, except: null,
                          want: { people: false, things: false, map: false } });
    this.group = new THREE.Group();
    this.frames = Math.floor(data.length / d.stride);
    this.starts = [];
    let at = 0;
    for (const s of d.shots) { this.starts.push(at); at += s.frames; }
    this.cam = d.tracks.find((t) => t.kind === 'camera');
    this.off = new THREE.Vector3();
    this.faces = new Map(d.tracks.filter((t) => t.kind === 'facial' && t.of).map((t) => [t.of, t]));      // who: their face's track
  }

  // the cast changed: those who are still the same stay, the others are read anew
  async recast(d, data) {
    const sig = (t) => [t.name, t.kind, t.code, t.actor, t.floats, t.of].join('|'), now = new Map(d.tracks.map((t) => [sig(t), t]));
    for (const kind of ['people', 'things']) {
      if (!this[kind]) continue;
      const stay = [];
      for (const a of this[kind]) {
        const t = now.get(sig(a.track));
        if (t) { a.track = t; stay.push(a); now.delete(sig(t)); } else { a.group.removeFromParent(); a.dispose(); }
      }
      this[kind] = stay;
    }
    Object.assign(this, { d, data, frames: Math.floor(data.length / d.stride), cam: d.tracks.find((t) => t.kind === 'camera') });
    this.faces = new Map(d.tracks.filter((t) => t.kind === 'facial' && t.of).map((t) => [t.of, t]));
    this.starts.length = 0;
    let at = 0;
    for (const s of d.shots) { this.starts.push(at); at += s.frames; }
    const make = async (kind, fn, test) => {
      if (!this[kind]) return;
      const have = new Set(this[kind].map((a) => a.track.name)), list = this[kind];
      await Promise.all(d.tracks.filter((t) => test(t) && !have.has(t.name)).map(async (t) => {
        try {
          const a = await fn(t, this.redraw);
          if (!a) return;
          if (this.gone || this.d !== d) { a.dispose(); return; }
          list.push(a);
          this.group.add(a.group);
        } catch (e) { console.warn('cutscene', t.name, e); }
      }));
    };
    await Promise.all([make('people', person, (t) => t.kind === 'character' && t.code), make('things', thing, (t) => t.kind === 'prop')]);
    this.pose(Math.min(this.k || 0, this.frames - 1));
    this.redraw?.();
  }

  // where the one who plays a track stands at frame k, or the first time after it that they are seen; null: never
  spot(track, k = 0) {
    const t = this.d.tracks.find((x) => x.name === track);
    if (!t || t.floats < 6) return null;
    for (let f = k; f < this.frames; f += 5) {
      const o = f * this.d.stride + t.offset, a = this.data;
      const seen = !this.d.shots.length || this.d.shots[this.shotAt(f)].shown.includes(track);
      if (seen && (a[o] || a[o + 2])) return { frame: f, at: new THREE.Vector3(a[o], a[o + 1], a[o + 2]) };
    }
    return k ? this.spot(track, 0) : null;
  }

  shotAt(k) {
    let s = 0;
    while (s + 1 < this.starts.length && this.starts[s + 1] <= k) s++;
    return s;
  }

  async set(want) {                                       // {people, things, map}: what is drawn; read the first time it is asked for
    Object.assign(this.want, want);
    const get = (kind, make, test) => {
      if (!this.want[kind] || this[kind]) return null;
      const list = this[kind] = [];
      return Promise.all(this.d.tracks.filter(test).map(async (t) => {
        try {
          const a = await make(t, this.redraw);
          if (!a) return;
          if (this.gone) { a.dispose(); return; }
          list.push(a);
          this.group.add(a.group);
          this.pose(this.k || 0);
          this.redraw?.();
        } catch (e) { console.warn('cutscene', t.name, e); }
      }));
    };
    await Promise.all([get('people', person, (t) => t.kind === 'character' && t.code),
                       get('things', thing, (t) => t.kind === 'prop')]);
    if (this.want.map && !this.level && (this.d.place?.archive || this.d.place?.set)) {
      this.level = await levelModel(this.d.place, this.redraw);
      if (this.gone) return;
      this.group.add(this.level.group);
    }
    this.pose(this.k || 0);
    this.redraw?.();
  }

  pose(k) {
    this.k = k = Math.max(0, Math.min(this.frames - 1, k));
    const base = k * this.d.stride, shot = this.shotAt(k);
    const shown = new Set(this.d.shots.length ? this.d.shots[shot].shown : this.d.tracks.map((t) => t.name));
    for (const kind of ['people', 'things']) {
      for (const a of this[kind] || []) {
        a.group.visible = this.want[kind] && shown.has(a.track.name) && a.track.name !== this.except;
        if (!a.group.visible) continue;
        a.pose(this.data, base + a.track.offset);
        this.drag(a, base + a.track.offset, kind === 'things');
        const f = a.face && this.faces.get(a.track.name);
        if (f) a.face(this.data, base + f.offset, f.floats);
      }
    }
    if (this.level) {
      this.level.group.visible = this.want.map;
      for (const t of this.d.tracks) {                    // a door or a wall of the level the show moves
        if (t.kind !== 'zone' || t.floats < 6) continue;
        const z = this.level.zones.get((t.actor || '').toLowerCase());
        if (!z?.pivot) continue;
        const o = base + t.offset, a = this.data;
        z.mesh.rotation.set(a[o + 3], a[o + 4], a[o + 5], 'YZX');
        this.off.set(...z.pivot).applyEuler(z.mesh.rotation);
        z.mesh.position.set(a[o] - this.off.x, a[o + 1] - this.off.y, a[o + 2] - this.off.z);
      }
    }
    return shot;
  }

  // this.preview {track, move, turn}: one being dragged with the gizmo, round its own place
  drag(a, o, thing) {
    const m = this.preview?.track === a.track.name ? this.preview : null, g = a.group;
    if (thing) {
      if (m) { g.position.x += m.move[0]; g.position.y += m.move[1]; g.position.z += m.move[2]; g.rotation.y += m.turn * Math.PI / 180; }
      return;
    }
    g.rotation.set(0, m ? m.turn * Math.PI / 180 : 0, 0);
    if (!m) { g.position.set(0, 0, 0); return; }
    const d = this.data;
    this.off.set(d[o], d[o + 1], d[o + 2]).applyEuler(g.rotation);
    g.position.set(d[o] - this.off.x + m.move[0], d[o + 1] - this.off.y + m.move[1], d[o + 2] - this.off.z + m.move[2]);
  }

  faceOf(track) { return this.faces.get(track) || null; }

  look(k, camera) {                                       // the show's own camera -> true when it has one
    if (this.d.talking) {                                 // a talking face has none: from in front of it
      const h = this.people?.[0]?.head || [0, 1.6, 0];
      camera.position.set(h[0] - 0.12, h[1] + 0.1, h[2] - 0.75);
      camera.lookAt(h[0], h[1] + 0.06, h[2]);
      camera.fov = 34;
      camera.updateProjectionMatrix();
      return true;
    }
    if (!this.cam) return false;
    const o = Math.max(0, Math.min(this.frames - 1, k)) * this.d.stride + this.cam.offset, a = this.data;
    camera.position.set(a[o], a[o + 1], a[o + 2]);
    camera.rotation.set(a[o + 3], a[o + 4], a[o + 5], 'YXZ');
    // the field of view is across the picture; three.js takes it up and down
    const wide = a[o + 6] || 0.95;
    camera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(wide / 2) * 0.65));
    camera.updateProjectionMatrix();
    return true;
  }

  dispose() {
    this.gone = true;
    this.group.removeFromParent();
    for (const a of [...(this.people || []), ...(this.things || [])]) a.dispose();
  }
}
