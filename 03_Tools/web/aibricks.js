// aibricks.js — "Logic Bricks": the AI files as a node graph, like a blueprint (2026-12-08).
//
//   State files (.stateb)   a brick per state: its setup, its Run lines; each Go to line is a wire to the state it
//                            goes to (its condition on the wire). Drag from a brick's ● pin onto another brick to add
//                            a Go to; click a wire to change its condition / priority or delete it; double-click a
//                            brick to edit the whole state in the side panel.
//   Action files (.actb)    a brick per action in the order the game runs them, its commands by name; a Go to action
//                            command is a wire to that action. Double-click to edit in the side panel.
//   Action tables           the table, wired to every action it can pick (with its chance).
//   Logic tables (.tbl)     the whole machine: each slot wired to its state file's first state, every state of every
//                            file on one board, Go to wires across files. Double-click a state to open its file.
// Positions are kept per file (this browser's storage); Auto layout lays them out again.

const W = 270;          // brick width
const GAP_X = 120;
const GAP_Y = 26;
const COLORS = {
  state: '#3d6fb6', start: '#2f8f5b', action: '#b8742a', table: '#7d4fb3', slot: '#2f8f5b', stub: '#555',
  file: ['#3d6fb6', '#8f3d6f', '#3d8f86', '#8f7a3d', '#5b3d8f', '#3d8f4a', '#8f4a3d', '#3d5b8f'],
};

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function short(s, n) {
  s = String(s == null ? '' : s);
  return s.length > n ? s.slice(0, n - 1) + '…' : s;
}

function unq(s) { return String(s || '').replace(/^"|"$/g, ''); }

