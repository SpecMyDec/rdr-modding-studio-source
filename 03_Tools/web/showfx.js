// showfx.js -- a cutscene's effects in the viewer (2026-12-17: the mansion roof's blast and its burning fuses were
// not drawn: "mansroof 02 the explosion never shows").
//
// /api/show_fx (rdrstudio/showfx.py) gives each effect track's emitters and their particle systems (.swptx: life,
// spread, speed, texture tiles, and size / colour / pull over a particle's life). An effect starts at the picture its
// track leaves 0 0 0; every particle is worked out from the scene's time alone -- when it was born, from a seed its
// spread and speed -- so a picture is the same played, dragged to or jumped to. A burst (the blast) is all born at
// once; the others are born so many a second for the emitter's life (or the whole scene when it loops).

import * as THREE from 'three';

const VS = `attribute vec4 aColor; attribute float aSize; attribute float aTile; uniform float uScale;
varying vec4 vColor; varying float vTile;
void main() { vColor = aColor; vTile = aTile; vec4 mv = modelViewMatrix * vec4(position, 1.0);
  gl_PointSize = aSize * uScale / max(0.1, -mv.z); gl_Position = projectionMatrix * mv; }`;
const FS = `uniform sampler2D map; uniform vec2 tiles; varying vec4 vColor; varying float vTile;
void main() { float t = floor(vTile + 0.5); vec2 cell = vec2(mod(t, tiles.x), floor(t / tiles.x));
  vec4 c = texture2D(map, (gl_PointCoord + cell) / tiles) * vColor; if (c.a < 0.01) discard; gl_FragColor = c; }`;
const GLOWS = new Set([2, 9, 11]);                        // BlendSet of light added to the picture: the game's 253 fires, sparks and
                                                           // flashes (2), glares and water glints (9, 11); smoke, dust, debris 0
const CAP = 600;                                           // particles drawn of one system at most
const textures = new Map();

function texture(archive, name) {
  const key = archive + '|' + name;
  if (!textures.has(key)) {
    const t = new THREE.TextureLoader().load(`/api/load_show_tex.png?archive=${encodeURIComponent(archive)}&name=${encodeURIComponent(name + '.tex')}`);
    t.flipY = false;
    textures.set(key, t);
  }
  return textures.get(key);
}

function seeded(n) {                                       // the same numbers for the same particle every time
  let a = (n * 2654435761) >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return (((t ^ (t >>> 14)) >>> 0) / 4294967296) * 2 - 1;
  };
}

function keyed(keys, u, what) {                            // a value of the system's keyframes at u (0..1 of a life)
  if (!keys.length) return what === 'size' ? 0.3 : what === 'color' ? [1, 1, 1, 1] : [0, 0, 0];
  let i = 0;
  while (i + 1 < keys.length && keys[i + 1].t < u) i++;
  const a = keys[i], b = keys[Math.min(i + 1, keys.length - 1)];
  const f = b.t > a.t ? Math.max(0, Math.min(1, (u - a.t) / (b.t - a.t))) : 0;
  const mix = (x, y) => x + (y - x) * f;
  if (what === 'size') return mix(a.size, b.size);
  return a[what].map((x, k) => mix(x, b[what][k]));
}

export async function loadFx(layer) {
  try {
    const j = await (await fetch('/api/show_fx?show=' + encodeURIComponent(layer.show))).json();
    if (!j.ok || !j.effects?.length) return null;
    return new Fx(layer, j);
  } catch { return null; }
}

class Fx {
  constructor(layer, j) {
    this.layer = layer;
    this.group = new THREE.Group();
    layer.group.add(this.group);
    this.list = [];
    const { stride } = layer.d, data = layer.data;
    let n = 0;
    for (const e of j.effects) {
      const t = layer.d.tracks.find((x) => x.name === e.track);
      if (!t) continue;
      let f0 = -1;
      for (let k = 0; k < layer.frames; k++) {
        const o = k * stride + t.offset;
        if (Math.abs(data[o]) + Math.abs(data[o + 1]) + Math.abs(data[o + 2]) > 1e-3) { f0 = k; break; }
      }
      if (f0 < 0) continue;
      for (const em of e.emitters) for (const sy of em.systems) this.list.push(this.system(t, f0, em, sy, j.archive, n++));
    }
  }

