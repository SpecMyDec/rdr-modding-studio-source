// ABILITIES (2026-12-23, the user: "an spmove editor ... its own tab next to Weapons & Creatures and Logic, named
// "Abilities". I want the ability to edit existing abilities and add new ones"). Server: rdrstudio/abilities.py
// (routes ab_list / ab_set / ab_timed_set / ab_own_save).
//   * The game's abilities: each kind (Lock Blast, Super Tackle, Eight Knives ...), who has it, and its numbers --
//     every character keeps its own (in its .swt), so the table is a row per character.
//   * Timed upgrades (cr_*.arfx): how long each lasts, how many shots, its HUD glow colour.
//   * Your abilities: a kind of the game's with numbers of your own, under your own name, given to the characters
//     you pick.

const $ = (q) => document.querySelector(q);
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
async function call(route, body) {
  const r = await fetch('/api/' + route, { method: 'POST', headers: { 'Content-Type': 'application/json' },
                                           body: JSON.stringify(body || {}) });
  const d = await r.json();
  if (!r.ok || d.ok === false) throw new Error(d.error_text || d.error || r.statusText);
  return d;
}
const toast = (msg, kind) => (window.rdrToast ? window.rdrToast(msg, kind) : console.log(msg));

let D = null;          // {kinds, shared, labels, characters, timed, own}
let pick = { kind: 'rules' };   // what the right side shows: kind | timed | own
let filter = '';

const matchF = (f, pats) => pats.some((p) => f === p || (p.endsWith('*') && f.startsWith(p.slice(0, -1))));
const kindOf = (id) => D.kinds.find((k) => k.id === id) || { id, label: id.replace(/^spmove_/, ''), what: '', fields: [] };
const label = (f) => (D.labels[f] ? `${f} (${D.labels[f]})` : f);
const users = (id) => D.characters.filter((c) => c.normal === id || c.melee === id);

async function load() {
  const host = $('#abBody');
  host.textContent = 'Reading every character\'s abilities…';
  try {
    D = await call('ab_list');
  } catch (e) { host.textContent = e.message; return; }
  drawList();
  drawRight();
}

function btn(text, fn, title) {
  const b = el('button', null, text);
  b.onclick = fn;
  if (title) b.title = title;
  return b;
}

function drawList() {
  const box = $('#abList');
  box.innerHTML = '';
  const q = filter.toLowerCase();
  const head = (t) => { const h = el('div', 'muted', t); h.style.cssText = 'padding:8px 10px 2px;font-size:11px;text-transform:uppercase;letter-spacing:.05em'; box.append(h); };
  const item = (text, sub, on, fn) => {
    const r = el('div');
    r.style.cssText = `padding:4px 10px;cursor:pointer;font-size:13px;${on ? 'background:var(--sel, rgba(80,140,255,.25))' : ''}`;
    r.append(el('div', null, text));
    if (sub) { const s2 = el('div', 'muted', sub); s2.style.fontSize = '11px'; r.append(s2); }
    r.onclick = fn;
    box.append(r);
  };
  head('The game\'s rules');
  item('How the abilities work', 'Dead Eye, locks, combos — every character', pick.kind === 'rules',
    () => { pick = { kind: 'rules' }; drawList(); drawRight(); });
  head('Your abilities');
  D.own.forEach((a, i) => {
    if (q && !a.name.toLowerCase().includes(q)) return;
    item(a.name, `${kindOf(a.base).label} · ${a.chars.length} character(s)`, pick.kind === 'own' && pick.id === i,
      () => { pick = { kind: 'own', id: i }; drawList(); drawRight(); });
  });
  const add = el('div');
  add.style.cssText = 'padding:4px 10px';
  add.append(btn('+ New ability', () => {
    D.own.push({ name: 'New ability', base: 'spmove_deadeye', slot: 'normal', values: {}, chars: [], use: {} });
    pick = { kind: 'own', id: D.own.length - 1 };
    drawList(); drawRight();
  }, 'An ability of your own: one of the game\'s moves with your numbers, and what else it does when used (a timed upgrade, health, speed, money), given to the characters you pick'));
  box.append(add);
  head('The game\'s abilities');
  for (const k of D.kinds) {
    if (k.id === 'spmove_none') continue;
    if (q && !(k.label + ' ' + k.id).toLowerCase().includes(q)) continue;
    const n = users(k.id).length;
    item(k.label, n ? `${n} character(s)` : 'no one has it', pick.kind === 'kind' && pick.id === k.id,
      () => { pick = { kind: 'kind', id: k.id }; drawList(); drawRight(); });
  }
  head('Timed upgrades');
  const seen = new Set();
  for (const t of D.timed) {
    if (seen.has(t.name)) continue;
    seen.add(t.name);
    if (q && !t.name.includes(q)) continue;
    item(t.name.replace(/_/g, ' '), 'cr_' + t.name, pick.kind === 'timed' && pick.id === t.name,
      () => { pick = { kind: 'timed', id: t.name }; drawList(); drawRight(); });
  }
}