// ------------------------------------------------------------------ the graph engine
// nodes: [{id, title, sub, color, rows: [{text, title, pin (true = has an out pin), cls, onClick}], onDbl, x, y}]
// edges: [{from, row (index in from's rows, or -1 = the brick's bottom), to, label, title, color, onClick, dash}]
function drawGraph(host, g, opts) {
  host.innerHTML = '';
  host.style.cssText = 'position:relative;flex:1;min-height:520px;height:calc(100vh - 230px);overflow:hidden;'
    + 'background:#14161a;background-image:radial-gradient(#2a2e36 1px, transparent 1px);background-size:22px 22px;'
    + 'border:1px solid var(--line);border-radius:6px;user-select:none';
  const key = 'rdr.bricks.' + opts.key;
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(key) || '{}'); } catch (e) { saved = {}; }
  const view = saved.__view || { x: 30, y: 30, z: 1 };
  const world = el('div');
  world.style.cssText = 'position:absolute;left:0;top:0;transform-origin:0 0';
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.style.cssText = 'position:absolute;left:0;top:0;overflow:visible;width:1px;height:1px';
  world.append(svg);
  host.append(world);
  const apply = () => { world.style.transform = `translate(${view.x}px,${view.y}px) scale(${view.z})`; };
  apply();
  const save = () => {
    const out = { __view: view };
    for (const n of g.nodes) out[n.id] = [Math.round(n.x), Math.round(n.y)];
    try { localStorage.setItem(key, JSON.stringify(out)); } catch (e) { /* full */ }
  };

  // bricks
  const dom = {};
  for (const n of g.nodes) {
    const b = el('div');
    b.style.cssText = `position:absolute;width:${W}px;background:#1e2128;border:1px solid #3a3f4a;border-radius:7px;`
      + 'box-shadow:0 3px 10px rgba(0,0,0,.45);font-size:11.5px;color:#d8dbe2';
    const h = el('div');
    h.style.cssText = `background:${n.color || COLORS.state};padding:5px 9px;border-radius:6px 6px 0 0;cursor:move;`
      + 'font-weight:600;font-size:12px;display:flex;gap:6px;align-items:center;position:relative';
    h.append(el('span', null, n.title));
    if (n.sub) { const s = el('span', null, n.sub); s.style.cssText = 'opacity:.75;font-weight:400;font-size:10.5px;margin-left:auto'; h.append(s); }
    const inPin = el('span');
    inPin.style.cssText = 'position:absolute;left:-7px;top:8px;width:10px;height:10px;border-radius:50%;'
      + 'background:#cfd3db;border:2px solid #1e2128';
    h.append(inPin);
    b.append(h);
    if (n.title_tip) h.title = n.title_tip;
    const rows = el('div');
    rows.style.cssText = 'padding:4px 0';
    n._rowEls = [];
    n.rows.forEach((r, ri) => {
      const rw = el('div');
      rw.style.cssText = 'position:relative;padding:2px 16px 2px 9px;line-height:1.35;white-space:nowrap;overflow:hidden;'
        + 'text-overflow:ellipsis' + (r.onClick ? ';cursor:pointer' : '') + (r.style ? ';' + r.style : '');
      rw.textContent = r.text;
      if (r.title) rw.title = r.title;
      if (r.onClick) rw.onclick = (e) => { e.stopPropagation(); r.onClick(e); };
      if (r.pin) {
        const p = el('span');
        p.style.cssText = `position:absolute;right:-6px;top:50%;margin-top:-5px;width:10px;height:10px;border-radius:50%;`
          + `background:${r.pinColor || '#e2b04a'};border:2px solid #1e2128`;
        rw.append(p);
        r._pin = p;
      }
      rows.append(rw);
      n._rowEls.push(rw);
    });
    b.append(rows);
    if (opts.onConnect && n.connectable !== false) {
      const add = el('div', 'bricks-foot', '● drag to another brick: Go to');
      add.style.cssText = 'padding:3px 9px 5px;font-size:10.5px;color:#8c93a1;cursor:crosshair;border-top:1px dashed #333842';
      add.title = 'Drag from here and drop on another brick to add a "go to" line';
      add.onpointerdown = (e) => startConnect(e, n);
      b.append(add);
    }
    if (n.onDbl) b.ondblclick = (e) => { e.stopPropagation(); n.onDbl(); };
    world.append(b);
    dom[n.id] = b;
    n._el = b;
    // drag
    h.onpointerdown = (e) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      const sx = e.clientX, sy = e.clientY, ox = n.x, oy = n.y;
      h.setPointerCapture(e.pointerId);
      h.onpointermove = (m) => { n.x = ox + (m.clientX - sx) / view.z; n.y = oy + (m.clientY - sy) / view.z; place(n); wires(); };
      h.onpointerup = () => { h.onpointermove = null; h.onpointerup = null; save(); };
    };
  }
  const place = (n) => { n._el.style.left = n.x + 'px'; n._el.style.top = n.y + 'px'; };

  // positions: saved, else a layered layout
  const missing = g.nodes.filter((n) => !saved[n.id]);
  if (missing.length) layout(g, saved, missing.length === g.nodes.length);
  for (const n of g.nodes) {
    if (saved[n.id] && n.x == null) { [n.x, n.y] = saved[n.id]; }
    place(n);
  }

  // wires
  const pt = (n, side, rowIdx) => {
    if (side === 'in') return [n.x, n.y + 13];
    if (rowIdx === -1) return [n.x + W / 2, n.y + n._el.offsetHeight];
    const r = n._rowEls[rowIdx];
    return [n.x + W, n.y + (r ? r.offsetTop + r.offsetHeight / 2 : 13)];
  };
  const byId = {};
  for (const n of g.nodes) byId[n.id] = n;
  let tmp = null;
  function wires() {
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    for (const ed of g.edges) {
      const a = byId[ed.from], b = byId[ed.to];
      if (!a || !b) continue;
      const [x1, y1] = pt(a, 'out', ed.row);
      const [x2, y2] = pt(b, 'in');
      let d;
      if (ed.row === -1) {
        d = `M${x1},${y1} C${x1},${y1 + 40} ${x2 - 60},${y2} ${x2},${y2}`;
      } else {
        const dx = Math.max(60, Math.abs(x2 - x1) / 2);
        d = `M${x1},${y1} C${x1 + dx},${y1} ${x2 - dx},${y2} ${x2},${y2}`;
      }
      const hit = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      hit.setAttribute('d', d);
      hit.setAttribute('stroke', 'transparent');
      hit.setAttribute('stroke-width', '12');
      hit.setAttribute('fill', 'none');
      hit.style.cursor = ed.onClick ? 'pointer' : 'default';
      hit.style.pointerEvents = 'stroke';
      const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', d);
      p.setAttribute('stroke', ed.color || '#e2b04a');
      p.setAttribute('stroke-width', '2');
      p.setAttribute('fill', 'none');
      if (ed.dash) p.setAttribute('stroke-dasharray', '6 4');
      p.style.pointerEvents = 'none';
      const t = document.createElementNS('http://www.w3.org/2000/svg', 'title');
      t.textContent = ed.title || ed.label || '';
      hit.append(t);
      if (ed.onClick) hit.addEventListener('click', (e) => { e.stopPropagation(); ed.onClick(e); });
      hit.addEventListener('mouseenter', () => p.setAttribute('stroke-width', '3.5'));
      hit.addEventListener('mouseleave', () => p.setAttribute('stroke-width', '2'));
      svg.append(p, hit);
      if (ed.label && ed.label.length <= 26) {
        const tx = document.createElementNS('http://www.w3.org/2000/svg', 'text');
        tx.setAttribute('x', (x1 + x2) / 2);
        tx.setAttribute('y', (y1 + y2) / 2 - 4);
        tx.setAttribute('fill', '#aab0bc');
        tx.setAttribute('font-size', '10');
        tx.setAttribute('text-anchor', 'middle');
        tx.style.pointerEvents = 'none';
        tx.textContent = ed.label;
        svg.append(tx);
      }
    }
    if (tmp) {
      const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
      p.setAttribute('d', `M${tmp[0]},${tmp[1]} L${tmp[2]},${tmp[3]}`);
      p.setAttribute('stroke', '#7fd1ff');
      p.setAttribute('stroke-width', '2');
      p.setAttribute('stroke-dasharray', '5 4');
      svg.append(p);
    }
  }
  function startConnect(e, n) {
    e.stopPropagation();
    e.preventDefault();
    const rect = host.getBoundingClientRect();
    const toWorld = (cx, cy) => [(cx - rect.left - view.x) / view.z, (cy - rect.top - view.y) / view.z];
    const [sx, sy] = [n.x + W / 2, n.y + n._el.offsetHeight];
    const move = (m) => { const [wx, wy] = toWorld(m.clientX, m.clientY); tmp = [sx, sy, wx, wy]; wires(); };
    const up = (m) => {
      window.removeEventListener('pointermove', move);
      window.removeEventListener('pointerup', up);
      tmp = null;
      const [wx, wy] = toWorld(m.clientX, m.clientY);
      const hitN = g.nodes.find((o) => o !== n && wx >= o.x && wx <= o.x + W && wy >= o.y && wy <= o.y + o._el.offsetHeight);
      wires();
      if (hitN) opts.onConnect(n, hitN);
    };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  }
  requestAnimationFrame(wires);
  const firstTime = !saved.__view;

  // pan / zoom
  host.onpointerdown = (e) => {
    if (e.target !== host && e.target !== world && e.target !== svg) return;
    const sx = e.clientX, sy = e.clientY, ox = view.x, oy = view.y;
    host.setPointerCapture(e.pointerId);
    host.style.cursor = 'grabbing';
    host.onpointermove = (m) => { view.x = ox + m.clientX - sx; view.y = oy + m.clientY - sy; apply(); };
    host.onpointerup = () => { host.onpointermove = null; host.onpointerup = null; host.style.cursor = ''; save(); };
  };
  host.onwheel = (e) => {
    e.preventDefault();
    const rect = host.getBoundingClientRect();
    const cx = e.clientX - rect.left, cy = e.clientY - rect.top;
    const z2 = Math.min(2, Math.max(0.12, view.z * (e.deltaY < 0 ? 1.1 : 1 / 1.1)));
    view.x = cx - (cx - view.x) * (z2 / view.z);
    view.y = cy - (cy - view.y) * (z2 / view.z);
    view.z = z2;
    apply();
    clearTimeout(host._zt);
    host._zt = setTimeout(save, 300);
  };
  const ctl = {
    relayout() { for (const n of g.nodes) { n.x = null; } layout(g, {}, true); for (const n of g.nodes) place(n); wires(); save(); },
    fit() {
      const xs = g.nodes.map((n) => n.x), ys = g.nodes.map((n) => n.y);
      const x0 = Math.min(...xs), y0 = Math.min(...ys);
      const x1 = Math.max(...xs) + W, y1 = Math.max(...g.nodes.map((n) => n.y + n._el.offsetHeight));
      const r = host.getBoundingClientRect();
      view.z = Math.min(1.1, Math.max(0.12, Math.min((r.width - 40) / (x1 - x0), (r.height - 40) / (y1 - y0))));
      view.x = 20 - x0 * view.z;
      view.y = 20 - y0 * view.z;
      apply();
      save();
    },
  };
  if (firstTime) requestAnimationFrame(() => ctl.fit());
  return ctl;
}

