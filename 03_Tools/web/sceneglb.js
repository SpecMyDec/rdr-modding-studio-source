// A whole cutscene as one .glb for Blender (File > Import > glTF 2.0): every character on its own bones with its face's
// expressions, what they carry, the scene's camera, and the level around them when the map is drawn. 30 keys a second,
// one a picture of the cutscene. Read back by the server (rdrstudio/glbscene.py, route pup_scene_import), which finds
// each part by its name and takes only what was changed.

import * as THREE from 'three';

const FLOAT = 5126, USHORT = 5123, UINT = 5125;

export class Glb {
  constructor() {
    this.parts = [];
    this.size = 0;
    this.j = { asset: { version: '2.0', generator: 'RDR Modding Studio' }, scene: 0, scenes: [{ name: 'cutscene', nodes: [] }],
               nodes: [], meshes: [], accessors: [], bufferViews: [], materials: [], textures: [], images: [],
               samplers: [{ wrapS: 10497, wrapT: 10497 }], skins: [], cameras: [], animations: [] };
    this.pictures = new Map();
  }

  view(bytes, target) {
    const pad = (4 - (this.size % 4)) % 4;
    if (pad) { this.parts.push(new Uint8Array(pad)); this.size += pad; }
    this.j.bufferViews.push({ buffer: 0, byteOffset: this.size, byteLength: bytes.byteLength, ...(target ? { target } : {}) });
    this.parts.push(new Uint8Array(bytes.buffer, bytes.byteOffset, bytes.byteLength));
    this.size += bytes.byteLength;
    return this.j.bufferViews.length - 1;
  }

