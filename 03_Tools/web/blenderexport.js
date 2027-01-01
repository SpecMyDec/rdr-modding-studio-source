// The level as the 3D editor has it, with every Studio object, as one .glb each of whose nodes says which collection it belongs in
// (2026-12-29, the user: "Give the option to export the model with all studio objects, all organized in the collections in blender").
// The server (rdrstudio/blendlevel.py, route level_blend) runs it through Blender: a .blend with nested collections.
// Laid out as the Blender add-on's level (game x, y, z = Blender -x, z, y): what is modelled over it fits there and in the Studio.

import * as THREE from 'three';
import { Glb } from './sceneglb.js';

const FLOAT = 5126, UINT = 5125;
const TURN = new THREE.Matrix4().makeRotationY(Math.PI);

function key(m) {
  return [m.map?.uuid || '', m.color?.getHexString() || '', (m.opacity ?? 1).toFixed(2), m.vertexColors ? 'v' : '', m.blending, m.alphaTest].join('|');
}

async function picture(tex) {                             // a texture's image as .png / .jpg bytes
  const im = tex.image, src = im?.currentSrc || im?.src || '';
  if (src) {
    const r = await fetch(src);
    if (r.ok) {
      const b = await r.blob();
      if (/png|jpe?g/.test(b.type)) return [new Uint8Array(await b.arrayBuffer()), /png/.test(b.type) ? 'image/png' : 'image/jpeg'];
    }
  }
  const w = im?.width, h = im?.height;
  if (!w || !h) return null;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const g = c.getContext('2d');
  if (im.data) {                                          // (a picture made in the page: its rows of RGBA bytes)
    const px = new Uint8ClampedArray(im.data.buffer, im.data.byteOffset, w * h * 4);
    g.putImageData(new ImageData(new Uint8ClampedArray(px), w, h), 0, 0);
  } else g.drawImage(im, 0, 0);
  const b = await new Promise((r) => c.toBlob(r, 'image/png'));
  return [new Uint8Array(await b.arrayBuffer()), 'image/png'];
}

class Level extends Glb {
  constructor(name) {
    super();
    this.j.scenes[0].name = name;
    this.made = new Map();                                // a material's look -> its number
    this.tex = new Map();                                 // a texture -> its number (or null: no picture)
    this.shapes = new Map();                              // the same geometry and materials -> its mesh
    this.root = null;
  }

  async texture(t) {
    const id = t.image?.currentSrc || t.image?.src || t.uuid;
    if (this.tex.has(id)) return this.tex.get(id);
    let got = null;
    try {
      const p = await picture(t);
      if (p) {
        this.j.images.push({ bufferView: this.view(p[0]), mimeType: p[1] });
        this.j.textures.push({ source: this.j.images.length - 1, sampler: 0 });
        got = this.j.textures.length - 1;
      }
    } catch { /* without its picture */ }
    this.tex.set(id, got);
    return got;
  }

  async look(m, name) {
    const k = key(m);
    if (this.made.has(k)) return this.made.get(k);
    const second = m.blending === THREE.CustomBlending || m.blending === THREE.MultiplyBlending;
    const out = { name: name.slice(0, 50), doubleSided: true, alphaMode: 'OPAQUE',
                  pbrMetallicRoughness: { metallicFactor: 0, roughnessFactor: 1 }, extras: {} };
    const at = this.j.materials.push(out) - 1;
    this.made.set(k, at);
    const c = m.color || new THREE.Color(0xffffff), op = m.opacity ?? 1;
    out.pbrMetallicRoughness.baseColorFactor = [Math.min(1, c.r), Math.min(1, c.g), Math.min(1, c.b), op];
    if (m.map) {
      const t = await this.texture(m.map);
      if (t != null) out.pbrMetallicRoughness.baseColorTexture = { index: t };
    }
    if (op < 1) out.alphaMode = 'BLEND';
    else if (m.map && m.alphaTest > 0) { out.alphaMode = 'MASK'; out.alphaCutoff = m.alphaTest; }
    if (m.vertexColors) out.extras.rdr_baked = 1;         // (the light baked into the level: multiplied in by the script)
    // a shadow laid over what is under it: 2 = the game's double modulate (mid grey leaves the ground as it is)
    if (second) out.extras.rdr_multiply = m.blending === THREE.CustomBlending ? 2 : 1;
    return at;
  }