// layered layout, left to right: a column per step from the first brick(s); unreached bricks after
function layout(g, saved, all) {
  const out = {};
  for (const ed of g.edges) (out[ed.from] = out[ed.from] || []).push(ed.to);
  const depth = {};
  const roots = g.nodes.filter((n) => n.root);
  const queue = (roots.length ? roots : g.nodes.slice(0, 1)).map((n) => n.id);
  for (const r of queue) depth[r] = 0;
  while (queue.length) {
    const id = queue.shift();
    for (const t of out[id] || []) {
      if (depth[t] == null) { depth[t] = depth[id] + 1; queue.push(t); }
    }
  }
  let maxD = Math.max(0, ...Object.values(depth));
  const cols = {};
  for (const n of g.nodes) {
    if (!all && saved[n.id]) continue;
    let d = depth[n.id];
    if (d == null) d = ++maxD > 0 ? maxD : 0;
    if (n.col != null) d = n.col;
    (cols[d] = cols[d] || []).push(n);
  }
  // fold the columns into bands of MAXC, so a long chain reads left to right without a board miles wide
  const ds = Object.keys(cols).map(Number).sort((a, b) => a - b);
  const MAXC = Math.max(3, Math.min(6, Math.ceil(Math.sqrt(g.nodes.length * 1.3))));
  const hOf = (n) => (n._el ? n._el.offsetHeight : 40 + n.rows.length * 18);
  let bandY = 0;
  for (let b0 = 0; b0 < ds.length; b0 += MAXC) {
    let bandH = 0;
    ds.slice(b0, b0 + MAXC).forEach((d, ci) => {
      let y = bandY;
      for (const n of cols[d]) {
        n.x = ci * (W + GAP_X);
        n.y = y;
        y += hOf(n) + GAP_Y;
      }
      bandH = Math.max(bandH, y - bandY);
    });
    bandY += bandH + GAP_Y * 3;
  }
}