function numInput(v, on, width) {
  const i = el('input');
  i.value = v ?? '';
  i.style.cssText = `width:${width || 80}px;font-size:12px`;
  i.onchange = () => on(i.value.trim(), i);
  return i;
}

function drawRight() {
  const host = $('#abBody');
  host.innerHTML = '';
  if (pick.kind === 'rules') drawRules(host, D.rules.map((g) => g.id));
  else if (pick.kind === 'kind') drawKind(host, kindOf(pick.id));
  else if (pick.kind === 'timed') drawTimed(host, pick.id);
  else if (pick.kind === 'own') drawOwn(host, pick.id);
}

// the abilities' own rules (data.plyr: every character's -- how long Dead Eye lasts, how slow, how long a lock holds,
// the Ricochet / Crazy Shoot stick combos ...): written into every copy at once (Ctrl+Z undoes it)
function drawRules(host, ids, small) {
  if (!small) {
    host.append(el('h3', null, 'How the abilities work'));
    const n = el('div', 'muted', 'The game\'s own rules for the special moves, the same for every character (data.plyr). Change a box and '
      + 'press Enter: it is written into your mod at once (Ctrl+Z undoes it). Stick directions: 0 up, 2 right, 4 down, 6 left (1, 3, 5, 7 between).');
    n.style.cssText = 'font-size:12px;margin-bottom:8px';
    host.append(n);
  }
  if (ids.includes('locks')) {   // what the game's code decides: Lock Blast's most marks (Xbox; the recomp's hook)
    const r = el('div');
    r.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12px;margin:8px 0 2px';
    const inp = numInput(D.code?.lockmax || '', async (v, i) => {
      try {
        const res = await call('ab_code_set', { lockmax: +v || 0 });
        D.code = res.code; i.value = res.code.lockmax || ''; i.style.background = 'rgba(255,220,0,0.2)';
        toast(res.code.lockmax ? `Lock Blast: up to ${res.code.lockmax} marks` : 'Lock Blast: marks as the gun\'s rounds');
      } catch (e) { toast(e.message, 'bad'); }
    }, 60);
    inp.placeholder = 'rounds';
    r.append(el('b', null, 'Lock Blast: most marks'), inp,
      el('span', 'muted', 'The game lets you mark as many targets as rounds in your gun(s); set a number to allow more, up to 12 '
        + '(the game keeps room for 12). Empty: the rounds. Xbox (the PS2: not yet).'));
    host.append(r);
  }
  if (!small && ids.includes('locks')) drawRico(host);   // (the rules page; Ricochet's own page has it too)
  for (const g of D.rules.filter((x) => ids.includes(x.id))) {
    if (!g.fields.length) continue;
    const h = el('div', null, g.label);
    h.style.cssText = 'font-weight:600;margin:10px 0 4px;font-size:13px';
    host.append(h);
    const grid = el('div');
    grid.style.cssText = 'display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:4px 16px;font-size:12px';
    for (const f of g.fields) {
      const r = el('label');
      r.style.cssText = 'display:flex;gap:6px;align-items:center;justify-content:space-between';
      r.title = f.key;
      const inp = numInput(f.value, async (v, i) => {
        try {
          const res = await call('ab_rules_set', { changes: { [f.key]: v } });
          D.rules = res.rules; f.value = v; i.style.background = 'rgba(255,220,0,0.2)';
          toast(`${f.label}: ${v}`);
        } catch (e) { toast(e.message, 'bad'); i.value = f.value; }
      }, 90);
      r.append(el('span', null, f.label), inp);
      grid.append(r);
    }
    host.append(grid);
  }
}

