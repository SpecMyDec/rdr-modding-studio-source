// Level > Load screen: a live preview of the level's load screen, drawn the way the game draws it
// (rdrstudio/loadpreview.py has the decoded draw order and numbers).
//
//   startLoadPreview({ canvas, stageBox, archive, live, onNote }) -> handle { dispose(), refreshCharacter(), opts }
//
// live() returns what the page holds now (unsaved edits included): { values: {key: [numbers]}, name, lines, gap,
// scale, code, clip }. The sky, sun, clouds, name and the five camera shots follow it every frame; the character and
// its loop animation are loaded again by refreshCharacter() when the page's picks change.

import * as THREE from 'three';
import { createAnimPlayer, decodeAnim } from './anim3d.js';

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

export function startLoadPreview({ canvas, stageBox, archive, live, onNote, onNameMove }) {
  const note = onNote || (() => {});
  // which console's look: the Xbox draws the load screen far brighter than the PS2 (the user's screenshots, 2026-12-09)
  const look = () => (window.rdrPlatform && window.rdrPlatform() === 'xbox' ? 'xbox' : 'ps2');
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const opts = { playing: true, shot: -1, loaded: -1, wide: false, film: true, keepName: true, anim: 'loop' };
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
    for (let i = 0; i < W * H; i++) tint[i] = d[i * 4] / 183;     // the map's brightest grey (its centre) = 1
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
      note('');
    } catch (e) { note(`${c.model}: ${e.message} (bones shown)`); if (player) player.setShow('skeleton'); }
  }

  // The load show lights its character with one light (LightDirection: the way it shines; LightDiffuse: its strength
  // and colour) and little else -- the side away from it goes nearly black on the game's screen.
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
    sun.color.setRGB(clamp01(ld[1]), clamp01(ld[2]), clamp01(ld[3]));
    sun.intensity = 3.7 * ld[0];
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
  function placeCamera(camera, rigRoot) {
    const { v } = vals();
    const n = shotIdx;
    const fov = f1(v, `FieldOfView[${n}]`, 30), dist = f1(v, `Distance[${n}]`, -3.6);
    const az = f1(v, `Azimuth[${n}]`), inc = f1(v, `Incline[${n}]`);
    const rot = f1(v, `RotateY[${n}]`), offY = f1(v, `OffsetY[${n}]`);
    const W = canvas.width;
    placeLight(v);
    camera.fov = fov; camera.aspect = W / H; camera.near = 0.01; camera.far = 50;
    camera.position.set(0, 0, 0); camera.rotation.set(0, 0, 0); camera.updateProjectionMatrix();
    // world = translate(D x R.z + OffsetY up) . R(euler(-incline, azimuth, 0)) . rotY(RotateY)
    const R = new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(-inc, az, 0, 'YXZ'));
    const z = new THREE.Vector3(0, 0, 1).applyMatrix4(R).multiplyScalar(dist);
    const M = new THREE.Matrix4().makeTranslation(z.x, z.y + offY, z.z).multiply(R)
      .multiply(new THREE.Matrix4().makeRotationY(rot));
    // the skeleton's feet stand LIFT above the shot's origin, as the game's own screen shows them (Bear Mountain:
    // Shadow Wolf's boots just above OffsetY); the viewer's skeleton has them at floorY
    if (player) {
      if (opts.anim !== 'end') loopFloor = player.floorY;
      const floor = opts.anim === 'end' && loopFloor != null ? loopFloor : player.floorY;
      M.multiply(new THREE.Matrix4().makeTranslation(0, LIFT - floor, 0));
    }
    placeWeapons(M);
    rigRoot.matrixAutoUpdate = false;
    rigRoot.matrix.copy(M);
    rigRoot.matrixWorldNeedsUpdate = true;
    rigRoot.updateMatrixWorld(true);
  }

  // ------------------------------------------------------------ the 2D sky
  function drawSky(v, W) {
    const sx = W / 640;
    ctx.fillStyle = rgb(fn(v, 'BackgroundColor', 3));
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
    // the game's passes (0x3281E0): a brightness adds a grey of 64 x b (of 255); a contrast blends the screen away
    // from a grey of 64 x (1 - Brightness) by k (GS alpha (Cd - Cs) x k + Cd, or x (1 + k) + Cs below 0: the same)
    // The Xbox (the user's screenshot of Bear Mountain, 2026-12-09) is far brighter: no grey pivot, the two contrasts
    // simply multiply, nothing is cut off before the tint, the tint map's centre is x 1 and SoloBrightness lifts the
    // blacks more. PS2: the centre is x 0.8 (PCSX2, the same level).
    const Q = 64 / 255, xbox = look() === 'xbox';
    const lut = new Float32Array(256);
    for (let i = 0; i < 256; i++) {
      let c = i / 255;
      if (xbox) {
        c += (cz.PreBrightness || 0) * Q;
        c *= (1 + (cz.Contrast2 || 0)) * (1 + (cz.Contrast || 0));
        lut[i] = Math.max(0, c);
        continue;
      }
      if (cz.PreBrightness) c = clamp01(c + cz.PreBrightness * Q);
      if (cz.Contrast2) c = clamp01(c + (c - Q) * cz.Contrast2);
      if (cz.Contrast) { const P = (1 - (cz.Brightness || 0)) * Q; c = clamp01(c + (c - P) * cz.Contrast); }
      lut[i] = c * 0.797;
    }
    const T = cz.T || 0, col = cz.Color || [1, 1, 1];
    const tc = [1 + (col[0] - 1) * T, 1 + (col[1] - 1) * T, 1 + (col[2] - 1) * T];
    const floor = (cz.SoloBrightness || 0) * (xbox ? 0.58 : Q);
    const tm = tintAt(W);
    const img = ctx.getImageData(0, 0, W, H), d = img.data;
    for (let i = 0, p = 0; i < d.length; i += 4, p++) {
      let r = lut[d[i]], g = lut[d[i + 1]], b = lut[d[i + 2]];
      if (T) { const y = 0.299 * r + 0.587 * g + 0.114 * b; r = y * tc[0]; g = y * tc[1]; b = y * tc[2]; }
      if (tm) { const k = tm[p]; r *= k; g *= k; b *= k; }
      d[i] = clamp01(r + floor) * 255; d[i + 1] = clamp01(g + floor) * 255; d[i + 2] = clamp01(b + floor) * 255;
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
  const GLYPH = 1.535, LINE_UNIT = 3.19;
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
    // the Xbox draws the colour twice as bright (the PS2's 128 = full: 0.4, 0.9, 0.7 shows as 0.8, 1, 1)
    const colour = rgb(fn(v, 'CharacterDisplayNameColor', 3).map((c) => c * (look() === 'xbox' ? 2 : 1)));
    ctx.globalAlpha = a;
    const fb = ((data.font && data.font.base) || 25) * GLYPH;
    const x0 = pos[0] * kx, y0 = pos[1];
    const x1 = drawText((lv.name || '').replace(/_/g, ' '), x0, y0 + fb * sc, sc, colour, kx);
    nameBox = { x0: x0 - 4, y0: y0 - 4, x1: Math.max(x1, x0 + 20) + 4, y1: y0 + (fb + 6 * GLYPH) * sc + 4, kx, px: pos[0], py: pos[1] };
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
    if (!inName(x, y) || !onNameMove) return;
    drag = { x, y, px: nameBox.px, py: nameBox.py, kx: nameBox.kx };
    canvas.setPointerCapture(e.pointerId);
    e.preventDefault();
  }
  function onMove(e) {
    const [x, y] = at(e);
    if (!drag) { canvas.style.cursor = inName(x, y) && onNameMove ? 'move' : ''; return; }
    const nx = Math.round((drag.px + (x - drag.x) / drag.kx) * 2) / 2, ny = Math.round((drag.py + (y - drag.y)) * 2) / 2;
    onNameMove(nx, ny);
  }
  function onUp() { drag = null; }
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
    refreshCharacter() { return load().catch((e) => note('Preview: ' + e.message)); },
    refreshWeapon() { return player ? loadWeapons(player.stage && skelLast).catch((e) => note('Preview: ' + e.message)) : null; },
    dispose() {
      disposed = true;
      cancelAnimationFrame(raf);
      canvas.removeEventListener('pointerdown', onDown);
      canvas.removeEventListener('pointermove', onMove);
      canvas.removeEventListener('pointerup', onUp);
      canvas.removeEventListener('pointercancel', onUp);
      clearWeapons();
      if (player) player.dispose();
      player = null;
    },
  };
}