// ------------------------------------------------------------------ a small popover (edit a wire)
function popover(e, fields, onOk, onDelete, extra) {
  document.querySelectorAll('.bricks-pop').forEach((p) => p.remove());
  const p = el('div', 'bricks-pop');
  p.style.cssText = `position:fixed;left:${Math.min(e.clientX, window.innerWidth - 420)}px;top:${Math.min(e.clientY, window.innerHeight - 200)}px;`
    + 'z-index:9999;background:#23262e;border:1px solid #4a505c;border-radius:7px;padding:10px;width:400px;'
    + 'box-shadow:0 6px 20px rgba(0,0,0,.6);display:flex;flex-direction:column;gap:6px;font-size:12px';
  const ins = {};
  for (const f of fields) {
    const lab = el('label', 'muted', f.label);
    lab.style.fontSize = '11px';
    const i = el('input');
    i.value = f.value == null ? '' : f.value;
    i.style.cssText = 'width:100%;font:var(--t-mono);font-size:12px';
    ins[f.key] = i;
    p.append(lab, i);
  }
  const bar = el('div');
  bar.style.cssText = 'display:flex;gap:6px;justify-content:flex-end;margin-top:4px';
  if (extra) for (const [t, fn] of extra) { const b = el('button', 'ghost', t); b.onclick = () => { p.remove(); fn(); }; bar.append(b); }
  if (onDelete) { const d = el('button', 'ghost', 'Delete'); d.onclick = () => { p.remove(); onDelete(); }; bar.append(d); }
  const c = el('button', 'ghost', 'Cancel'); c.onclick = () => p.remove();
  const ok = el('button', 'primary', 'OK');
  ok.onclick = () => { const v = {}; for (const k in ins) v[k] = ins[k].value; p.remove(); onOk(v); };
  bar.append(c, ok);
  p.append(bar);
  document.body.append(p);
  const first = Object.values(ins)[0];
  if (first) first.focus();
  p.onkeydown = (k) => { if (k.key === 'Enter') ok.click(); if (k.key === 'Escape') p.remove(); };
}