// Ricochet always on (a Pack-a-Punch / weapon's "always on" Ricochet, the recomp's code): its chance, bounces, range and
// bullet speed (2026-12-25, the user: "Add an option to the abilities tab for Ricochet's % chance to proc")
function drawRico(host) {
  const r = el('div');
  r.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:12px;margin:8px 0 2px';
  const cur = (D.code && D.code.rico) || {};
  const box = (k, ph, w, tip) => {
    const i = numInput(cur[k] ?? '', async (v, inp) => {
      try {
        const res = await call('ab_code_set', { rico: { [k]: v } });
        D.code = res.code; inp.style.background = 'rgba(255,220,0,0.2)';
        toast(`Ricochet: ${k} ${v === '' ? 'as the game' : v}`);
      } catch (e) { toast(e.message, 'bad'); }
    }, w);
    i.placeholder = ph; i.title = tip; return i;
  };
  r.append(el('b', null, 'Ricochet (always on):'),
    el('span', null, 'chance %'), box('chance', '100', 50, 'The chance a shot that hits a zombie bounces on (0-100)'),
    el('span', null, 'bounces'), box('count', '2', 40, 'How many others it goes on to (the nearest first)'),
    el('span', null, 'range m'), box('range', '12', 50, 'How far from the one hit the others may be'),
    el('span', null, 'bullet speed'), box('speed', 'fast', 60, 'How fast the bounced bullet flies (empty: fast enough not to miss a moving zombie; the game\'s pistol round is about 80)'),
    el('span', 'muted', 'For weapons with Ricochet always on (Pack-a-Punch, Weapons tab). Xbox.'));
  host.append(r);
}

