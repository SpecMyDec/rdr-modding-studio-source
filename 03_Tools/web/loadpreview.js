// Level > Load screen: a live preview of the level's load screen, drawn the way the game draws it
// (rdrstudio/loadpreview.py has the decoded draw order and numbers).
//
//   startLoadPreview({ canvas, stageBox, archive, live, onNote }) -> handle { dispose(), refreshCharacter(), opts }
//
// live() returns what the page holds now (unsaved edits included): { values: {key: [numbers]}, name, lines, gap,
// scale, code, clip }. The sky, sun, clouds, name and the five camera shots follow it every frame; the character and
// its loop animation are loaded again by refreshCharacter() when the page's picks change.

import * as THREE from 'three';
import { createAnimPlayer, decodeAnim, parseSkeleton } from './anim3d.js';
import { TransformControls } from './TransformControls.js';

const H = 448;
const LIFT = 0.05;                       // the game's screen: 640 x 448 units (stretched across in widescreen)

const CLOUDS = [
  { pts: [[0, 0], [9, -0.75], [40, -0.75], [16, -0.375], [28, 0]], tris: [[0, 1, 3], [1, 2, 3], [0, 3, 4]] },
  { pts: [[0, 0], [40, 0], [9, 0.75]], tris: [[0, 1, 2]] },
  { pts: [[0, 0], [40, 0], [14, 0.75], [26, 0.75]], tris: [[0, 1, 2], [1, 3, 2]] },
];

const num = (v, d = 0) => { const x = parseFloat(v); return Number.isFinite(x) ? x : d; };
const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
const rgb = (c, a = 1) => `rgba(${Math.round(clamp01(c[0]) * 255)},${Math.round(clamp01(c[1]) * 255)},`
  + `${Math.round(clamp01(c[2]) * 255)},${a})`;