// ------------------------------------------------------------------ builders
const EVENT_KEY = { 0: 'fire', 2: 'accuracy', 6: 'body' };

function stateGraph(api) {
  const doc = api.cur.doc;
  const names = {};
  doc.states.forEach((st, si) => { names[st.name.toLowerCase()] = si; });
  const nodes = [], edges = [], stubs = {};
  doc.states.forEach((st, si) => {
    const rows = [];
    const outs = [];
    for (const it of st.items) {
      if (it.kind === 'event') {
        const ps = (it.params || []).map((p) => (EVENT_KEY[p.key] ? EVENT_KEY[p.key] + ' ' : '') + (p.str != null ? p.str : p.num != null ? p.num : JSON.stringify(p)));
        rows.push({ text: `⚙ event ${it.event}` + (ps.length ? ': ' + ps.join(', ') : ''), title: 'How the character is set up in this state', style: 'color:#9fb4d6' });
      } else if (it.kind === 'do') {
        rows.push({ text: `▶ ${unq(it.action)}`, title: `Run ${unq(it.action)} while: ${it.when}  (order ${it.value})\nClick: open the action`,
          style: 'color:#f0c27a', onClick: () => api.openAction(it.action) });
      } else if (it.kind === 'goto') {
        const ri = rows.length;
        rows.push({ text: `→ ${unq(it.target)}  ·  ${short(it.when, 22)}`, title: `Go to ${unq(it.target)} when: ${it.when}  (priority ${it.priority})\nClick: edit`,
          pin: true, onClick: (e) => editGoto(api, st, it, e) });
        outs.push([ri, it]);
      }
    }
    if (!rows.length) rows.push({ text: 'no lines: the character waits here', style: 'color:#777' });
    nodes.push({ id: 's:' + st.name.toLowerCase(), title: st.name, sub: si === 0 ? 'first' : '', color: si === 0 ? COLORS.start : COLORS.state,
      rows, root: si === 0, onDbl: () => api.sidePanel('state', si) });
    for (const [ri, it] of outs) {
      const t = unq(it.target).toLowerCase();
      let to = 's:' + t;
      if (names[t] == null) {
        to = 'x:' + t;
        if (!stubs[t]) {
          stubs[t] = true;
          nodes.push({ id: to, title: unq(it.target), sub: 'another file', color: COLORS.stub, connectable: false,
            rows: [{ text: 'a state of another file of the machine (open its Logic Table to see it)', style: 'color:#999;white-space:normal' }] });
        }
      }
      edges.push({ from: 's:' + st.name.toLowerCase(), row: ri, to, label: it.when === '1 != 0' ? '' : it.when,
        title: `when ${it.when}  (priority ${it.priority})`, onClick: (e) => editGoto(api, st, it, e) });
    }
  });
  return {
    nodes, edges,
    onConnect: (a, b) => {
      const st = doc.states.find((s) => 's:' + s.name.toLowerCase() === a.id);
      if (!st) return;
      st.items.push({ kind: 'goto', target: `"${b.title}"`, when: '1 != 0', priority: 5 });
      api.changed();
    },
  };
}