// a game ability: who has it, and each one's numbers
function drawKind(host, k) {
  host.append(el('h3', null, `${k.label}`));
  const what = el('div', 'muted', `${k.what} (${k.id}). The move is the game's own; its numbers are each character's, in its .swt — `
    + 'change a box and press Enter (it is written into your mod at once; Ctrl+Z undoes it).');
  what.style.cssText = 'font-size:12px;margin-bottom:8px';
  host.append(what);
  if (k.id === 'spmove_ricochet') { const rb = el('div'); rb.style.cssText = 'border:1px solid var(--line);border-radius:6px;padding:4px 10px;margin-bottom:12px'; drawRico(rb); host.append(rb); }
  const ruleIds = (D.kind_rules || {})[k.id.startsWith('spmove_timeupgrade') ? 'spmove_timeupgrade' : k.id] || [];
  if (ruleIds.length) {   // its rules, the game's own (every character)
    const box = el('div');
    box.style.cssText = 'border:1px solid var(--line);border-radius:6px;padding:4px 10px 10px;margin-bottom:12px';
    drawRules(box, ruleIds, true);
    host.append(box);
  }
  const us = users(k.id);
  const extra = new Set(JSON.parse(sessionStorage.getItem('abExtra:' + k.id) || '[]'));
  const rows = D.characters.filter((c) => us.includes(c) || extra.has(c.code));
  const fields = [...new Set(D.characters.flatMap((c) => Object.keys(c.fields)).filter((f) => matchF(f, k.fields)))];
  if (!fields.length) {
    const n = el('div', 'muted', 'This move has no numbers of its own in the characters\' files (it is all the game\'s code). '
      + 'You can still give it to characters below.');
    n.style.cssText = 'font-size:12px;margin:6px 0';
    host.append(n);
  }
  const wrap = el('div');
  wrap.style.cssText = 'overflow:auto;max-height:60vh';
  const t = el('table');
  t.style.cssText = 'border-collapse:collapse;font-size:12px';
  const hr = el('tr');
  for (const h of ['Character', 'Slot', ...fields.map(label)]) {
    const th = el('th', null, h); th.style.cssText = 'padding:2px 6px;text-align:left;position:sticky;top:0;background:var(--bg2);white-space:nowrap'; hr.append(th);
  }
  t.append(hr);
  for (const c of rows) {
    const tr = el('tr');
    const td0 = el('td', null, `${c.name} (${c.code})`); td0.style.padding = '2px 6px'; tr.append(td0);
    const slot = c.normal === k.id && c.melee === k.id ? 'both' : c.normal === k.id ? 'special' : c.melee === k.id ? 'melee special' : '—';
    const td1 = el('td', 'muted', slot); td1.style.padding = '2px 6px'; tr.append(td1);
    for (const f of fields) {
      const td = el('td'); td.style.padding = '2px 4px';
      if (c.fields[f] === undefined) { td.append(el('span', 'muted', '—')); tr.append(td); continue; }
      td.append(numInput(c.fields[f], async (v, inp) => {
        try {
          await call('ab_set', { code: c.code, changes: { [f]: v } });
          c.fields[f] = v; inp.style.background = 'rgba(255,220,0,0.2)';
          toast(`${c.code}: ${f} = ${v}`);
        } catch (e) { toast(e.message, 'bad'); inp.value = c.fields[f]; }
      }, f.includes('Offset') || f.includes('Eulers') || f.startsWith('Color') || f.startsWith('TrailTime') ? 170 : 80));
      tr.append(td);
    }
    t.append(tr);
  }
  wrap.append(t);
  host.append(wrap);
  // give it to a character
  const give = el('div');
  give.style.cssText = 'display:flex;gap:8px;align-items:center;margin-top:12px;flex-wrap:wrap;font-size:13px';
  const who = el('select');
  for (const c of D.characters) who.append(new Option(`${c.name} (${c.code}) — now ${kindOf(c.normal).label} / ${kindOf(c.melee).label}`, c.code));
  const slotSel = el('select');
  slotSel.append(new Option('as its special move', 'NormalSpecialMove'), new Option('as its melee special', 'MeleeSpecialMove'));
  give.append(el('span', null, 'Give'), el('b', null, k.label), el('span', null, 'to'), who, slotSel,
    btn('Give', async () => {
      const c = D.characters.find((x) => x.code === who.value);
      try {
        await call('ab_set', { code: c.code, changes: { [slotSel.value]: k.id } });
        if (slotSel.value === 'NormalSpecialMove') c.normal = k.id; else c.melee = k.id;
        toast(`${c.name} (${c.code}) has ${k.label} now`);
        drawList(); drawRight();
      } catch (e) { toast(e.message, 'bad'); }
    }, 'Writes the move into the character\'s .swt'),
    btn('Show its numbers', () => {
      extra.add(who.value);
      sessionStorage.setItem('abExtra:' + k.id, JSON.stringify([...extra]));
      drawRight();
    }, 'Add a row for this character (to set its numbers for this move before or after giving it)'));
  host.append(give);
}