  accessor(array, type, componentType, target, range) {
    const n = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4, MAT4: 16 }[type];
    const a = { bufferView: this.view(array, target), componentType, count: array.length / n, type };
    if (range) {
      a.min = Array(n).fill(Infinity);
      a.max = Array(n).fill(-Infinity);
      for (let i = 0; i < array.length; i++) {
        const k = i % n;
        if (array[i] < a.min[k]) a.min[k] = array[i];
        if (array[i] > a.max[k]) a.max[k] = array[i];
      }
    }
    this.j.accessors.push(a);
    return this.j.accessors.length - 1;
  }

  node(n, parent) {
    this.j.nodes.push(n);
    const i = this.j.nodes.length - 1;
    if (parent == null) this.j.scenes[0].nodes.push(i);
    else (this.j.nodes[parent].children ||= []).push(i);
    return i;
  }

  async material(m) {                                     // a viewer's material, its picture as the server has it
    const src = m.map?.image?.currentSrc || m.map?.image?.src || '';
    const key = src || m.color?.getHexString() || 'plain';
    if (this.pictures.has(key)) return this.pictures.get(key);
    const out = { name: `m${this.j.materials.length}`, doubleSided: true, alphaMode: src ? 'MASK' : 'OPAQUE',
                  pbrMetallicRoughness: { metallicFactor: 0, roughnessFactor: 1 } };
    if (src) out.alphaCutoff = 0.35;
    const at = this.j.materials.push(out) - 1;
    this.pictures.set(key, at);
    if (src) {
      try {
        const r = await fetch(src);
        const bytes = new Uint8Array(await r.arrayBuffer());
        this.j.images.push({ bufferView: this.view(bytes), mimeType: 'image/png' });
        this.j.textures.push({ source: this.j.images.length - 1, sampler: 0 });
        out.pbrMetallicRoughness.baseColorTexture = { index: this.j.textures.length - 1 };
      } catch { /* without its picture */ }
    } else if (m.color) out.pbrMetallicRoughness.baseColorFactor = [m.color.r, m.color.g, m.color.b, 1];
    return at;
  }

  async mesh(geo, mats, name, extra = {}) {               // one primitive a material; -> its number, or null for an empty one
    const list = [].concat(mats), index = geo.getIndex().array, P = {};
    P.POSITION = this.accessor(new Float32Array(geo.getAttribute('position').array), 'VEC3', FLOAT, 34962, true);
    const uv = geo.getAttribute('uv');
    if (uv) P.TEXCOORD_0 = this.accessor(new Float32Array(uv.array), 'VEC2', FLOAT, 34962);
    if (extra.skin) {
      P.JOINTS_0 = this.accessor(new Uint16Array(geo.getAttribute('skinIndex').array), 'VEC4', USHORT, 34962);
      P.WEIGHTS_0 = this.accessor(evenWeights(geo.getAttribute('skinWeight').array), 'VEC4', FLOAT, 34962);
    }
    const targets = (geo.morphAttributes?.position || []).map((a) => ({ POSITION: this.accessor(new Float32Array(a.array), 'VEC3', FLOAT, 34962, true) }));
    const prims = [], groups = geo.groups.length ? geo.groups : [{ start: 0, count: index.length, materialIndex: 0 }];
    for (const g of groups) {
      if (!g.count) continue;
      prims.push({ attributes: P, material: await this.material(list[g.materialIndex || 0] || list[0]),
                   indices: this.accessor(new Uint32Array(index.slice(g.start, g.start + g.count)), 'SCALAR', UINT, 34963),
                   ...(targets.length ? { targets } : {}) });
    }
    if (!prims.length) return null;
    const m = { name, primitives: prims };
    if (targets.length) { m.weights = targets.map(() => 0); m.extras = { targetNames: targets.map((_, i) => 'face' + (i + 1)) }; }
    this.j.meshes.push(m);
    return this.j.meshes.length - 1;
  }

  blob() {
    if (!this.j.images.length) for (const k of ['images', 'textures']) delete this.j[k];
    for (const k of ['skins', 'cameras', 'animations']) if (!this.j[k].length) delete this.j[k];
    this.j.buffers = [{ byteLength: this.size + ((4 - (this.size % 4)) % 4) }];
    const text = new TextEncoder().encode(JSON.stringify(this.j)), tp = (4 - (text.length % 4)) % 4, bp = (4 - (this.size % 4)) % 4;
    const head = new DataView(new ArrayBuffer(20)), bin = new DataView(new ArrayBuffer(8));
    head.setUint32(0, 0x46546c67, true);
    head.setUint32(4, 2, true);
    head.setUint32(8, 20 + text.length + tp + 8 + this.size + bp, true);
    head.setUint32(12, text.length + tp, true);
    head.setUint32(16, 0x4e4f534a, true);
    bin.setUint32(0, this.size + bp, true);
    bin.setUint32(4, 0x004e4942, true);
    return new Blob([head, text, ' '.repeat(tp), bin, ...this.parts, new Uint8Array(bp)], { type: 'model/gltf-binary' });
  }
}

function evenWeights(a) {
  const w = new Float32Array(a);
  for (let i = 0; i < w.length; i += 4) {
    const t = w[i] + w[i + 1] + w[i + 2] + w[i + 3];
    if (t > 0) for (let k = 0; k < 4; k++) w[i + k] /= t; else w[i] = 1;
  }
  return w;
}