function editGoto(api, st, it, e) {
  popover(e, [
    { key: 'target', label: 'Go to state', value: unq(it.target) },
    { key: 'when', label: 'when (condition)', value: it.when },
    { key: 'priority', label: 'priority (5 in nearly every shipped file)', value: it.priority },
  ], (v) => {
    it.target = `"${v.target.trim()}"`;
    it.when = v.when.trim() || '1 != 0';
    it.priority = parseInt(v.priority, 10) || 0;
    api.changed();
  }, () => { st.items.splice(st.items.indexOf(it), 1); api.changed(); });
}

function actionGraph(api) {
  const doc = api.cur.doc;
  const nodes = [], edges = [];
  const byName = {};
  doc.actions.forEach((a, ai) => { if (a.name) byName[a.name.toLowerCase()] = ai; });
  doc.actions.forEach((a, ai) => {
    const rows = [];
    const jumps = [];
    if (a.kind === 'cmds') {
      rows.push({ text: `while ${short(a.when, 34)}`, title: 'The action runs while this holds, then the next one runs', style: 'color:#9fb4d6' });
      for (const c of a.cmds || []) {
        const nm = api.opName(c.op);
        const args = (c.args || []).map((g) => {
          if (g.k !== 'SUBJECT' || !api.whoInfo) return g.v;
          const wi = api.whoInfo(g.v);
          return wi ? `${g.v} = ${wi[0]}` : g.v;
        }).join(', ');
        const ri = rows.length;
        const jump = c.op === 1015 && c.args && c.args[0];
        rows.push({ text: `${c.op}${nm ? ' ' + nm : ''}${args ? ' (' + args + ')' : ''}`, title: (nm ? nm + ': ' : '') + `opcode ${c.op} ${args}`,
          pin: !!jump, style: nm ? 'color:#f0c27a' : '' });
        if (jump) jumps.push([ri, unq(c.args[0].v)]);
      }
      if (!(a.cmds || []).length) rows.push({ text: 'no commands', style: 'color:#777' });
    } else {
      rows.push({ text: a.kind === 'one' ? `a number: ${a.one}` : JSON.stringify(a).slice(0, 60), style: 'color:#9fb4d6' });
    }
    nodes.push({ id: 'a' + ai, title: `Action ${ai + 1}`, sub: a.name || '', color: COLORS.action, rows, root: ai === 0, col: ai,
      connectable: false, onDbl: () => api.sidePanel('action', ai) });
    if (ai + 1 < doc.actions.length) edges.push({ from: 'a' + ai, row: -1, to: 'a' + (ai + 1), color: '#6d7380', dash: true, title: 'then (when its condition stops holding)' });
    for (const [ri, nm] of jumps) {
      const t = byName[nm.toLowerCase()];
      if (t != null) edges.push({ from: 'a' + ai, row: ri, to: 'a' + t, label: 'go to', title: `Go to action ${nm}` });
    }
  });
  // a top-to-bottom chain reads better: one column, in order
  nodes.forEach((n, i) => { n.col = 0; n._order = i; });
  return { nodes, edges };
}