  // the meshes and lines under `root`, in its own space, as one mesh; null: nothing drawn
  async shape(root, name, skip) {
    const parts = [], inv = new THREE.Matrix4();
    root.updateWorldMatrix(true, true);
    inv.copy(root.matrixWorld).invert();
    root.traverse((o) => {
      if (!(o.isMesh || o.isLine) || !o.geometry?.getAttribute('position')?.count || skip?.(o)) return;
      const mats = [].concat(o.material);
      if (mats.every((m) => (m.opacity ?? 1) === 0)) return;                 // (there to be clicked, never seen)
      parts.push([o, mats, new THREE.Matrix4().multiplyMatrices(inv, o.matrixWorld)]);
    });
    if (!parts.length) return null;
    const id = parts.map(([o, mats, m]) => o.geometry.uuid + mats.map((x) => key(x)).join(',') + m.elements.map((v) => v.toFixed(4)).join(',')).join(';');
    if (this.shapes.has(id)) return this.shapes.get(id);
    const prims = [];
    for (const [o, mats, m] of parts) {
      const geo = o.geometry, pos = geo.getAttribute('position'), n = pos.count, P = {};
      const xyz = new Float32Array(n * 3), v = new THREE.Vector3();
      for (let i = 0; i < n; i++) { v.fromBufferAttribute(pos, i).applyMatrix4(m); xyz[3 * i] = v.x; xyz[3 * i + 1] = v.y; xyz[3 * i + 2] = v.z; }
      P.POSITION = this.accessor(xyz, 'VEC3', FLOAT, 34962, true);
      if (o.isLine) {
        const mode = o.isLineSegments ? 1 : 3;
        const ix = geo.getIndex();
        prims.push({ attributes: P, mode, material: await this.look(mats[0], name),
                     ...(ix ? { indices: this.accessor(new Uint32Array(ix.array), 'SCALAR', UINT, 34963) } : {}) });
        continue;
      }
      const uv = geo.getAttribute('uv'), flip = mats.find((x) => x.map)?.map.flipY;
      if (uv && uv.count === n && mats.some((x) => x.map)) {
        const st = new Float32Array(n * 2);
        for (let i = 0; i < n; i++) { st[2 * i] = uv.getX(i); st[2 * i + 1] = flip ? 1 - uv.getY(i) : uv.getY(i); }
        P.TEXCOORD_0 = this.accessor(st, 'VEC2', FLOAT, 34962);
      }
      const col = geo.getAttribute('color');
      if (col && col.count === n && mats.some((x) => x.vertexColors)) {
        const rgb = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) { rgb[3 * i] = Math.min(1, col.getX(i)); rgb[3 * i + 1] = Math.min(1, col.getY(i)); rgb[3 * i + 2] = Math.min(1, col.getZ(i)); }
        P.COLOR_0 = this.accessor(rgb, 'VEC3', FLOAT, 34962);
      }
      const ix = geo.getIndex(), all = ix ? new Uint32Array(ix.array) : Uint32Array.from({ length: n }, (_, i) => i);
      if (m.determinant() < 0) for (let i = 0; i + 2 < all.length; i += 3) [all[i + 1], all[i + 2]] = [all[i + 2], all[i + 1]];
      const groups = Array.isArray(o.material) && geo.groups.length ? geo.groups : [{ start: 0, count: all.length, materialIndex: 0 }];
      for (const g of groups) {
        const mat = mats[g.materialIndex || 0] || mats[0], cut = all.slice(g.start, g.start + Math.min(g.count, all.length - g.start));
        if (cut.length < 3 || (mat.opacity ?? 1) === 0) continue;
        prims.push({ attributes: P, material: await this.look(mat, name), indices: this.accessor(cut, 'SCALAR', UINT, 34963) });
      }
    }
    if (!prims.length) return null;
    this.j.meshes.push({ name, primitives: prims });
    this.shapes.set(id, this.j.meshes.length - 1);
    return this.j.meshes.length - 1;
  }

  async put({ path, name, obj, data, shown, skip }) {
    const mesh = await this.shape(obj, name, skip);
    const p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
    const world = new THREE.Matrix4().multiplyMatrices(TURN, obj.matrixWorld);
    world.decompose(p, q, s);
    const n = { name, translation: p.toArray(), rotation: q.toArray(), scale: s.toArray(),
                extras: { rdr_collection: path.join('/'), rdr_shown: shown === false ? 0 : 1 } };
    if (mesh != null) n.mesh = mesh;
    for (const [k, v] of Object.entries(data || {})) {
      if (v == null || v === '' || typeof v === 'function') continue;
      n.extras[k] = typeof v === 'object' ? JSON.stringify(v).slice(0, 2000) : v;
    }
    this.node(n);
  }
}

// entries: [{path: [collection, sub collection], name, obj, data: {what the Studio knows of it}, shown}] -> {blob, objects}
export async function levelGlb(name, entries, say = () => {}) {
  const g = new Level(name);
  let k = 0;
  for (const e of entries) {
    await g.put(e);
    if (++k % 100 === 0) { say(k, entries.length); await new Promise((r) => setTimeout(r)); }
  }
  return { blob: g.blob(), objects: k };
}