export async function sceneGlb(layer, say = () => {}) {
  const g = new Glb(), { d, data } = layer, N = layer.frames;
  const times = new Float32Array(N).map((_, k) => k / 30), t = g.accessor(times, 'SCALAR', FLOAT, null, true);
  const anim = { name: 'cutscene', samplers: [], channels: [] };
  const key = (node, path, values, type) => {
    anim.samplers.push({ input: t, output: g.accessor(values, type, FLOAT), interpolation: 'LINEAR' });
    anim.channels.push({ sampler: anim.samplers.length - 1, target: { node, path } });
  };
  const e = new THREE.Euler(), q = new THREE.Quaternion(), last = new THREE.Quaternion();
  const turns = (o, order) => {                           // a rotation a picture, each the short way from the one before
    const out = new Float32Array(N * 4);
    for (let k = 0; k < N; k++) {
      const x = k * d.stride + o;
      q.setFromEuler(e.set(data[x], data[x + 1], data[x + 2], order));
      if (k && q.dot(last) < 0) q.set(-q.x, -q.y, -q.z, -q.w);
      last.copy(q);
      out.set([q.x, q.y, q.z, q.w], 4 * k);
    }
    return out;
  };
  const places = (o) => {
    const out = new Float32Array(N * 3);
    for (let k = 0; k < N; k++) for (let i = 0; i < 3; i++) out[3 * k + i] = data[k * d.stride + o + i];
    return out;
  };

  for (const a of layer.people || []) {
    const tr = a.track, p = a.parts;
    if (!tr.floats || !p) continue;
    say(`Writing ${tr.actor || tr.name}…`);
    const top = g.node({ name: tr.name, extras: { rdr: 'character' } }), joints = [];
    p.bones.forEach((b, i) => {
      joints.push(g.node({ name: b.name, translation: [...b.offset] }, b.parent < 0 ? top : joints[b.parent]));
      if (i < p.driven) key(joints[i], 'rotation', turns(tr.offset + 3 + 3 * i, 'YZX'), 'VEC4');
      if (b.parent < 0) key(joints[i], 'translation', places(tr.offset), 'VEC3');
    });
    const inv = new Float32Array(16 * p.bones.length);
    p.bind.forEach((b, i) => inv.set([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, -b[0], -b[1], -b[2], 1], 16 * i));
    g.j.skins.push({ name: tr.name, joints, inverseBindMatrices: g.accessor(inv, 'MAT4', FLOAT) });
    const mesh = await g.mesh(p.geo, p.mats, tr.name + '_body', { skin: true });
    if (mesh == null) continue;
    const body = g.node({ name: tr.name + '_body', mesh, skin: g.j.skins.length - 1 }, top), f = layer.faceOf(tr.name);
    const many = g.j.meshes[mesh].weights?.length || 0;
    if (f && many) {
      const w = new Float32Array(N * many);
      for (let k = 0; k < N; k++) for (let i = 0; i < Math.min(many, f.floats); i++) w[k * many + i] = data[k * d.stride + f.offset + i];
      key(body, 'weights', w, 'SCALAR');
    }
  }
  for (const a of layer.things || []) {
    const tr = a.track;
    if (!a.parts || tr.floats < 6) continue;
    const mesh = await g.mesh(a.parts.geo, a.parts.mats, tr.name);
    if (mesh == null) continue;
    const n = g.node({ name: tr.name, mesh, extras: { rdr: 'thing' } });
    key(n, 'translation', places(tr.offset), 'VEC3');
    key(n, 'rotation', turns(tr.offset + 3, 'YZX'), 'VEC4');
  }
  if (layer.cam) {
    const wide = data[layer.cam.offset + 6] || 0.95;
    g.j.cameras.push({ name: 'camera', type: 'perspective',
                       perspective: { yfov: 2 * Math.atan(Math.tan(wide / 2) * 0.65), aspectRatio: 1 / 0.65, znear: 0.05, zfar: 2000 } });
    const n = g.node({ name: 'camera', camera: 0, extras: { rdr: 'camera' } });
    key(n, 'translation', places(layer.cam.offset), 'VEC3');
    key(n, 'rotation', turns(layer.cam.offset + 3, 'YXZ'), 'VEC4');
  }
  if (layer.level && layer.want.map) {
    say('Writing the map…');
    const top = g.node({ name: 'map' });
    for (const m of layer.level.group.children) {
      if (!m.geometry?.getIndex()?.count || m.renderOrder) continue;         // the shadows laid on the ground stay out
      const mesh = await g.mesh(m.geometry, m.material, 'map');
      if (mesh != null) g.node({ name: 'map_piece', mesh, translation: m.position.toArray(), rotation: m.quaternion.toArray() }, top);
    }
  }
  g.j.animations.push(anim);
  return g.blob();
}