function tableGraph(api) {
  const d = api.cur.doc;
  const nodes = [], edges = [];
  const rows = [];
  const picks = [];               // [name, chance text]
  if (api.cur.kind === 'csv') {
    const lv = d.same ? d.levels[0] : d.levels[7];
    for (const e of lv) picks.push([e.name, `${e.count}/32 = ${Math.round(e.count / 32 * 1000) / 10}%` + (d.same ? '' : ' (level 7)')]);
  } else {
    const tot = d.weights.reduce((a, w) => a + (parseFloat(w) || 0), 0) || 1;
    const row = d.same ? d.rows[0] : d.rows[7];
    row.forEach((nm, c) => picks.push([nm, `${Math.round((parseFloat(d.weights[c]) || 0) / tot * 1000) / 10}%` + (d.same ? '' : ' (level 7)')]));
  }
  const seen = {};
  picks.forEach(([nm, ch]) => {
    const ri = rows.length;
    rows.push({ text: `${nm}  ·  ${ch}`, pin: true, onClick: () => api.openAction(nm), title: 'Click: open the action' });
    const id = 'p:' + nm.toLowerCase();
    if (!seen[id]) {
      seen[id] = true;
      nodes.push({ id, title: nm, color: COLORS.action, connectable: false, col: 1,
        rows: [{ text: 'open the action ↗', onClick: () => api.openAction(nm), style: 'color:#f0c27a' }] });
    }
    edges.push({ from: 'table', row: ri, to: id, label: ch.split(' ')[0] });
  });
  nodes.unshift({ id: 'table', title: api.cur.name, sub: api.cur.kind === 'csv' ? '32 equal picks' : 'weighted', color: COLORS.table,
    rows, root: true, col: 0, connectable: false,
    title_tip: d.same ? 'The same choices at every difficulty level' : 'The choices differ by level: level 7 (Showdown) shown; the editor view has every level' });
  return { nodes, edges };
}

function machineGraph(api, m) {
  const nodes = [], edges = [];
  const where = {};               // state name -> node id (first file that has it)
  m.files.forEach((f, fi) => {
    for (const st of f.states) {
      const k = st.name.toLowerCase();
      if (where[k] == null) where[k] = `f${fi}:${k}`;
    }
  });
  const slotRows = [];
  const slotEdges = [];
  m.slots.forEach((s) => {
    const fi = m.files.findIndex((f) => f.stem.toLowerCase() === s.value.toLowerCase());
    const ri = slotRows.length;
    slotRows.push({ text: `${s.key} → ${s.value}`, pin: fi >= 0, title: fi >= 0 ? '' : 'No state file of that name', style: fi >= 0 ? '' : 'color:#e5534b' });
    if (fi >= 0 && m.files[fi].states.length) slotEdges.push({ from: 'slots', row: ri, to: `f${fi}:${m.files[fi].states[0].name.toLowerCase()}`, color: '#5fd38a' });
  });
  nodes.push({ id: 'slots', title: api.cur.name, sub: 'slots', color: COLORS.table, rows: slotRows, root: true, col: 0, connectable: false });
  edges.push(...slotEdges);
  m.files.forEach((f, fi) => {
    const color = COLORS.file[fi % COLORS.file.length];
    for (const st of f.states) {
      const rows = [];
      const outs = [];
      for (const it of st.items) {
        if (it.kind === 'do') rows.push({ text: `▶ ${unq(it.action)}`, style: 'color:#f0c27a', title: `while ${it.when}`, onClick: () => api.openAction(it.action) });
        else if (it.kind === 'goto') { outs.push([rows.length, it]); rows.push({ text: `→ ${unq(it.target)}  ·  ${short(it.when, 20)}`, pin: true, title: `when ${it.when}` }); }
      }
      if (!rows.length) rows.push({ text: '(setup only)', style: 'color:#777' });
      const id = `f${fi}:${st.name.toLowerCase()}`;
      nodes.push({ id, title: st.name, sub: f.stem, color, rows, connectable: false, col: fi + 1,
        onDbl: () => api.openStateFile(f.archive, f.name, st.name), title_tip: `${f.name} (${f.archive}) -- double-click: open it in State Files` });
      for (const [ri, it] of outs) {
        const t = where[unq(it.target).toLowerCase()];
        if (t) edges.push({ from: id, row: ri, to: t, label: it.when === '1 != 0' ? '' : it.when, title: `when ${it.when}` });
      }
    }
  });
  return { nodes, edges };
}