// a timed upgrade: its levels (cr_<name>_<n>.arfx): seconds, shots, glow colour
function drawTimed(host, name) {
  host.append(el('h3', null, name.replace(/_/g, ' ')));
  const n = el('div', 'muted', `A timed upgrade (spmove_timeupgrade_cr_${name}): one file a level. Lasts: seconds (-1: no limit); `
    + 'Shots: how many shots it lasts (-1: no limit). The glow is the HUD\'s colour while it is on.');
  n.style.cssText = 'font-size:12px;margin-bottom:8px';
  host.append(n);
  const t = el('table');
  t.style.cssText = 'border-collapse:collapse;font-size:12px';
  const hr = el('tr');
  for (const h of ['Level', 'Lasts (s)', 'Shots', 'Glow colour', 'Glow mode']) { const th = el('th', null, h); th.style.cssText = 'padding:2px 8px;text-align:left'; hr.append(th); }
  t.append(hr);
  for (const lv of D.timed.filter((x) => x.name === name).sort((a, b) => a.level - b.level)) {
    const tr = el('tr');
    const f = lv.fields;
    const save = async (changes, inp) => {
      try { await call('ab_timed_set', { file: lv.file, changes }); Object.assign(f, changes); if (inp) inp.style.background = 'rgba(255,220,0,0.2)'; toast(`${lv.file} saved`); } catch (e) { toast(e.message, 'bad'); }
    };
    const cell = (x) => { const td = el('td'); td.style.padding = '2px 6px'; td.append(x); tr.append(td); };
    cell(el('span', null, String(lv.level)));
    cell(numInput(f.DurationTime, (v, i) => save({ DurationTime: (+v).toFixed(6) }, i), 70));
    cell(numInput(f.DurationShots, (v, i) => save({ DurationShots: String(Math.round(+v)) }, i), 60));
    const col = el('input');
    col.type = 'color';
    const rgba = String(f.NewHudGlowColor || '1 1 1 1').split(/\s+/).map(Number);
    const hex = (x) => Math.round(Math.max(0, Math.min(1, x || 0)) * 255).toString(16).padStart(2, '0');
    col.value = '#' + hex(rgba[0]) + hex(rgba[1]) + hex(rgba[2]);
    col.onchange = () => {
      const v = [1, 3, 5].map((i) => (parseInt(col.value.slice(i, i + 2), 16) / 255).toFixed(6));
      save({ NewHudGlowColor: `${v[0]}\t${v[1]}\t${v[2]}\t${(rgba[3] ?? 1).toFixed(6)}` });
    };
    cell(f.NewHudGlowColor !== undefined ? col : el('span', 'muted', '—'));
    cell(el('span', 'muted', f.HudGlowMode ?? '—'));
    t.append(tr);
  }
  host.append(t);
}