export function startLoadPreview({ canvas, stageBox, archive, live, onNote, onNameMove, onShotPick, onExtraPick, onExtraMove }) {
  const note = onNote || (() => {});
  // which console's look (the Xbox has its own colours: the server hands out its own file's, loadhold.as_side)
  const look = () => (window.rdrPlatform && window.rdrPlatform() === 'xbox' ? 'xbox' : 'ps2');
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const opts = { playing: true, shot: -1, loaded: -1, wide: false, film: true, keepName: true, anim: 'loop', freeCam: false };
  // the free camera (2026-12-18, the user: "a Free cam option to fly around the load screen scene"): round the
  // character, who stands at the origin; the game's five shots drawn as camera outlines where they look from
  const free = { target: new THREE.Vector3(0, 1, 0), yaw: 0.6, pitch: 0.25, dist: 4.5, keys: new Set(), fov: 50, last: 0 };
  let freeCamera = null;                  // the free view's camera (for picking a shot outline and Set shot)
  let shotHelpers = null, freeGrid = null;
  let data = null, disposed = false, raf = 0, player = null, glCanvas = null;
  let t = 0, last = performance.now(), shotIdx = 0, shotT = 0, sunP = 0;
  // the loop clip's ground (its feet's lowest point): the end clip keeps it -- in the game the end carries on from the
  // loop, and lifting the end by its OWN lowest point moved the character against the camera (2026-12-10)
  let loopFloor = null;
  const drift = [0, 0, 0];
  let fontPages = [];
  let tint = null, tintImg = null, tintW = 0;      // the film's tint map (screen-edge darkening), at the canvas size                 // per page: { img, tinted: Map(colour -> canvas) }

  // ------------------------------------------------------------------ data
  async function load() {
    const lv = live();
    const q = `load_show_preview?archive=${encodeURIComponent(archive)}`
      + (lv.code ? `&code=${encodeURIComponent(lv.code)}` : '') + (lv.clip ? `&clip=${encodeURIComponent(lv.clip)}` : '')
      + (lv.clipEnd ? `&clip_end=${encodeURIComponent(lv.clipEnd)}` : '');
    const r = await (await fetch('/api/' + q)).json();
    if (disposed) return;
    if (r.error) { note(r.error); return; }
    data = r;
    fontPages = [];
    if (r.font) {
      for (let p = 0; p < r.font.pages; p++) {
        const img = new Image();
        img.src = `/api/load_show_font.png?archive=${encodeURIComponent(archive)}&page=${p}`;
        fontPages.push({ img, mask: null, tinted: new Map() });
      }
    }
    tint = null; tintImg = null;
    if (r.film && r.film.tintmap) {
      tintImg = new Image();
      tintImg.src = `/api/load_show_tex.png?archive=${encodeURIComponent(archive)}&name=filmtintmap.tex`;
    }
    await loadCharacter();
  }
  function tintAt(W) {
    if (!tintImg || !tintImg.complete || !tintImg.naturalWidth) return null;
    if (tint && tintW === W) return tint;
    const c = document.createElement('canvas');
    c.width = W; c.height = H;
    const x = c.getContext('2d');
    x.imageSmoothingEnabled = true;
    x.drawImage(tintImg, 0, 0, W, H);
    const d = x.getImageData(0, 0, W, H).data;
    tint = new Float32Array(W * H);
    for (let i = 0; i < W * H; i++) tint[i] = d[i * 4] / 128;     // 128 = x 1 (the centre, 183, lifts)
    tintW = W;
    return tint;
  }

  async function loadCharacter() {
    clearWeapons();
    if (player) { player.dispose(); player = null; glCanvas = null; }
    const c = data && data.character;
    const bodyClip = opts.anim === 'end' ? (c && c.clip_end) : (c && c.clip);   // Loop / End (2026-12-10, asked)
    if (!c || !bodyClip || !c.skel) { note('No character to show (no animation or skeleton found).'); return; }
    const enc = encodeURIComponent;
    let animBuf, skelText;
    try {
      [animBuf, skelText] = await Promise.all([
        fetch(`/api/load_show_file.bin?archive=${enc(archive)}&name=${enc(bodyClip)}`).then((r) => {
          if (!r.ok) throw new Error(bodyClip + ' not found'); return r.arrayBuffer(); }),
        fetch(`/api/load_show_file.bin?archive=${enc(archive)}&name=${enc(c.skel)}`).then((r) => {
          if (!r.ok) throw new Error(c.skel + ' not found'); return r.text(); }),
      ]);
    } catch (e) { note('Character: ' + e.message); return; }
    if (disposed) return;
    try {
      player = createAnimPlayer(stageBox, animBuf, skelText, {
        stage: true, show: 'model',
        beforeRender: placeCamera,
        afterRender: (cv) => { glCanvas = cv; },
      });
    } catch (e) { note('Character: ' + e.message); return; }
    try {
      const rig = await (await fetch(`/api/character_rig?archive=SWAT.DAT&name=${enc(c.model)}&lod=0`
        + `&skel=${enc(c.skel)}&skel_archive=SWAT.DAT`)).json();
      if (disposed || !player) return;
      if (rig.error) throw new Error(rig.error);
      player.setModel(rig, (slot) => `/api/character.png?archive=SWAT.DAT&name=${enc(c.model)}&i=${slot}`);
      player.setShow('model');
      lightUp();
      skelLast = skelText;
      await loadWeapons(skelText);
      extrasSig = '';                                  // a new stage: the extras built into it again
      await syncExtras();
      note('');
    } catch (e) { note(`${c.model}: ${e.message} (bones shown)`); if (player) player.setShow('skeleton'); }
  }

  // The load show lights its character with one light (LightDirection: the way it shines; LightDiffuse: its colour,
  // red green blue -- see placeLight) and little else -- the side away from it goes nearly black on the game's screen.
  let sun = null, amb = null;
  function lightUp() {
    const st = player && player.stage;
    if (!st) return;
    st.scene.traverse((o) => {
      if (o.isHemisphereLight) o.intensity = 0;
      if (o.isSkinnedMesh) {
        const mats = Array.isArray(o.material) ? o.material : [o.material];
        const lit = mats.map((m) => (m.isMeshBasicMaterial
          ? new THREE.MeshLambertMaterial({ map: m.map, color: m.color, side: m.side, transparent: m.transparent,
            alphaTest: m.alphaTest }) : m));
        o.material = Array.isArray(o.material) ? lit : lit[0];
      }
    });
    if (!sun) {
      sun = new THREE.DirectionalLight(0xffffff, 2.2);
      amb = new THREE.AmbientLight(0xffffff, 0.12);
    }
    st.scene.add(sun, sun.target, amb);
  }
  function placeLight(v) {
    if (!sun) return;
    const d = fn(v, 'LightDirection', 3, 0), ld = fn(v, 'LightDiffuse', 4, 1);
    const len = Math.hypot(d[0], d[1], d[2]) || 1;
    sun.position.set(-d[0] / len, -d[1] / len, -d[2] / len);       // the light shines along LightDirection
    sun.target.position.set(0, 0, 0);
    // LightDiffuse IS the light's colour: red, green, blue (its 4th, alpha, is not used). Read from the game
    // (2026-12-18): the load show copies the four numbers into its light (show +0x160..), and the renderer (0x3BFF70)
    // uploads +0x160, +0x164, +0x168 as the colour, alpha 1. It was read here as a strength and a colour -- every
    // level's (4.67, 1, 1) came out a bright white instead of the game's strong warm red, Bridge's grey a blue.
    // The PS2 holds a vertex's light to twice the texture's colour (128 = x1, 255 = x2): each channel held to 2.
    const cap = (x) => Math.max(0, Math.min(2, x));
    sun.color.setRGB(cap(ld[0]), cap(ld[1]), cap(ld[2]));
    sun.intensity = Math.PI;               // three's Lambert divides by pi: a colour of 1 = the texture as it is
  }

  // The weapon (WeaponType: <type>_lods.rsc on <type>.skel, one bone -- the rifles a second, the trigger, left still)
  // with its own load screen animation (WeaponAnimLoopRH / LH): the clip moves the whole weapon in the character's
  // model space, key for key with the body's loop. The viewer's skeleton sits its root offset higher than that space.
  let weapons = [], rootOff = [0, 0, 0], skelLast = '';
  const NONE = (c) => !c || c === '""' || c === '<none>';
  function clearWeapons() {
    for (const w of weapons) {
      if (w.mesh.parent) w.mesh.parent.remove(w.mesh);
      w.mesh.geometry.dispose();
      for (const m of [].concat(w.mesh.material)) { if (m.map) m.map.dispose(); m.dispose(); }
    }
    weapons = [];
  }
  async function loadWeapons(skelText) {
    clearWeapons();
    const m = /offset\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)/.exec(skelText || '');
    rootOff = m ? [num(m[1]), num(m[2]), num(m[3])] : [0, 0, 0];
    const { v, lv } = vals();
    const type = ((v.WeaponType || [])[0] || '').replace(/"/g, '');
    if (NONE(type) || !player) return;
    const enc = encodeURIComponent, model = type + '_lods.rsc';
    let rig;
    try {
      rig = await (await fetch(`/api/character_rig?archive=SWAT.DAT&name=${enc(model)}&lod=0`
        + `&skel=${enc(type + '.skel')}&skel_archive=SWAT.DAT`)).json();
      if (rig.error) throw new Error(rig.error);
    } catch (e) { note(`The weapon ${model}: ${e.message}`); return; }
    const end = opts.anim === 'end';
    for (const [hand, key] of (end ? [['RH', 'WeaponAnimLoopEndRH'], ['LH', 'WeaponAnimLoopEndLH']]
                                   : [['RH', 'WeaponAnimLoopRH'], ['LH', 'WeaponAnimLoopLH']])) {
      const pick = lv[end ? 'wclipsEnd' : 'wclips'];
      const clip = ((pick && pick[hand]) || (v[key] || [])[0] || '').replace(/"/g, '');
      if (NONE(clip)) continue;
      let anim;
      try {
        const r = await fetch(`/api/load_show_file.bin?archive=${enc(archive)}&name=${enc(clip + '.anim')}`);
        if (!r.ok) throw new Error('not found');
        anim = decodeAnim(await r.arrayBuffer());
      } catch (e) { note(`The weapon animation ${clip}: ${e.message}`); continue; }
      if (disposed || !player) return;
      const geo = new THREE.BufferGeometry();
      geo.setAttribute('position', new THREE.Float32BufferAttribute(rig.positions, 3));
      if (rig.uvs && rig.uvs.length * 3 === rig.positions.length * 2) geo.setAttribute('uv', new THREE.Float32BufferAttribute(rig.uvs, 2));
      geo.setIndex(rig.indices);
      geo.computeVertexNormals();
      const slots = [];
      for (const g of rig.groups || []) if (!slots.includes(g.texture)) slots.push(g.texture);
      if (!slots.length) slots.push(null);
      for (const g of rig.groups || []) geo.addGroup(g.start, g.count, Math.max(0, slots.indexOf(g.texture)));
      if (!(rig.groups || []).length) geo.addGroup(0, rig.indices.length, 0);
      const mats = slots.map((slot) => {
        if (slot === null || slot === undefined || !geo.getAttribute('uv'))
          return new THREE.MeshLambertMaterial({ color: 0x777777, side: THREE.DoubleSide });
        const tex = new THREE.TextureLoader().load(`/api/character.png?archive=SWAT.DAT&name=${enc(model)}&i=${slot}`);
        tex.colorSpace = THREE.SRGBColorSpace; tex.flipY = false; tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
        return new THREE.MeshLambertMaterial({ map: tex, side: THREE.DoubleSide, transparent: true, alphaTest: 0.35 });
      });
      const mesh = new THREE.Mesh(geo, mats);
      mesh.matrixAutoUpdate = false;
      player.stage.scene.add(mesh);
      const keys = [];
      for (let k = 0; k < anim.keys; k++) keys.push(anim.atKey(k));
      weapons.push({ hand, clip, mesh, keys, rate: anim.halfRate ? 15 : 30 });
    }
  }
  const _e = new THREE.Euler(), _q = new THREE.Quaternion(), _p = new THREE.Vector3(), _s = new THREE.Vector3(1, 1, 1);
  function placeWeapons(M) {
    if (!weapons.length || !player) return;
    // by the clock: a weapon clip is often half rate (15 keys a second) where the body's is full rate, so the body's
    // key number played it at the wrong speed and out of step with the hand (2026-12-10: "the weapons don't animate")
    const secs = player.frame / ((player.info && player.info.keyRate) || 30), order = player.order || 'YZX';
    const base = M.clone().multiply(new THREE.Matrix4().makeTranslation(rootOff[0], rootOff[1], rootOff[2]));
    for (const w of weapons) {
      const ch = w.keys[w.keys.length ? Math.floor(secs * w.rate) % w.keys.length : 0];
      if (!ch) continue;
      _p.set(ch[0], ch[1], ch[2]);
      _e.set(ch[3] || 0, ch[4] || 0, ch[5] || 0, order);
      _q.setFromEuler(_e);
      w.mesh.matrix.copy(base).multiply(new THREE.Matrix4().compose(_p, _q, _s));
      w.mesh.matrixWorldNeedsUpdate = true;
    }
  }

  // ------------------------------------------------ more characters and props (2026-12-18)
  // The PS2's load screen extras (03_Tools/ps2code/loadextras): each in the main character's own space C, placed by
  // L (characters: turn about y, scale, then the place; props: roll z, pitch x, turn y, scale, then the place) -- the
  // game draws a character at bones . L . C and a prop at L . C (or L . its owner's bone in the world). C in the
  // viewer is M . T(main root offset) (the weapons' base: the viewer's skeleton sits its root offset above the game's
  // model space), and a character's own skeleton is drawn here root offset high too, so its root takes
  // M . T(r main) . L . T(-r its own).
  let actors = [], propObjs = [], extrasSig = '', extrasBusy = false;
  let picked = null, gizmo = null, gizmoProxy = null, gizmoDrag = false;
  const DEG = Math.PI / 180;
  const enc2 = encodeURIComponent;
  function disposeObj(o) {
    if (!o) return;
    if (o.parent) o.parent.remove(o);
    o.traverse((x) => {
      if (x.geometry) x.geometry.dispose();
      for (const m of [].concat(x.material || [])) { if (m.map) m.map.dispose(); m.dispose(); }
    });
  }
  function clearExtras() {
    for (const a of actors) { disposeObj(a.root); disposeObj(a.mesh); }
    for (const p of propObjs) disposeObj(p.mesh);
    actors = []; propObjs = [];
  }
  function rigMesh(rig, file, skinned) {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(rig.positions, 3));
    if (rig.uvs && rig.uvs.length * 3 === rig.positions.length * 2) geo.setAttribute('uv', new THREE.Float32BufferAttribute(rig.uvs, 2));
    if (skinned) {
      geo.setAttribute('skinIndex', new THREE.Uint16BufferAttribute(rig.skin_index, 4));
      geo.setAttribute('skinWeight', new THREE.Float32BufferAttribute(rig.skin_weight, 4));
    }
    geo.setIndex(rig.indices);
    geo.computeVertexNormals();
    const slots = [];
    for (const g of rig.groups || []) if (!slots.includes(g.texture)) slots.push(g.texture);
    if (!slots.length) slots.push(null);
    for (const g of rig.groups || []) geo.addGroup(g.start, g.count, Math.max(0, slots.indexOf(g.texture)));
    if (!(rig.groups || []).length) geo.addGroup(0, rig.indices.length, 0);
    const mats = slots.map((slot) => {
      if (slot === null || slot === undefined || !geo.getAttribute('uv'))
        return new THREE.MeshLambertMaterial({ color: 0x777777, side: THREE.DoubleSide });
      const tex = new THREE.TextureLoader().load(`/api/character.png?archive=SWAT.DAT&name=${enc2(file)}&i=${slot}`);
      tex.colorSpace = THREE.SRGBColorSpace; tex.flipY = false; tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      return new THREE.MeshLambertMaterial({ map: tex, side: THREE.DoubleSide, transparent: true, alphaTest: 0.35 });
    });
    const mesh = skinned ? new THREE.SkinnedMesh(geo, mats) : new THREE.Mesh(geo, mats);
    mesh.frustumCulled = false;
    return mesh;
  }
  async function makeActor(cfg) {
    const f = await (await fetch(`/api/load_show_actor?code=${enc2(cfg.code)}&clip=${enc2(cfg.anim)}`)).json();
    if (f.error) throw new Error(f.error);
    if (!f.skel || !f.clip) throw new Error(`${cfg.code} / ${cfg.anim}: no skeleton or animation found`);
    const [animBuf, clipSkel, rig] = await Promise.all([
      fetch(`/api/load_show_file.bin?archive=${enc2(archive)}&name=${enc2(f.clip)}`).then((r) => {
        if (!r.ok) throw new Error(f.clip + ' not found'); return r.arrayBuffer(); }),
      fetch(`/api/load_show_file.bin?archive=${enc2(archive)}&name=${enc2(f.clip_skel || f.skel)}`).then((r) => {
        if (!r.ok) throw new Error((f.clip_skel || f.skel) + ' not found'); return r.text(); }),
      fetch(`/api/character_rig?archive=SWAT.DAT&name=${enc2(f.model)}&lod=0&skel=${enc2(f.skel)}&skel_archive=SWAT.DAT`)
        .then((r) => r.json()),
    ]);
    if (rig.error) throw new Error(rig.error);
    const anim = decodeAnim(animBuf), cb = parseSkeleton(clipSkel), rb = rig.bones;
    const chans = [];
    for (let k = 0; k < anim.keys; k++) chans.push(anim.atKey(k));
    const objs = rb.map(() => new THREE.Bone()), root = new THREE.Group();
    rb.forEach((b, j) => { if (b.parent >= 0 && b.parent < rb.length) objs[b.parent].add(objs[j]); else root.add(objs[j]); });
    const local = rb.map((b) => (b.parent >= 0 && b.parent < rb.length
      ? [b.pos[0] - rb[b.parent].pos[0], b.pos[1] - rb[b.parent].pos[1], b.pos[2] - rb[b.parent].pos[2]] : b.pos.slice()));
    const norm = (x) => String(x).toLowerCase().replace(/[^a-z0-9]/g, '');
    const exact = new Map(cb.map((b, i) => [String(b.name).toLowerCase(), i]));
    const loose = new Map(cb.map((b, i) => [norm(b.name), i]));
    const map = rb.map((b) => { const k = String(b.name).toLowerCase();
      return exact.has(k) ? exact.get(k) : (loose.has(norm(b.name)) ? loose.get(norm(b.name)) : -1); });
    const skel = new THREE.Skeleton(objs, rb.map((b) => new THREE.Matrix4().makeTranslation(-b.pos[0], -b.pos[1], -b.pos[2])));
    const mesh = rigMesh(rig, f.model, true);
    root.matrixAutoUpdate = false;
    mesh.bind(skel, new THREE.Matrix4());
    const r0 = rb.findIndex((b) => !(b.parent >= 0 && b.parent < rb.length));
    const byName = new Map(rb.map((b, j) => [String(b.name).toLowerCase(), objs[j]]));
    return { cfg, root, mesh, objs, local, map, rb, chans, driven: Math.min(cb.length, anim.bones || cb.length),
             keys: anim.keys, rate: anim.halfRate ? 15 : 30, rOff: r0 >= 0 ? rb[r0].pos.slice() : [0, 0, 0], byName,
             sig: cfg.code + '|' + cfg.anim };
  }
  async function makeProp(cfg) {
    const stem = String(cfg.model || '').replace(/_lod_\d\d$/i, '');
    const list = (await (await fetch('/api/load_show_props')).json()).props || [];
    const it = list.find((x) => x.model.toLowerCase() === String(cfg.model).toLowerCase());
    const file = it ? it.file : stem + '_lods.rsc', skel = it ? it.skel : '';
    const rig = await (await fetch(`/api/character_rig?archive=SWAT.DAT&name=${enc2(file)}&lod=0`
      + (skel ? `&skel=${enc2(skel)}&skel_archive=SWAT.DAT` : ''))).json();
    if (rig.error) throw new Error(rig.error);
    const mesh = rigMesh(rig, file, false);
    mesh.matrixAutoUpdate = false;
    return { cfg, mesh, sig: String(cfg.model) };
  }
  // the page's list -> the scene: characters / props whose model or animation changed are built again
  async function syncExtras() {
    const st = player && player.stage;
    if (!st || extrasBusy) return;
    const ex = (live().extras) || { chars: [], props: [] };
    const sig = JSON.stringify([(ex.chars || []).map((c) => c.code + '|' + c.anim), (ex.props || []).map((p) => p.model)]);
    if (sig === extrasSig) return;
    extrasBusy = true;
    try {
      const want = ex.chars || [], wantP = ex.props || [];
      const keep = actors, keepP = propObjs;
      const outA = [], outP = [];
      for (let i = 0; i < want.length; i++) {
        const c = want[i];
        let a = keep.find((x) => x && x.sig === c.code + '|' + c.anim);
        if (a) keep[keep.indexOf(a)] = null;
        else {
          try { a = await makeActor(c); } catch (e) { note(`Character ${i + 1}: ${e.message}`); a = null; }
        }
        if (a) { st.scene.add(a.root, a.mesh); }
        outA.push(a);
      }
      for (let i = 0; i < wantP.length; i++) {
        const c = wantP[i];
        let p = keepP.find((x) => x && x.sig === String(c.model));
        if (p) keepP[keepP.indexOf(p)] = null;
        else {
          try { p = await makeProp(c); } catch (e) { note(`Prop ${i + 1}: ${e.message}`); p = null; }
        }
        if (p) st.scene.add(p.mesh);
        outP.push(p);
      }
      for (const a of keep) if (a) { disposeObj(a.root); disposeObj(a.mesh); }
      for (const p of keepP) if (p) disposeObj(p.mesh);
      actors = outA; propObjs = outP;
      extrasSig = sig;
      lightUp();
    } finally { extrasBusy = false; }
  }
  const _q2 = new THREE.Quaternion(), _e2 = new THREE.Euler();
  function charL(c) {
    const s_ = +c.scale > 0 ? +c.scale : 1;
    return new THREE.Matrix4().makeTranslation(num(c.pos && c.pos[0]), num(c.pos && c.pos[1]), num(c.pos && c.pos[2]))
      .multiply(new THREE.Matrix4().makeRotationY(num(c.turn) * DEG)).multiply(new THREE.Matrix4().makeScale(s_, s_, s_));
  }
  function propL(c) {
    const s_ = +c.scale > 0 ? +c.scale : 1, r = c.rot || [0, 0, 0];
    // roll (z) first, then pitch (x), then turn (y): three's 'YXZ' order (the game's matrices match three's)
    return new THREE.Matrix4().makeTranslation(num(c.pos && c.pos[0]), num(c.pos && c.pos[1]), num(c.pos && c.pos[2]))
      .multiply(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(num(r[0]) * DEG, num(r[1]) * DEG, num(r[2]) * DEG, 'YXZ')))
      .multiply(new THREE.Matrix4().makeScale(s_, s_, s_));
  }
  function mainBone(name) {
    const st = player && player.stage;
    if (!st || !st.bones) return null;
    const i = st.bones.findIndex((b) => String(b.name).toLowerCase() === String(name).toLowerCase());
    return i >= 0 ? st.boneObjs[i] : null;
  }
  // where a character's L and a prop's L are measured from (the world), for the gizmo too
  function charBase(M) { return M.clone().multiply(new THREE.Matrix4().makeTranslation(rootOff[0], rootOff[1], rootOff[2])); }
  function propBase(M, c) {
    if (c.bone) {
      const owner = +c.owner || 0;
      const b = owner > 0 ? (actors[owner - 1] && actors[owner - 1].byName.get(String(c.bone).toLowerCase())) : mainBone(c.bone);
      if (b) { b.updateMatrixWorld(true); return b.matrixWorld.clone(); }
      return null;
    }
    const owner = +c.owner || 0;
    if (owner > 0) {
      const a = actors[owner - 1];
      if (!a) return null;
      return charBase(M).multiply(charL(a.cfg));
    }
    return charBase(M);
  }
  function placeExtras(M) {
    const ex = (live().extras) || { chars: [], props: [] };
    const secs = player ? player.frame / ((player.info && player.info.keyRate) || 30) : t;
    const order = (player && player.order) || 'YZX';
    actors.forEach((a, i) => {
      if (!a) return;
      const c = (ex.chars || [])[i] || a.cfg;
      a.cfg = c;
      const k = a.keys ? Math.floor(secs * a.rate + num(c.phase) * a.keys) % a.keys : 0;
      const ch = a.chans[k] || a.chans[0];
      for (let j = 0; j < a.objs.length; j++) {
        const ci = a.map[j], o = a.objs[j], L = a.local[j];
        if (ci >= 0 && ci < a.driven) { _e2.set(ch[3 + 3 * ci], ch[4 + 3 * ci], ch[5 + 3 * ci], order); o.quaternion.setFromEuler(_e2); }
        else o.quaternion.identity();
        const isRoot = !(a.rb[j].parent >= 0 && a.rb[j].parent < a.rb.length);
        if (isRoot) o.position.set(L[0] + ch[0], L[1] + ch[1], L[2] + ch[2]); else o.position.set(L[0], L[1], L[2]);
      }
      a.root.matrix.copy(charBase(M)).multiply(charL(c)).multiply(new THREE.Matrix4().makeTranslation(-a.rOff[0], -a.rOff[1], -a.rOff[2]));
      a.root.matrixWorldNeedsUpdate = true;
      a.root.updateMatrixWorld(true);
    });
    propObjs.forEach((p, i) => {
      if (!p) return;
      const c = (ex.props || [])[i] || p.cfg;
      p.cfg = c;
      const B = propBase(M, c);
      p.mesh.visible = !!B;
      if (!B) return;
      p.mesh.matrix.copy(B).multiply(propL(c));
      p.mesh.matrixWorldNeedsUpdate = true;
    });
    placeGizmo(M);
  }
  // ---- picking and the gizmo (the free camera only): a click on a character or prop picks it; the gizmo moves it
  // (W) or turns it (R: a character only about y); the page's numbers take the change (onExtraMove)
  function extraAt(x, y) {
    if (!freeCamera) return null;
    let best = null, bd = 40 * 40;
    const test = (kind, i, v) => {
      const p = v.clone().project(freeCamera);
      if (p.z >= 1) return;
      const sx = (p.x + 1) / 2 * canvas.width, sy = (1 - p.y) / 2 * canvas.height;
      const dd = (sx - x) ** 2 + (sy - y) ** 2;
      if (dd < bd) { bd = dd; best = { kind, i }; }
    };
    actors.forEach((a, i) => {
      if (!a) return;
      const v = new THREE.Vector3().setFromMatrixPosition(a.root.matrixWorld);
      test('char', i, v);
      test('char', i, v.clone().add(new THREE.Vector3(0, 1, 0)));
    });
    propObjs.forEach((p, i) => { if (p && p.mesh.visible) test('prop', i, new THREE.Vector3().setFromMatrixPosition(p.mesh.matrix)); });
    return best;
  }
  function ensureGizmo() {
    const st = player && player.stage;
    if (!st || !freeCamera) return null;
    if (!gizmo) {
      gizmo = new TransformControls(freeCamera, canvas);
      gizmo.setSize(1.1);
      gizmoProxy = new THREE.Object3D();
      gizmo.addEventListener('dragging-changed', (e) => { gizmoDrag = e.value; });
      gizmo.addEventListener('objectChange', onGizmoMove);
    }
    if (gizmo.parent !== st.scene) st.scene.add(gizmo);
    if (gizmoProxy.parent !== st.scene) st.scene.add(gizmoProxy);
    return gizmo;
  }
  let lastM = new THREE.Matrix4();
  function baseOf(sel, M) {
    const ex = (live().extras) || { chars: [], props: [] };
    if (sel.kind === 'char') return charBase(M);
    const c = (ex.props || [])[sel.i];
    return c ? propBase(M, c) : null;
  }
  function placeGizmo(M) {
    lastM = M.clone();
    if (!gizmo) return;
    const on = opts.freeCam && picked && ((picked.kind === 'char' && actors[picked.i]) || (picked.kind === 'prop' && propObjs[picked.i]));
    gizmo.visible = !!on;
    gizmo.enabled = !!on;
    if (!on) { if (gizmo.object) gizmo.detach(); return; }
    if (gizmoDrag) return;                          // while dragging, the proxy leads
    const ex = (live().extras) || { chars: [], props: [] };
    const B = baseOf(picked, M);
    if (!B) return;
    const c = picked.kind === 'char' ? ex.chars[picked.i] : ex.props[picked.i];
    if (!c) return;
    const W = B.clone().multiply(picked.kind === 'char' ? charL(c) : propL(c));
    W.decompose(gizmoProxy.position, gizmoProxy.quaternion, gizmoProxy.scale);
    gizmoProxy.updateMatrixWorld(true);
    if (gizmo.object !== gizmoProxy) gizmo.attach(gizmoProxy);
    gizmo.camera = freeCamera;
  }
  function onGizmoMove() {
    if (!picked || !onExtraMove) return;
    const B = baseOf(picked, lastM);
    if (!B) return;
    gizmoProxy.updateMatrixWorld(true);
    const L = B.clone().invert().multiply(gizmoProxy.matrixWorld);
    const p = new THREE.Vector3(), q = new THREE.Quaternion(), sc = new THREE.Vector3();
    L.decompose(p, q, sc);
    const e = new THREE.Euler().setFromQuaternion(q, 'YXZ');
    const r3 = (x) => Math.round(x * 1000) / 1000, r1 = (x) => Math.round(x * 10) / 10;
    if (picked.kind === 'char') onExtraMove('char', picked.i, { pos: [r3(p.x), r3(p.y), r3(p.z)], turn: r1(e.y / DEG) });
    else onExtraMove('prop', picked.i, { pos: [r3(p.x), r3(p.y), r3(p.z)], rot: [r1(e.x / DEG), r1(e.y / DEG), r1(e.z / DEG)] });
  }
  function pick(sel) {
    picked = sel;
    if (sel) {
      const g = ensureGizmo();
      if (g) {
        g.setMode(g.mode === 'rotate' ? 'rotate' : 'translate');
        g.showX = g.showZ = !(sel.kind === 'char' && g.mode === 'rotate');
      }
    }
    if (onExtraPick) onExtraPick(sel);
  }

  // ------------------------------------------------------------- the values
  function vals() {
    const v = {};
    for (const [k, a] of Object.entries((data && data.values) || {})) v[k] = a;
    const lv = live();
    for (const [k, a] of Object.entries(lv.values || {})) v[k] = a;
    return { v, lv };
  }
  const f1 = (v, k, d = 0) => num((v[k] || [])[0], d);
  const fn = (v, k, n, d = 0) => { const a = v[k] || []; const o = []; for (let i = 0; i < n; i++) o.push(num(a[i], d)); return o; };

  // -------------------------------------------------------------- the 3D
  // shot n: where the character's space sits in front of the game's camera (the camera at the origin, looking down -z)
  function shotMatrix(v, n) {
    const dist = f1(v, `Distance[${n}]`, -3.6);
    const az = f1(v, `Azimuth[${n}]`), inc = f1(v, `Incline[${n}]`);
    const rot = f1(v, `RotateY[${n}]`), offY = f1(v, `OffsetY[${n}]`);
    // world = translate(D x R.z + OffsetY up) . R(euler(-incline, azimuth, 0)) . rotY(RotateY)
    const R = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(-inc, az, 0, 'YXZ'));
    const z = new THREE.Vector3(0, 0, 1).applyMatrix4(R).multiplyScalar(dist);
    return new THREE.Matrix4().makeTranslation(z.x, z.y + offY, z.z).multiply(R)
      .multiply(new THREE.Matrix4().makeRotationY(rot));
  }
  function liftMatrix() {
    // the skeleton's feet stand LIFT above the shot's origin, as the game's own screen shows them (Bear Mountain:
    // Shadow Wolf's boots just above OffsetY); the viewer's skeleton has them at floorY
    if (!player) return new THREE.Matrix4();
    if (opts.anim !== 'end') loopFloor = player.floorY;
    const floor = opts.anim === 'end' && loopFloor != null ? loopFloor : player.floorY;
    return new THREE.Matrix4().makeTranslation(0, LIFT - floor, 0);
  }
  function placeCamera(camera, rigRoot) {
    const { v } = vals();
    const n = shotIdx;
    const fov = f1(v, `FieldOfView[${n}]`, 30);
    const W = canvas.width;
    placeLight(v);
    let M;
    if (opts.freeCam) {
      // the character's space as the world; the camera flown round it
      M = liftMatrix();
      flyStep();
      const cp = Math.cos(free.pitch), sp = Math.sin(free.pitch);
      camera.fov = free.fov; camera.aspect = W / H; camera.near = 0.05; camera.far = 200;
      freeCamera = camera;
      camera.position.set(free.target.x + free.dist * cp * Math.sin(free.yaw), free.target.y + free.dist * sp,
                          free.target.z + free.dist * cp * Math.cos(free.yaw));
      camera.up.set(0, 1, 0);
      camera.lookAt(free.target);
      camera.updateProjectionMatrix();
      drawShotHelpers(v, M, W);
    } else {
      camera.fov = fov; camera.aspect = W / H; camera.near = 0.01; camera.far = 50;
      camera.position.set(0, 0, 0); camera.rotation.set(0, 0, 0); camera.updateProjectionMatrix();
      M = shotMatrix(v, n).multiply(liftMatrix());
      if (shotHelpers) shotHelpers.visible = false;
      if (freeGrid) freeGrid.visible = false;
    }
    placeWeapons(M);
    placeExtras(M);
    rigRoot.matrixAutoUpdate = false;
    rigRoot.matrix.copy(M);
    rigRoot.matrixWorldNeedsUpdate = true;
    rigRoot.updateMatrixWorld(true);
  }

  // the five shots as camera outlines in the free view: shot n's camera sits at (lift) . inverse(its matrix . lift)
  function drawShotHelpers(v, Mchar, W) {
    const st = player && player.stage;
    if (!st) return;
    if (!shotHelpers) {
      shotHelpers = new THREE.Group();
      for (let i = 0; i < 5; i++) {
        const cam = new THREE.PerspectiveCamera(30, W / H, 0.2, 1.2);
        cam.matrixAutoUpdate = false;
        const h = new THREE.CameraHelper(cam);
        h.userData.cam = cam;
        shotHelpers.add(cam, h);
      }
      freeGrid = new THREE.GridHelper(20, 20, 0x8a6a3a, 0x3a3020);
    }
    if (shotHelpers.parent !== st.scene) st.scene.add(shotHelpers);
    if (freeGrid.parent !== st.scene) st.scene.add(freeGrid);
    shotHelpers.visible = true; freeGrid.visible = true;
    freeGrid.position.y = LIFT;                       // the ground the feet stand on
    const L = liftMatrix();
    let i = 0;
    for (const h of shotHelpers.children) {
      if (!h.isCameraHelper) continue;
      const cam = h.userData.cam;
      cam.fov = f1(v, `FieldOfView[${i}]`, 30); cam.aspect = W / H; cam.updateProjectionMatrix();
      cam.matrix.copy(Mchar).multiply(shotMatrix(v, i).multiply(L).invert());
      cam.matrixWorld.copy(cam.matrix);
      h.update();
      const on = i === shotIdx;
      h.setColors(new THREE.Color(on ? 0xf0b040 : 0x7a8a9a), new THREE.Color(on ? 0xf0b040 : 0x7a8a9a),
                  new THREE.Color(on ? 0xffffff : 0x55606a), new THREE.Color(on ? 0xf0b040 : 0x7a8a9a),
                  new THREE.Color(0x3a4048));
      i++;
    }
  }
  // the free camera's controls, the 3D editor's (2026-12-18, the user: "Free cam on Load Screen should behave more like
  // the 3D editor"): left-drag turns round the point looked at, right-drag looks round from where the camera is,
  // middle-drag (or Shift+left) slides, the wheel goes nearer; W A S D fly the way the camera looks, Q / E down and up,
  // Shift 4x, while the pointer is over the preview. A click on a shot's camera outline picks that shot.
  let freeDrag = null, hover = false;
  function camPos() {
    const cp = Math.cos(free.pitch), sp = Math.sin(free.pitch);
    return new THREE.Vector3(free.target.x + free.dist * cp * Math.sin(free.yaw), free.target.y + free.dist * sp,
                             free.target.z + free.dist * cp * Math.cos(free.yaw));
  }
  function flyStep() {
    const now = performance.now();
    const dt = Math.min(0.1, (now - (free.last || now)) / 1000);
    free.last = now;
    if (!free.keys.size) return;
    const sp = 2.5 * Math.max(0.4, Math.min(6, free.dist / 4)) * (free.keys.has('shift') ? 4 : 1) * dt;
    const cp = Math.cos(free.pitch);
    const fwd = new THREE.Vector3(-Math.sin(free.yaw) * cp, -Math.sin(free.pitch), -Math.cos(free.yaw) * cp);
    const right = new THREE.Vector3(Math.cos(free.yaw), 0, -Math.sin(free.yaw));
    const k = free.keys, mv = new THREE.Vector3();
    if (k.has('w')) mv.add(fwd);
    if (k.has('s')) mv.sub(fwd);
    if (k.has('d')) mv.add(right);
    if (k.has('a')) mv.sub(right);
    if (k.has('e')) mv.y += 1;
    if (k.has('q')) mv.y -= 1;
    if (mv.lengthSq()) free.target.addScaledVector(mv.normalize(), sp);
  }
  // shot n from the free camera as it is now (Set shot): the game puts the character's space at
  // T(R . (0, 0, Distance) + OffsetY up) . R . rotY(RotateY), R = euler(-Incline, Azimuth, 0), in front of a camera at
  // the origin looking down -z. The shot keeps its own Azimuth (how far off centre left-right the character sits);
  // Incline is the free camera's up-down look, and RotateY / Distance / OffsetY put the camera where the free one is.
  function shotFromView(az = 0) {
    if (!freeCamera) return null;
    freeCamera.updateMatrixWorld(true);
    const c = new THREE.Vector3().setFromMatrixPosition(freeCamera.matrixWorld);
    const e = new THREE.Euler().setFromQuaternion(new THREE.Quaternion().setFromRotationMatrix(freeCamera.matrixWorld), 'YXZ');
    const inc = e.x;
    const cosI = Math.cos(inc);
    if (Math.abs(cosI) < 0.05) return null;                  // straight up or down: no shot
    // RotateY turns the character so the camera's spot is straight behind the shot's axis: Ry(rot) . (-c) has no x
    let rot = Math.atan2(-c.x, c.z);
    let u = new THREE.Vector3().copy(c).negate().applyAxisAngle(new THREE.Vector3(0, 1, 0), rot);
    if (u.z > 0) { rot += Math.PI; u = new THREE.Vector3().copy(c).negate().applyAxisAngle(new THREE.Vector3(0, 1, 0), rot); }
    const w = u.applyAxisAngle(new THREE.Vector3(1, 0, 0), -inc);
    const d = w.z / cosI;
    rot = Math.atan2(Math.sin(rot), Math.cos(rot));
    return { FieldOfView: free.fov, Distance: d, Azimuth: az, Incline: inc, RotateY: rot, OffsetY: w.y - d * Math.sin(inc) };
  }
  // which shot outline is under the canvas point (x, y), within 24 px, else -1
  function shotAt(x, y) {
    if (!shotHelpers || !shotHelpers.visible || !freeCamera) return -1;
    let best = -1, bd = 24 * 24, i = 0;
    for (const h of shotHelpers.children) {
      if (!h.isCameraHelper) continue;
      const p = new THREE.Vector3().setFromMatrixPosition(h.userData.cam.matrixWorld).project(freeCamera);
      if (p.z < 1) {
        const sx = (p.x + 1) / 2 * canvas.width, sy = (1 - p.y) / 2 * canvas.height;
        const dd = (sx - x) ** 2 + (sy - y) ** 2;
        if (dd < bd) { bd = dd; best = i; }
      }
      i++;
    }
    return best;
  }
  function onKey(e) {
    if (!opts.freeCam || !hover || /INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName || '')) return;
    const k = e.key.toLowerCase();
    if (e.type === 'keydown' && gizmo && picked && (k === 'g' || k === 'r')) {     // move / turn, as the 3D editor's G / R
      gizmo.setMode(k === 'g' ? 'translate' : 'rotate');
      gizmo.showX = gizmo.showZ = !(picked.kind === 'char' && k === 'r');
      e.preventDefault();
      return;
    }
    if (e.type === 'keydown' && k === 'escape' && picked) { pick(null); return; }
    if (!['w', 'a', 's', 'd', 'q', 'e', 'shift'].includes(k)) return;
    if (e.type === 'keydown') free.keys.add(k); else free.keys.delete(k);
    e.preventDefault();
  }
  function onWheel(e) {
    if (!opts.freeCam) return;
    free.dist = Math.min(60, Math.max(0.4, free.dist * (e.deltaY > 0 ? 1.12 : 1 / 1.12)));
    e.preventDefault();
  }
  addEventListener('keydown', onKey);
  addEventListener('keyup', onKey);
  canvas.addEventListener('wheel', onWheel, { passive: false });
  canvas.addEventListener('pointerenter', () => { hover = true; });
  canvas.addEventListener('pointerleave', () => { hover = false; free.keys.clear(); });
  canvas.addEventListener('contextmenu', (e) => { if (opts.freeCam) e.preventDefault(); });

  // ------------------------------------------------------------ the 2D sky
  function drawSky(v, W) {
    const sx = W / 640;
    let bg = fn(v, 'BackgroundColor', 3);
    const pre = (opts.film && look() === 'xbox' && data.film && data.film.colorizer && data.film.colorizer.PreBrightness) || 0;
    if (pre) bg = bg.map((c) => c * (1 - pre) + 0.5 * pre);        // the Xbox: PreBrightness, towards mid grey
    ctx.fillStyle = rgb(bg);
    ctx.fillRect(0, 0, W, H);
    // the sun, coloured by height, SunStartLocation.y -> SunEndY as the level loads
    const start = fn(v, 'SunStartLocation', 2), endY = f1(v, 'SunEndY', start[1]);
    const cx = 640 * start[0] * sx, cy = H * (start[1] + (endY - start[1]) * sunP);
    const r = f1(v, 'Radius', 50), seg = Math.max(3, Math.min(200, Math.round(f1(v, 'Complexity', 40))));
    const c0 = fn(v, 'SunColor', 3), c1 = fn(v, 'SunColorEnd', 3);
    const rx = r * (opts.wide ? 0.75 : 1) * sx;
    const g = ctx.createLinearGradient(0, 0, 0, H);
    g.addColorStop(0, rgb(c0)); g.addColorStop(1, rgb(c1));
    ctx.fillStyle = g;
    ctx.beginPath();
    for (let i = 0; i < seg; i++) {
      const a = (i / seg) * Math.PI * 2;
      const x = cx + Math.cos(a) * rx, y = cy + Math.sin(a) * r;
      if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
    }
    ctx.closePath(); ctx.fill();
    const horizon = () => {
      const hh = f1(v, 'HorizonHeight', 1);
      ctx.fillStyle = rgb(fn(v, 'HorizonColor', 3));
      ctx.fillRect(0, H * hh, W, H - H * hh);
    };
    const onTop = f1(v, 'HorizonOnTop') !== 0;
    if (!onTop) horizon();
    ctx.fillStyle = rgb(fn(v, 'CloudColor', 3));
    const baseY = H * f1(v, 'CloudY');
    CLOUDS.forEach((cl, i) => {
      const sc = f1(v, `CloudScale[${i}]`), sv = fn(v, `CloudScaleVector[${i}]`, 2), loc = fn(v, `CloudLocation[${i}]`, 2);
      const ox = 640 * start[0] + 640 * drift[i];
      const P = cl.pts.map(([x, y]) => [(ox + x * sc * sv[0] + loc[0]) * sx, baseY + y * sc * sv[1] + loc[1]]);
      ctx.beginPath();
      for (const [a, b, c] of cl.tris) { ctx.moveTo(...P[a]); ctx.lineTo(...P[b]); ctx.lineTo(...P[c]); ctx.closePath(); }
      ctx.fill();
    });
    if (onTop) horizon();
  }

  // -------------------------------------------------------- the film colours
  function filmPass(W) {
    const cz = (data && data.film && data.film.colorizer) || {};
    if (!opts.film || !Object.keys(cz).length) return;
    if (opts.freeCam && picked) return;          // one picked to move: its gizmo in its own colours, not the film's
    // The game's passes (0x3281E0), fitted 2026-12-19 to real frames of both games (Railroaded in PCSX2 and the Xbox
    // recomp: every sky pixel against the tint map, the sun's gradient, the ground): a brightness adds a grey of 64 x b
    // (of 255); a contrast blends the screen away from a grey of 64 x (1 - Brightness) by k; T then blends towards
    // Color x the GREEN channel (the pass's "grey" is green, not a luminance), and the tint map multiplies at 128 = x 1
    // (its centre, 183, lifts): on the PS2 the tinted part only, on the Xbox all of it. SoloBrightness lifts the blacks.
    // The Xbox's PreBrightness lifts the background alone (drawSky): its sun, ground and character fit without it.
    const Q = 64 / 255, xbox = look() === 'xbox';
    const lut = new Float32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i / 255;
      if (cz.PreBrightness && !xbox) c = clamp01(c + cz.PreBrightness * Q);
      if (cz.Contrast2) c = clamp01(c + (c - 68 / 255) * cz.Contrast2);      // (68, not 64: as measured)
      if (cz.Contrast) { const P = (1 - (cz.Brightness || 0)) * Q; c = clamp01(c + (c - P) * cz.Contrast); }
      lut[i] = c;
    }
    const T = cz.T || 0, col = cz.Color || [1, 1, 1];
    const own = (1 - T) * (xbox || !T ? 1 : 0.65);
    const floor = (cz.SoloBrightness || 0) * (xbox ? 0.547 : 0.348);
    const tm = tintAt(W);
    const img = ctx.getImageData(0, 0, W, H), d = img.data;
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      const r = lut[d[i]], g = lut[d[i + 1]], b = lut[d[i + 2]], k = tm ? tm[p] : 1, u = own * (xbox ? k : 1), y = T * g * k;
      d[i] = clamp01(r * u + y * col[0] + floor) * 255;
      d[i + 1] = clamp01(g * u + y * col[1] + floor) * 255;
      d[i + 2] = clamp01(b * u + y * col[2] + floor) * 255;
    }
    ctx.putImageData(img, 0, 0);
  }

  // ------------------------------------------------------------ the name
  function pageFor(p, colour) {
    const fp = fontPages[p];
    if (!fp || !fp.img.complete || !fp.img.naturalWidth) return null;
    if (!fp.mask) {                   // white glyphs, their coverage in alpha (grey or alpha font pages alike)
      const c = document.createElement('canvas');
      c.width = fp.img.naturalWidth; c.height = fp.img.naturalHeight;
      const x = c.getContext('2d');
      x.drawImage(fp.img, 0, 0);
      const id = x.getImageData(0, 0, c.width, c.height), d = id.data;
      for (let i = 0; i < d.length; i += 4) {
        const a = (d[i + 3] / 255) * (Math.max(d[i], d[i + 1], d[i + 2]) / 255);
        d[i] = d[i + 1] = d[i + 2] = 255; d[i + 3] = a * 255;
      }
      x.putImageData(id, 0, 0);
      fp.mask = c;
    }
    let tc = fp.tinted.get(colour);
    if (!tc) {
      tc = document.createElement('canvas');
      tc.width = fp.mask.width; tc.height = fp.mask.height;
      const x = tc.getContext('2d');
      x.drawImage(fp.mask, 0, 0);
      x.globalCompositeOperation = 'source-in';
      x.fillStyle = colour; x.fillRect(0, 0, tc.width, tc.height);
      fp.tinted.set(colour, tc);
    }
    return tc;
  }
  // Text, fitted to the game's own screen (Bear Mountain in PCSX2, widescreen, 2026-12-09: the name at
  // CharacterDisplayNamePos 52, 54, size 1.5; Tomb's 354, 93 at size 2 checked it is not scaled): the position is the
  // top left of the text (640 x 448 units), the baseline the font's baseline x the size lower, the letters are drawn
  // GLYPH x the size (their own width; in widescreen only the spacing stretches, a space is two of the font's), and one
  // unit of the lines' gap is LINE_UNIT screen units (the default 16 x 1.5 = 24 put them 76.6 apart).
  // The Xbox (its recomp, Railroaded, 2026-12-19): letters x 1, places and gaps in 480 lines.
  const GLYPH_PS2 = 1.535, LINE_PS2 = 3.19, Y_XBOX = H / 480;
  let GLYPH = GLYPH_PS2, LINE_UNIT = LINE_PS2;
  function drawText(text, x, baseY, scale, colour, kx) {
    const F = data && data.font;
    if (!F) return;
    const s = scale * GLYPH;
    let cx = x;
    for (const ch of text) {
      const code = ch.codePointAt(0);
      const g = F.glyphs[code];
      if (!g) { cx += 2 * (F.space || 6) * s * kx; continue; }
      const [p, gx, gy, w, h, yoff, adv] = g;
      const pg = pageFor(p, colour);
      if (pg && w && h) ctx.drawImage(pg, gx, gy, w, h, cx, baseY + yoff * s, w * s, h * s);
      cx += (w + adv + 1) * s * kx;
    }
    return cx;
  }
  function drawName(v, lv, W) {
    const show = f1(v, 'CharacterDisplayNameShowTime', 1e9), fade = f1(v, 'CharacterDisplayNameFadeTime');
    let a = 1;
    if (t >= show && !opts.keepName) a = fade > 0 ? clamp01(1 - (t - show) / fade) : 0;
    nameBox = null;
    if (a <= 0) return;
    const kx = W / 640;
    const pos = fn(v, 'CharacterDisplayNamePos', 2), sc = f1(v, 'CharacterDisplayNameScale', 1);
    const xb = look() === 'xbox';
    GLYPH = xb ? Y_XBOX : GLYPH_PS2; LINE_UNIT = xb ? Y_XBOX : LINE_PS2;
    const colour = rgb(fn(v, 'CharacterDisplayNameColor', 3));       // (its own file's colour on each console)
    ctx.globalAlpha = a;
    const fb = ((data.font && data.font.base) || 25) * GLYPH;
    const x0 = pos[0] * kx, y0 = pos[1] * (xb ? Y_XBOX : 1);
    const x1 = drawText((lv.name || '').replace(/_/g, ' '), x0, y0 + fb * sc, sc, colour, kx);
    nameBox = { x0: x0 - 4, y0: y0 - 4, x1: Math.max(x1, x0 + 20) + 4, y1: y0 + (fb + 6 * GLYPH) * sc + 4, kx, ky: xb ? Y_XBOX : 1, px: pos[0], py: pos[1] };
    const gap = lv.gap > 0 ? lv.gap : 16 * sc, lsc = sc * (lv.scale > 0 ? lv.scale : 1);
    (lv.lines || []).forEach((ln, k) => drawText(ln.replace(/_/g, ' '), x0, y0 + gap * LINE_UNIT * (k + 1) + fb * lsc,
      lsc, colour, kx));
    ctx.globalAlpha = 1;
  }

  // Drag the name: where it is drawn (nameBox, canvas pixels) takes the mouse; the move goes to the page's
  // CharacterDisplayNamePos fields (onNameMove) and the preview follows them as it does any typed number.
  let nameBox = null, drag = null;
  const at = (e) => { const r = canvas.getBoundingClientRect();
    return [(e.clientX - r.left) * canvas.width / r.width, (e.clientY - r.top) * canvas.height / r.height]; };
  const inName = (x, y) => nameBox && x >= nameBox.x0 && x <= nameBox.x1 && y >= nameBox.y0 && y <= nameBox.y1;
  function onDown(e) {
    const [x, y] = at(e);
    if (opts.freeCam && gizmo && gizmo.visible && gizmo.axis) return;      // the gizmo takes this drag
    if (opts.freeCam && !(inName(x, y) && onNameMove)) {
      freeDrag = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, cx: x, cy: y, button: e.button,
                   mode: e.button === 2 ? 'look' : (e.button === 1 || e.shiftKey) ? 'pan' : 'orbit' };
      canvas.setPointerCapture(e.pointerId);
      e.preventDefault();
      return;
    }
    if (!inName(x, y) || !onNameMove) return;
    drag = { x, y, px: nameBox.px, py: nameBox.py, kx: nameBox.kx, ky: nameBox.ky };
    canvas.setPointerCapture(e.pointerId);
    e.preventDefault();
  }
  function onMove(e) {
    if (freeDrag) {
      const dx = e.clientX - freeDrag.x, dy = e.clientY - freeDrag.y;
      freeDrag.x = e.clientX; freeDrag.y = e.clientY;
      if (freeDrag.mode === 'pan') {
        const s_ = free.dist * 0.0022;
        const right = new THREE.Vector3(Math.cos(free.yaw), 0, -Math.sin(free.yaw));
        free.target.addScaledVector(right, -dx * s_);
        free.target.y += dy * s_;
      } else if (freeDrag.mode === 'look') {
        // turn on the spot: the camera stays, the point looked at swings round it
        const pos = camPos();
        free.yaw -= dx * 0.005;
        free.pitch = Math.max(-1.45, Math.min(1.45, free.pitch + dy * 0.004));
        const cp = Math.cos(free.pitch);
        free.target.set(pos.x - free.dist * cp * Math.sin(free.yaw), pos.y - free.dist * Math.sin(free.pitch),
                        pos.z - free.dist * cp * Math.cos(free.yaw));
      } else {
        free.yaw -= dx * 0.008;
        free.pitch = Math.max(-1.45, Math.min(1.45, free.pitch + dy * 0.006));
      }
      return;
    }
    const [x, y] = at(e);
    if (!drag) { canvas.style.cursor = inName(x, y) && onNameMove ? 'move' : ''; return; }
    const nx = Math.round((drag.px + (x - drag.x) / drag.kx) * 2) / 2, ny = Math.round((drag.py + (y - drag.y) / drag.ky) * 2) / 2;
    onNameMove(nx, ny);
  }
  function onUp(e) {
    // a left click (not a drag) on a shot's outline picks that shot
    if (freeDrag && freeDrag.button === 0 && e && Math.abs(e.clientX - freeDrag.x0) + Math.abs(e.clientY - freeDrag.y0) < 5) {
      // a click: a character or prop under it first (picked, the gizmo on it), else a shot's outline, else nothing
      const sel = extraAt(freeDrag.cx, freeDrag.cy);
      if (sel) pick(sel);
      else {
        const i = shotAt(freeDrag.cx, freeDrag.cy);
        if (i >= 0) { shotIdx = i; if (onShotPick) onShotPick(i); }
        else if (picked) pick(null);
      }
    }
    drag = null; freeDrag = null;
  }
  canvas.addEventListener('pointerdown', onDown);
  canvas.addEventListener('pointermove', onMove);
  canvas.addEventListener('pointerup', onUp);
  canvas.addEventListener('pointercancel', onUp);

  // ------------------------------------------------------------ the loop
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (!data) return;
    if (!canvas.offsetParent) { if (player && player.playing) player.pause(); return; }   // tab not shown
    const { v, lv } = vals();
    const W = opts.wide ? Math.round(H * 16 / 9) : 640;
    if (canvas.width !== W) {
      canvas.width = W; canvas.height = H;
      stageBox.style.width = W + 'px'; stageBox.style.height = H + 'px';
      dispatchEvent(new Event('resize'));       // the 3D view takes the new shape
    }
    if (opts.playing) {
      t += dt;
      shotT += dt;
      const hold = Math.max(0.1, f1(v, `HoldTime[${shotIdx}]`, 3));
      if (shotT >= hold) { shotT = 0; shotIdx = (shotIdx + 1) % 5; }
      for (let i = 0; i < 3; i++) drift[i] += f1(v, `CloudVel[${i}]`) * dt;
      // the level "loads" over ten seconds unless the slider holds it
      const target = opts.loaded >= 0 ? opts.loaded : Math.min(1, t / 10);
      const step = f1(v, 'SunApproachSpeed', 0.03) * dt * 30;
      sunP = sunP < target ? Math.min(target, sunP + step) : Math.max(target, sunP - step);
      if (player && !player.playing) player.play();
    } else if (player && player.playing) player.pause();
    if (opts.shot >= 0) shotIdx = opts.shot;
    if (player && player.stage) syncExtras().catch((e) => note('Extras: ' + e.message));
    if (!opts.freeCam && picked) pick(null);
    drawSky(v, W);
    if (glCanvas) ctx.drawImage(glCanvas, 0, 0, W, H);
    const after = f1(v, 'CharacterDisplayNameAfterFilmFxToggle', 1) !== 0;
    if (!after) drawName(v, lv, W);
    filmPass(W);
    if (after) drawName(v, lv, W);
  }
  raf = requestAnimationFrame(frame);
  load().catch((e) => note('Preview: ' + e.message));

  return {
    opts,
    get shot() { return shotIdx; },
    get look() { return look(); },
    get player() { return player; },
    get weapons() { return weapons; },
    get time() { return t; },
    restart() { t = 0; shotT = 0; shotIdx = 0; sunP = 0; drift.fill(0); },
    // the free camera put back to look at the character from the front-left
    resetFreeCam() { free.target.set(0, 1, 0); free.yaw = 0.6; free.pitch = 0.25; free.dist = 4.5; },
    // shot n's numbers from the free camera (null when it looks straight up or down)
    shotFromView(n = shotIdx) { const { v } = vals(); return shotFromView(f1(v, `Azimuth[${n}]`)); },
    // the free camera put where shot n looks from (so you can fly on from a game shot)
    freeCamFromShot(n) {
      const { v } = vals();
      const C = shotMatrix(v, n).invert();
      const c = new THREE.Vector3().setFromMatrixPosition(C);
      const e = new THREE.Euler().setFromQuaternion(new THREE.Quaternion().setFromRotationMatrix(C), 'YXZ');
      free.yaw = e.y; free.pitch = -e.x;
      free.fov = f1(v, `FieldOfView[${n}]`, 30) || 30;
      free.dist = Math.max(1, c.length());
      const cp = Math.cos(free.pitch);
      free.target.set(c.x - free.dist * cp * Math.sin(free.yaw), c.y - free.dist * Math.sin(free.pitch),
                      c.z - free.dist * cp * Math.cos(free.yaw));
    },
    set freeFov(x) { free.fov = Math.max(10, Math.min(100, +x || 50)); },
    get freeFov() { return free.fov; },
    refreshCharacter() { return load().catch((e) => note('Preview: ' + e.message)); },
    // the picked character / prop ({kind: 'char' | 'prop', i}, or null), and picking one from the page
    get picked() { return picked; },
    pick(sel) { pick(sel); },
    setGizmoMode(m) { if (gizmo) { gizmo.setMode(m); gizmo.showX = gizmo.showZ = !(picked && picked.kind === 'char' && m === 'rotate'); } },
    // (tests) the gizmo moved by (dx, dy, dz) in the world, as a drag would
    testMove(dx, dy, dz) { if (!gizmoProxy || !picked) return false; gizmoProxy.position.x += dx; gizmoProxy.position.y += dy;
      gizmoProxy.position.z += dz; onGizmoMove(); return true; },
    get gizmoState() { return gizmo ? { visible: gizmo.visible, enabled: gizmo.enabled, attached: gizmo.object === gizmoProxy,
      inScene: !!gizmo.parent, pos: gizmoProxy.position.toArray().map((x) => +x.toFixed(3)), mode: gizmo.mode } : null; },
    get extrasLoaded() { return { chars: actors.map((a) => !!a), props: propObjs.map((p) => !!p) }; },
    refreshWeapon() { return player ? loadWeapons(player.stage && skelLast).catch((e) => note('Preview: ' + e.message)) : null; },
    dispose() {
      disposed = true;
      cancelAnimationFrame(raf);
      canvas.removeEventListener('pointerdown', onDown);
      canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointercancel', onUp);
      canvas.removeEventListener('wheel', onWheel);
      removeEventListener('keydown', onKey);
      removeEventListener('keyup', onKey);
      clearWeapons();
      clearExtras();
      if (gizmo) { gizmo.detach(); gizmo.dispose(); gizmo = null; }
      if (player) player.dispose();
      player = null;
    },
  };
}