  system(t, f0, em, sy, archive, id) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(CAP * 3), 3).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aColor', new THREE.BufferAttribute(new Float32Array(CAP * 4), 4).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aSize', new THREE.BufferAttribute(new Float32Array(CAP), 1).setUsage(THREE.DynamicDrawUsage));
    g.setAttribute('aTile', new THREE.BufferAttribute(new Float32Array(CAP), 1).setUsage(THREE.DynamicDrawUsage));
    const q = sy.params || {};
    const mat = new THREE.ShaderMaterial({
      uniforms: { map: { value: texture(archive, q.TextureName || 'ptx_01') },
                  tiles: { value: new THREE.Vector2(q.NumTextureTilesX || 1, q.NumTextureTilesY || 1) }, uScale: { value: 600 } },
      vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false,
      blending: GLOWS.has(q.BlendSet || 0) ? THREE.AdditiveBlending : THREE.NormalBlending });
    const points = new THREE.Points(g, mat);
    points.frustumCulled = false;
    points.onBeforeRender = (renderer, _s, camera) => {          // the size of a metre on the screen, as the 3D editor's
      mat.uniforms.uScale.value = renderer.domElement.height / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov || 50) / 2));
    };
    this.group.add(points);
    const v3 = (x) => (Array.isArray(x) ? [x[0] || 0, x[1] || 0, x[2] || 0] : [0, 0, 0]);
    return { t, f0, em, sy, q, points, id, pv: v3(q.PositionVar), v0: v3(q.Velocity), vv: v3(q.VelocityVar),
             life: Math.max(0.05, q.Life || 1), lifeVar: q.LifeVar || 0 };
  }

  where(s, k) {                                            // the effect's place at picture k, and its emitter's offset turned with it
    if (s.em.world) return s.em.offset;                    // started by another effect: at its own place in the level
    const o = Math.max(s.f0, Math.min(this.layer.frames - 1, k)) * this.layer.d.stride + s.t.offset, a = this.layer.data;
    const ry = a[o + 4] || 0, [x, y, z] = s.em.offset, c = Math.cos(ry), sn = Math.sin(ry);
    return [a[o] + x * c + z * sn, a[o + 1] + y, a[o + 2] - x * sn + z * c];
  }

  pose(k, on) {
    this.group.visible = on;
    if (!on) return;
    for (const s of this.list) {
      const g = s.points.geometry, pos = g.attributes.position.array, col = g.attributes.aColor.array,
        size = g.attributes.aSize.array, tile = g.attributes.aTile.array;
      const start = s.em.start || 0, now = (k - s.f0) / 30 - start, rate = s.sy.rate || 0, most = s.life + s.lifeVar;
      let n = 0;
      if (now >= 0 && rate > 0) {
        // the births that can be alive now
        let from = 0, to = 0;
        if (s.em.burst) { from = 0; to = Math.min(CAP, Math.round(rate)); }
        else {
          const lasts = Math.min(s.em.loop ? Infinity : s.em.life, s.em.stop == null ? Infinity : Math.max(0, s.em.stop - start));
          from = Math.max(0, Math.floor((now - most) * rate));
          to = Math.floor(Math.min(now, lasts) * rate) + 1;
          if (to - from > CAP) from = to - CAP;
        }
        for (let i = from; i < to && n < CAP; i++) {
          const born = s.em.burst ? 0 : i / rate, age = now - born;
          const r = seeded(s.id * 100003 + i), life = Math.max(0.05, s.life + r() * s.lifeVar);
          if (age < 0 || age >= life) continue;
          const u = age / life, at = this.where(s, s.f0 + Math.round((start + born) * 30)), acc = keyed(s.sy.keys, u, 'accel');
          for (let j = 0; j < 3; j++) {
            const v = s.v0[j] + r() * s.vv[j];
            pos[n * 3 + j] = at[j] + r() * s.pv[j] + v * age + 0.5 * acc[j] * age * age;
          }
          size[n] = keyed(s.sy.keys, u, 'size');
          const c = keyed(s.sy.keys, u, 'color');
          for (let j = 0; j < 4; j++) col[n * 4 + j] = Math.max(0, Math.min(1, c[j]));
          const t0 = s.q.StartTextureTile || 0, t1 = s.q.EndTextureTile != null ? s.q.EndTextureTile : t0;
          tile[n] = t0 + Math.min(t1 - t0, Math.floor(u * (t1 - t0 + 1)));
          n++;
        }
      }
      g.setDrawRange(0, n);
      g.attributes.position.needsUpdate = g.attributes.aColor.needsUpdate = true;
      g.attributes.aSize.needsUpdate = g.attributes.aTile.needsUpdate = true;
    }
  }

  dispose() {
    this.group.removeFromParent();
    for (const s of this.list) { s.points.geometry.dispose(); s.points.material.dispose(); }
  }
}