// one of the user's own: a kind of the game's, its numbers, its characters
function drawOwn(host, i) {
  const a = D.own[i];
  if (!a) { pick = { kind: 'kind', id: 'spmove_tackle' }; drawRight(); return; }
  const k = kindOf(a.base);
  const top = el('div');
  top.style.cssText = 'display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:13px';
  const nm = el('input'); nm.value = a.name; nm.style.cssText = 'font-size:15px;width:220px';
  nm.onchange = () => { a.name = nm.value.trim() || 'New ability'; drawList(); };
  const base = el('select');
  for (const kk of D.kinds) if (kk.id !== 'spmove_none') base.append(new Option(kk.label, kk.id));
  base.value = a.base;
  base.onchange = () => { a.base = base.value; a.values = {}; drawRight(); drawList(); };
  const slot = el('select');
  slot.append(new Option('special move', 'normal'), new Option('melee special', 'melee'));
  slot.value = a.slot;
  slot.onchange = () => { a.slot = slot.value; };
  top.append(el('span', null, 'Name'), nm, el('span', null, 'works as'), base, el('span', null, 'given as the'), slot);
  host.append(top);
  const n = el('div', 'muted', `${k.what} Your numbers below are written into each picked character's .swt with the move when you press `
    + '"Save and give". An empty box keeps that character\'s own number.');
  n.style.cssText = 'font-size:12px;margin:8px 0';
  host.append(n);
  const fields = [...new Set(D.characters.flatMap((c) => Object.keys(c.fields)).filter((f) => matchF(f, k.fields)))];
  const grid = el('div');
  grid.style.cssText = 'display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:4px 16px;font-size:12px';
  const ref = D.characters.find((c) => c.normal === a.base || c.melee === a.base) || D.characters.find((c) => Object.keys(c.fields).some((f) => fields.includes(f)));
  for (const f of fields) {
    const r = el('label');
    r.style.cssText = 'display:flex;gap:6px;align-items:center;justify-content:space-between';
    const inp = numInput(a.values[f] ?? '', (v) => { if (v === '') delete a.values[f]; else a.values[f] = v; }, 110);
    if (ref && ref.fields[f] !== undefined) inp.placeholder = ref.fields[f];
    r.append(el('span', null, label(f)), inp);
    grid.append(r);
  }
  if (!fields.length) grid.append(el('span', 'muted', 'This kind has no numbers of its own: your ability is the move under your name.'));
  host.append(grid);
  // what it does on top of the move, each time it is used (2026-12-23, the user: "the option of making brand new
  // abilities"): the game's code runs these when the special takes its tank of Dead Eye (Xbox)
  a.use = a.use || {};
  const uh = el('div', null, 'When it is used, also:');
  uh.style.cssText = 'margin-top:10px;font-weight:600';
  const ub = el('div');
  ub.style.cssText = 'display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;font-size:12px;margin:4px 0 6px';
  const up = el('select');
  up.append(new Option('(no timed upgrade)', ''));
  for (const t of D.timed || []) {
    const id = 'spmove_timeupgrade_cr_' + t.name;
    if (![...up.options].some((o) => o.value === id)) up.append(new Option(t.name.replace(/_/g, ' '), id));
  }
  up.value = a.use.upgrade || '';
  up.onchange = () => { a.use.upgrade = up.value; };
  up.title = 'One of the game\'s timed upgrades started too (Ignite, Explode, Poison, Knockdown, Piercing, Ghost, Invulnerable, '
    + 'Regen Health, Speed Up, Triple Cash ...): it lasts as long as its file says (Timed upgrades, on the left)';
  const n2 = (k, dv, w, tip) => { const i = numInput(a.use[k] ?? '', (v) => { if (v === '') delete a.use[k]; else a.use[k] = +v; }, w); i.placeholder = String(dv); i.title = tip; return i; };
  ub.append(el('span', null, 'Start'), up,
    el('span', null, 'Health back'), n2('heal', 0, 60, 'Health given back at once (a character has 100 to 600)'),
    el('span', null, 'Run ×'), n2('speed', 1, 50, 'Running speed times this for a while (1: as it is)'),
    el('span', null, 'for'), n2('secs', 0, 50, 'Seconds the faster running lasts'), el('span', null, 's'),
    el('span', null, 'Money'), n2('money', 0, 70, 'Money given each time (Survival / Zombies modes)'));
  const un = el('div', 'muted', 'These happen on top of the move picked above, each time the ability is used (it takes its tank '
    + 'of Dead Eye). Xbox (the PS2: the move and its numbers only). Pick "works as" a timed upgrade for an ability that is only '
    + 'these effects.');
  un.style.cssText = 'font-size:11px;margin-bottom:8px';
  host.append(uh, ub, un);
  host.append(el('div', null, 'Characters that get it:'));
  const chars = el('div');
  chars.style.cssText = 'display:flex;flex-wrap:wrap;gap:4px 12px;max-height:30vh;overflow:auto;font-size:12px;margin:4px 0 10px';
  for (const c of D.characters) {
    const l = el('label');
    const cb = el('input'); cb.type = 'checkbox'; cb.checked = a.chars.includes(c.code);
    cb.onchange = () => { a.chars = cb.checked ? [...new Set([...a.chars, c.code])] : a.chars.filter((x) => x !== c.code); };
    l.append(cb, document.createTextNode(` ${c.name} (${c.code})`));
    chars.append(l);
  }
  host.append(chars);
  const bar = el('div');
  bar.style.cssText = 'display:flex;gap:8px';
  bar.append(btn('Save and give', async () => {
    try {
      const r = await call('ab_own_save', { own: D.own, apply: i });
      D.own = r.own;
      toast(r.applied.length ? `${a.name}: given to ${r.applied.join(', ')}` : `${a.name} saved (nothing to change in the characters)`);
      await load();
    } catch (e) { toast(e.message, 'bad'); }
  }, 'Keep it, and write the move and its numbers into the ticked characters'),
  btn('Save', async () => {
    try { const r = await call('ab_own_save', { own: D.own }); D.own = r.own; toast(`${a.name} saved`); drawList(); } catch (e) { toast(e.message, 'bad'); }
  }, 'Keep it without changing the characters yet'),
  btn('Delete', async () => {
    if (!confirm(`Delete "${a.name}"? (The characters keep what was given to them; Ctrl+Z undoes that.)`)) return;
    D.own.splice(i, 1);
    try { await call('ab_own_save', { own: D.own }); } catch (e) { toast(e.message, 'bad'); }
    pick = { kind: 'kind', id: a.base };
    drawList(); drawRight();
  }));
  host.append(bar);
}

function open() {
  if (!$('#abBody')) return;
  const f = $('#abFind');
  if (f && !f.dataset.on) { f.dataset.on = '1'; f.oninput = () => { filter = f.value; if (D) drawList(); }; }
  load();
}

window.rdrAbilities = { open };