// ------------------------------------------------------------------ entry
export function renderBricks(body, api) {
  const cur = api.cur;
  const wrap = el('div');
  wrap.style.cssText = 'display:flex;flex-direction:column;gap:6px;height:100%';
  const bar = el('div');
  bar.style.cssText = 'display:flex;gap:8px;align-items:center;font-size:11px';
  const hint = el('span', 'muted', {
    stateb: 'Drag bricks by their title · drag the background to pan · wheel to zoom · ● at a brick\'s foot: drag onto another brick to add a Go to · click a wire to edit it · double-click a brick to edit the state',
    actb: 'The actions run top to bottom (each while its condition holds) · Go to action wires show jumps · double-click an action to edit it',
    acttbl: 'The table and the actions it can pick · click a choice to open its action',
    csv: 'The table and the actions it can pick · click a choice to open its action',
    tbl: 'The whole machine: each slot\'s state file, every state of every file, Go to wires across files · double-click a state to open its file',
  }[cur.kind] || '');
  const relay = el('button', 'ghost', 'Auto layout');
  const fit = el('button', 'ghost', 'Fit');
  bar.append(hint, el('span', null, ''));
  const sp = el('span'); sp.style.flex = '1'; bar.append(sp, fit, relay);
  const row = el('div');
  row.style.cssText = 'display:flex;gap:8px;flex:1;min-height:0';
  const host = el('div');
  row.append(host);
  wrap.append(bar, row);
  body.append(wrap);
  const side = el('div');
  side.style.cssText = 'width:440px;flex:none;overflow:auto;max-height:calc(100vh - 230px);display:none';
  row.append(side);

  const go = (g) => {
    const ctl = drawGraph(host, g, { key: cur.archive + '/' + cur.name, onConnect: g.onConnect });
    relay.onclick = () => ctl.relayout();
    fit.onclick = () => ctl.fit();
    if (api.panel) showPanel(api.panel.kind, api.panel.index);
  };
  function showPanel(kind, index) {
    side.innerHTML = '';
    const head = el('div');
    head.style.cssText = 'display:flex;align-items:center;margin-bottom:6px';
    head.append(el('b', null, kind === 'state' ? 'Edit state' : 'Edit action'));
    const sp2 = el('span'); sp2.style.flex = '1'; head.append(sp2);
    const x = el('button', 'ghost', 'Close');
    x.onclick = () => { api.panel = null; side.style.display = 'none'; };
    head.append(x);
    side.append(head);
    const card = kind === 'state' ? api.stateCard(index) : api.actionCard(index);
    if (!card) { api.panel = null; side.style.display = 'none'; return; }
    side.append(card);
    side.style.display = '';
  }
  api.sidePanel = (kind, index) => { api.panel = { kind, index }; showPanel(kind, index); };

  if (cur.kind === 'stateb') return go(stateGraph(api));
  if (cur.kind === 'actb') return go(actionGraph(api));
  if (cur.kind === 'acttbl' || cur.kind === 'csv') return go(tableGraph(api));
  if (cur.kind === 'tbl') {
    host.textContent = 'Reading the state files of this table…';
    api.get('ai_logic_machine?archive=' + encodeURIComponent(cur.archive) + '&name=' + encodeURIComponent(cur.name)).then((m) => {
      if (!m.ok) { host.textContent = m.error_text || 'The machine could not be read.'; return; }
      go(machineGraph(api, m));
    });
  }
}
